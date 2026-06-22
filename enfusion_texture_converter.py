#!/usr/bin/env python3
"""Fast Enfusion BCR/NMO texture packer with a Windows GUI and CLI."""

from __future__ import annotations

import argparse
import math
import re
import sys
import threading
from pathlib import Path

from PIL import Image


IMAGE_FILTER = (
    "Images (*.png *.tif *.tiff *.tga *.jpg *.jpeg *.bmp);;"
    "All files (*.*)"
)


def clean_asset_name(value: str) -> str:
    value = re.sub(r"_(BCR|NMO)$", "", value.strip(), flags=re.IGNORECASE)
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_.")
    if not value:
        raise ValueError("Enter an output asset name")
    return value


def target_size(reference: Path, requested_size: int | None) -> tuple[int, int]:
    if requested_size:
        return requested_size, requested_size
    with Image.open(reference) as image:
        return image.size


def load_resized(path: Path, mode: str, size: tuple[int, int]) -> Image.Image:
    with Image.open(path) as image:
        image = image.convert(mode)
        if image.size != size:
            image = image.resize(size, Image.Resampling.LANCZOS)
        return image.copy()


def constant_channel(size: tuple[int, int], value: int) -> Image.Image:
    return Image.new("L", size, value)


def resized_normal(
    path: Path, size: tuple[int, int], flip_green: bool
) -> tuple[Image.Image, Image.Image]:
    with Image.open(path) as source:
        resized = source.size != size
        source = source.convert("RGB")
        if resized:
            source = source.resize(size, Image.Resampling.LANCZOS)
        normal = source.copy()

    if not resized:
        red, green, _ = normal.split()
        if flip_green:
            green = green.point(lambda value: 255 - value)
        return red, green

    source_bytes = normal.tobytes()
    pixel_count = size[0] * size[1]
    red_bytes = bytearray(pixel_count)
    green_bytes = bytearray(pixel_count)
    flip = -1.0 if flip_green else 1.0
    output_index = 0
    for source_index in range(0, len(source_bytes), 3):
        x = source_bytes[source_index] / 127.5 - 1.0
        y = source_bytes[source_index + 1] / 127.5 - 1.0
        z = source_bytes[source_index + 2] / 127.5 - 1.0
        length = math.sqrt(x * x + y * y + z * z)
        if length > 1e-6:
            x /= length
            y /= length
        y *= flip
        red_bytes[output_index] = max(0, min(255, round((x + 1.0) * 127.5)))
        green_bytes[output_index] = max(0, min(255, round((y + 1.0) * 127.5)))
        output_index += 1

    return (
        Image.frombytes("L", size, bytes(red_bytes)),
        Image.frombytes("L", size, bytes(green_bytes)),
    )


def save_rgba_tiff(path: Path, channels: tuple[Image.Image, ...]) -> None:
    if len(channels) != 4 or any(channel.mode != "L" for channel in channels):
        raise ValueError(f"Internal RGBA packing error for {path}")
    if any(channel.size != channels[0].size for channel in channels):
        raise ValueError(f"Channel dimensions do not match for {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.merge("RGBA", channels).save(path, format="TIFF", compression="tiff_lzw")
    with Image.open(path) as check:
        if check.mode != "RGBA" or check.info.get("compression") != "tiff_lzw":
            raise ValueError(f"Output validation failed: {path}")


def pack_textures(
    *,
    asset_name: str,
    output_dir: Path,
    albedo: Path | None,
    roughness: Path | None,
    normal: Path | None,
    metalness: Path | None,
    ao: Path | None,
    size: int | None,
    flip_green: bool,
) -> list[Path]:
    name = clean_asset_name(asset_name)
    inputs = [p for p in (albedo, roughness, normal, metalness, ao) if p]
    missing = [str(p) for p in inputs if not p.is_file()]
    if missing:
        raise ValueError("Missing input file(s):\n" + "\n".join(missing))
    if not albedo and not normal:
        raise ValueError("Select an albedo map, a normal map, or both")
    if size is not None and size <= 0:
        raise ValueError("Output size must be greater than zero")

    outputs: list[Path] = []
    if albedo:
        bcr_size = target_size(albedo, size)
        colour = load_resized(albedo, "RGB", bcr_size)
        rough = (
            load_resized(roughness, "L", bcr_size)
            if roughness
            else constant_channel(bcr_size, 255)
        )
        bcr_path = output_dir / f"{name}_BCR.tif"
        red, green, blue = colour.split()
        save_rgba_tiff(bcr_path, (red, green, blue, rough))
        outputs.append(bcr_path)

    if normal:
        nmo_size = target_size(normal, size)
        normal_x, normal_y = resized_normal(normal, nmo_size, flip_green)
        metal = (
            load_resized(metalness, "L", nmo_size)
            if metalness
            else constant_channel(nmo_size, 0)
        )
        occlusion = (
            load_resized(ao, "L", nmo_size)
            if ao
            else constant_channel(nmo_size, 255)
        )
        nmo_path = output_dir / f"{name}_NMO.tif"
        save_rgba_tiff(nmo_path, (normal_x, normal_y, metal, occlusion))
        outputs.append(nmo_path)

    return outputs


def optional_path(value: str | None) -> Path | None:
    return Path(value).resolve() if value else None


def parse_cli(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="Output asset basename")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--albedo")
    parser.add_argument("--roughness")
    parser.add_argument("--normal")
    parser.add_argument("--metalness")
    parser.add_argument("--ao")
    parser.add_argument("--size", type=int, help="Square output size, e.g. 1024")
    parser.add_argument(
        "--normal-format",
        choices=("opengl", "directx"),
        default="opengl",
        help="Source normal convention; OpenGL green is inverted for Enfusion",
    )
    return parser.parse_args(argv)


def run_cli(argv: list[str]) -> int:
    args = parse_cli(argv)
    try:
        outputs = pack_textures(
            asset_name=args.name,
            output_dir=args.output_dir.resolve(),
            albedo=optional_path(args.albedo),
            roughness=optional_path(args.roughness),
            normal=optional_path(args.normal),
            metalness=optional_path(args.metalness),
            ao=optional_path(args.ao),
            size=args.size,
            flip_green=args.normal_format == "opengl",
        )
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    for output in outputs:
        print(output)
    return 0


def run_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("Enfusion BCR / NMO Converter")
    root.geometry("780x500")
    root.minsize(700, 460)

    fields: dict[str, tk.StringVar] = {
        key: tk.StringVar()
        for key in ("Albedo", "Roughness", "Normal", "Metalness", "AO")
    }
    output_dir = tk.StringVar()
    asset_name = tk.StringVar(value="MyAsset")
    size_value = tk.StringVar(value="1024")
    normal_format = tk.StringVar(value="OpenGL (flip green)")
    status = tk.StringVar(value="Ready")

    frame = ttk.Frame(root, padding=14)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)

    def choose_image(variable: tk.StringVar) -> None:
        path = filedialog.askopenfilename(
            title="Choose texture map",
            filetypes=[
                ("Image files", "*.png *.tif *.tiff *.tga *.jpg *.jpeg *.bmp"),
                ("All files", "*.*"),
            ],
        )
        if path:
            variable.set(path)
            if asset_name.get() == "MyAsset":
                stem = Path(path).stem
                stem = re.sub(
                    r"_(a|albedo|basecolor|base_color|n|normal|r|roughness|m|metal|metallic|ao)$",
                    "",
                    stem,
                    flags=re.IGNORECASE,
                )
                asset_name.set(stem)

    row = 0
    for label, variable in fields.items():
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=variable).grid(
            row=row, column=1, sticky="ew", padx=8, pady=4
        )
        ttk.Button(
            frame, text="Browse", command=lambda v=variable: choose_image(v)
        ).grid(row=row, column=2, pady=4)
        row += 1

    ttk.Separator(frame).grid(row=row, column=0, columnspan=3, sticky="ew", pady=10)
    row += 1
    ttk.Label(frame, text="Asset name").grid(row=row, column=0, sticky="w", pady=4)
    ttk.Entry(frame, textvariable=asset_name).grid(
        row=row, column=1, sticky="ew", padx=8, pady=4
    )
    row += 1
    ttk.Label(frame, text="Output folder").grid(row=row, column=0, sticky="w", pady=4)
    ttk.Entry(frame, textvariable=output_dir).grid(
        row=row, column=1, sticky="ew", padx=8, pady=4
    )

    def choose_output() -> None:
        path = filedialog.askdirectory(title="Choose output folder")
        if path:
            output_dir.set(path)

    ttk.Button(frame, text="Browse", command=choose_output).grid(row=row, column=2, pady=4)
    row += 1
    ttk.Label(frame, text="Output size").grid(row=row, column=0, sticky="w", pady=4)
    ttk.Combobox(
        frame,
        textvariable=size_value,
        values=("Original", "4096", "2048", "1024", "512", "256"),
        state="readonly",
        width=18,
    ).grid(row=row, column=1, sticky="w", padx=8, pady=4)
    row += 1
    ttk.Label(frame, text="Source normal").grid(row=row, column=0, sticky="w", pady=4)
    ttk.Combobox(
        frame,
        textvariable=normal_format,
        values=("OpenGL (flip green)", "DirectX (keep green)"),
        state="readonly",
        width=24,
    ).grid(row=row, column=1, sticky="w", padx=8, pady=4)
    row += 1

    progress = ttk.Progressbar(frame, mode="indeterminate")
    progress.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(14, 6))
    row += 1
    ttk.Label(frame, textvariable=status).grid(row=row, column=0, columnspan=2, sticky="w")

    def value_path(label: str) -> Path | None:
        value = fields[label].get().strip()
        return Path(value) if value else None

    def finish(success: bool, detail: str) -> None:
        progress.stop()
        pack_button.configure(state="normal")
        status.set("Complete" if success else "Failed")
        if success:
            messagebox.showinfo("Enfusion conversion complete", detail)
        else:
            messagebox.showerror("Enfusion conversion failed", detail)

    def start_pack() -> None:
        destination = output_dir.get().strip()
        if not destination:
            messagebox.showerror("Missing output", "Choose an output folder")
            return
        chosen_size = None if size_value.get() == "Original" else int(size_value.get())
        pack_button.configure(state="disabled")
        progress.start(10)
        status.set("Packing and validating textures...")

        def worker() -> None:
            try:
                outputs = pack_textures(
                    asset_name=asset_name.get(),
                    output_dir=Path(destination),
                    albedo=value_path("Albedo"),
                    roughness=value_path("Roughness"),
                    normal=value_path("Normal"),
                    metalness=value_path("Metalness"),
                    ao=value_path("AO"),
                    size=chosen_size,
                    flip_green=normal_format.get().startswith("OpenGL"),
                )
                detail = "Created:\n" + "\n".join(str(path) for path in outputs)
                root.after(0, finish, True, detail)
            except Exception as error:  # GUI boundary: surface actionable errors.
                root.after(0, finish, False, str(error))

        threading.Thread(target=worker, daemon=True).start()

    pack_button = ttk.Button(frame, text="Pack Enfusion TIFFs", command=start_pack)
    pack_button.grid(row=row, column=2, sticky="e")

    ttk.Label(
        frame,
        text=(
            "BCR: RGB albedo + A roughness.  NMO: RG DirectX normal + "
            "B metalness + A AO. Missing roughness/AO default white; metalness defaults black."
        ),
        wraplength=740,
        foreground="#555555",
    ).grid(row=row + 1, column=0, columnspan=3, sticky="w", pady=(14, 0))

    root.mainloop()
    return 0


def main() -> int:
    if len(sys.argv) > 1:
        return run_cli(sys.argv[1:])
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
