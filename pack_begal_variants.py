#!/usr/bin/env python3
"""Pack Begal source maps into Enfusion BCR/NMO TIFF resources.

BCR: RGB = base colour, A = roughness.
NMO: R = normal +X, G = normal -Y (DirectX), B = metalness, A = AO.

The source normal maps are OpenGL convention, so their green channel is
inverted numerically.  Non-colour channels are never gamma transformed.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image


CONDITIONS = {
    "new": ("textures_new", "New"),
    "used": ("textures_used", "Dirty"),
    "abandoned": ("textures_abandoned", "Abandoned"),
}
PARTS = {
    "body": ("Exterior", "body_a_*.png"),
    "interior": ("Interrior", "interior_a_*.png"),
}


@dataclass(frozen=True)
class PartInputs:
    condition: str
    output_condition: str
    part: str
    output_group: str
    albedos: tuple[Path, ...]
    normal: Path
    metalness: Path
    roughness: Path
    ao: Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-root",
        type=Path,
        required=True,
        help="Directory containing textures_new, textures_used and textures_abandoned",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        required=True,
        help="Begal Assets/Begal/Data/Varients directory",
    )
    parser.add_argument(
        "--condition",
        choices=("all", *CONDITIONS),
        default="all",
        help="Pack one condition or all conditions (default: all)",
    )
    parser.add_argument(
        "--size",
        type=positive_int,
        help="Resize every packed output to SIZE x SIZE pixels",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate inputs and existing packed outputs without writing",
    )
    return parser.parse_args()


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("size must be greater than zero")
    return parsed


def load_u8(path: Path, mode: str, size: int | None = None) -> np.ndarray:
    with Image.open(path) as image:
        if image.mode != mode:
            image = image.convert(mode)
        if size is not None and image.size != (size, size):
            image = image.resize((size, size), Image.Resampling.LANCZOS)
        array = np.asarray(image, dtype=np.uint8)
    return array


def collect_inputs(source_root: Path, condition_keys: list[str]) -> list[PartInputs]:
    collected: list[PartInputs] = []
    errors: list[str] = []

    for condition in condition_keys:
        source_folder, output_condition = CONDITIONS[condition]
        for part, (output_group, albedo_glob) in PARTS.items():
            part_root = source_root / source_folder / part
            albedos = tuple(sorted(part_root.glob(albedo_glob)))
            expected_albedos = 10 if part == "body" else 3
            if len(albedos) != expected_albedos:
                errors.append(
                    f"{part_root}: expected {expected_albedos} albedos, found {len(albedos)}"
                )

            paths = {
                "normal": part_root / f"{part}_n.png",
                "metalness": part_root / f"{part}_m.png",
                "roughness": part_root / f"{part}_r.png",
                "ao": part_root / f"{part}_ao.png",
            }
            for channel, path in paths.items():
                if not path.is_file():
                    errors.append(f"missing {channel}: {path}")

            collected.append(
                PartInputs(
                    condition,
                    output_condition,
                    part,
                    output_group,
                    albedos,
                    paths["normal"],
                    paths["metalness"],
                    paths["roughness"],
                    paths["ao"],
                )
            )

    if errors:
        raise ValueError("\n".join(errors))
    return collected


def validate_input_dimensions(inputs: list[PartInputs]) -> None:
    errors: list[str] = []
    for item in inputs:
        paths = (*item.albedos, item.normal, item.metalness, item.roughness, item.ao)
        sizes: dict[Path, tuple[int, int]] = {}
        for path in paths:
            with Image.open(path) as image:
                sizes[path] = image.size
                if image.getbands() not in (("R", "G", "B"), ("R", "G", "B", "A"), ("L",)):
                    errors.append(f"unsupported channels {image.getbands()}: {path}")
        expected = sizes[item.normal]
        mismatches = [f"{path}={size}" for path, size in sizes.items() if size != expected]
        if mismatches:
            errors.append(
                f"dimension mismatch for {item.condition}/{item.part}; expected {expected}: "
                + ", ".join(mismatches)
            )
    if errors:
        raise ValueError("\n".join(errors))


def output_directory(output_root: Path, item: PartInputs) -> Path:
    return output_root / item.output_group / item.output_condition


def bcr_path(output_root: Path, item: PartInputs, albedo: Path) -> Path:
    return output_directory(output_root, item) / f"{albedo.stem}_BCR.tif"


def nmo_path(output_root: Path, item: PartInputs) -> Path:
    return output_directory(output_root, item) / f"{item.part}_NMO.tif"


def pack_bcr(albedo: Path, roughness: Path, size: int | None) -> np.ndarray:
    colour = load_u8(albedo, "RGB", size)
    rough = load_u8(roughness, "L", size)
    return np.dstack((colour, rough))


def pack_nmo(item: PartInputs, size: int | None) -> np.ndarray:
    normal_u8 = load_u8(item.normal, "RGB", size)
    if size is None:
        normal_encoded = np.dstack(
            (normal_u8[:, :, 0], np.uint8(255) - normal_u8[:, :, 1])
        )
    else:
        normal = normal_u8.astype(np.float32) / 127.5 - 1.0
        lengths = np.linalg.norm(normal, axis=2, keepdims=True)
        normal /= np.maximum(lengths, 1e-6)
        normal[:, :, 1] *= -1.0
        normal_encoded = np.rint((normal[:, :, :2] + 1.0) * 127.5)
        normal_encoded = np.clip(normal_encoded, 0, 255).astype(np.uint8)
    metalness = load_u8(item.metalness, "L", size)
    ao = load_u8(item.ao, "L", size)
    return np.dstack((normal_encoded[:, :, 0], normal_encoded[:, :, 1], metalness, ao))


def save_tiff(path: Path, array: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(array, "RGBA").save(path, format="TIFF", compression="tiff_lzw")


def verify_tiff(path: Path, expected: np.ndarray) -> None:
    if not path.is_file():
        raise ValueError(f"missing packed output: {path}")
    with Image.open(path) as image:
        compression = image.info.get("compression")
        if image.mode != "RGBA":
            raise ValueError(f"{path}: expected RGBA, got {image.mode}")
        if image.size != (expected.shape[1], expected.shape[0]):
            raise ValueError(f"{path}: unexpected dimensions {image.size}")
        if compression != "tiff_lzw":
            raise ValueError(f"{path}: expected TIFF LZW, got {compression}")
        actual = np.asarray(image, dtype=np.uint8)
    if not np.array_equal(actual, expected):
        changed = int(np.count_nonzero(actual != expected))
        raise ValueError(f"{path}: {changed} channel values differ from the source packing")


def process(
    inputs: list[PartInputs], output_root: Path, validate_only: bool, size: int | None
) -> int:
    generated = 0
    for item in inputs:
        packed_nmo = pack_nmo(item, size)
        packed_nmo_path = nmo_path(output_root, item)
        if not validate_only:
            save_tiff(packed_nmo_path, packed_nmo)
        verify_tiff(packed_nmo_path, packed_nmo)
        generated += 1

        for albedo in item.albedos:
            packed_bcr = pack_bcr(albedo, item.roughness, size)
            packed_bcr_path = bcr_path(output_root, item, albedo)
            if not validate_only:
                save_tiff(packed_bcr_path, packed_bcr)
            verify_tiff(packed_bcr_path, packed_bcr)
            generated += 1

        print(
            f"{item.output_condition}/{item.part}: "
            f"BCR RGB={item.albedos[0].parent}/*_a_*.png A={item.roughness.name}; "
            f"NMO R/G={item.normal.name} "
            f"({'resized+renormalized, DirectX -Y' if size else 'DirectX -Y'}) "
            f"B={item.metalness.name} A={item.ao.name}"
        )
    return generated


def main() -> int:
    args = parse_args()
    condition_keys = list(CONDITIONS) if args.condition == "all" else [args.condition]
    try:
        inputs = collect_inputs(args.source_root, condition_keys)
        validate_input_dimensions(inputs)
        count = process(inputs, args.output_root, args.validate_only, args.size)
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    verb = "Validated" if args.validate_only else "Generated and validated"
    resolution = f" at {args.size}x{args.size}" if args.size else " at source resolution"
    print(f"{verb} {count} RGBA8 LZW TIFF resources{resolution}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
