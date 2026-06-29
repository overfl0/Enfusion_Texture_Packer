# Enfusion Texture Packer

Packs standard PBR maps into Enfusion-ready, RGBA8 LZW TIFF files:

- `_BCR.tif`: RGB base colour, alpha roughness.
- `_NMO.tif`: RG DirectX normal, blue metalness, alpha ambient occlusion.

A compiled Windows `.exe` is available from the GitHub **Releases** page for anyone who does not want to run from source. The release executable supports both the GUI and command-line usage.

The Python script is also included for anyone who wants to run or modify the tool directly.

I made this while building a vehicle pack with more than 90 texture variants. It reduced roughly 2 GB of source/runtime textures to about 100 MB and fixed the common sRGB/linear import problems caused by bringing unpacked textures directly into Enfusion.

## Option 1: Use the release EXE

Download `EnfusionTextureConverter.exe` from the GitHub **Releases** page.

### GUI

Double-click:

```powershell
EnfusionTextureConverter.exe
```

Select the available maps, choose the resolution and output folder, then click **Pack Enfusion TIFFs**.

### CLI

Show every option:

```powershell
.\EnfusionTextureConverter.exe --help
```

Pack one material:

```powershell
.\EnfusionTextureConverter.exe `
  --name VehicleBody `
  --output-dir "C:\Packed\VehicleBody" `
  --albedo "C:\Source\VehicleBody_a.png" `
  --roughness "C:\Source\VehicleBody_r.png" `
  --normal "C:\Source\VehicleBody_n.png" `
  --metalness "C:\Source\VehicleBody_m.png" `
  --ao "C:\Source\VehicleBody_ao.png" `
  --size 1024 `
  --normal-format opengl
```

## Option 2: Run the Python script

Install `uv` if you don't have it already:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Run the GUI from the script:

```powershell
uv run enfusion_texture_converter.py
```

Run the script from CLI:

```powershell
uv run enfusion_texture_converter.py `
  --name VehicleBody `
  --output-dir "C:\Packed\VehicleBody" `
  --albedo "C:\Source\VehicleBody_a.png" `
  --roughness "C:\Source\VehicleBody_r.png" `
  --normal "C:\Source\VehicleBody_n.png" `
  --metalness "C:\Source\VehicleBody_m.png" `
  --ao "C:\Source\VehicleBody_ao.png" `
  --size 1024 `
  --normal-format opengl
```

Use `--normal-format directx` when green is already DirectX. Omit `--size` to retain the source resolution.

Missing roughness and AO default to white. Missing metalness defaults to black.

## Workbench import

Place the generated TIFFs inside the addon and use **Register and Import** in Workbench. Materials reference the generated `.edds` files, not the TIFF sources.

The `_BCR` suffix selects the colour/sRGB import path, while `_NMO` selects linear normal/material data. Scalar and normal channels are packed numerically without accidental sRGB gamma conversion.

Official reference: [Arma Reforger: Textures](https://community.bistudio.com/wiki/Arma_Reforger:Textures)
