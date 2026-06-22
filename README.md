# Enfusion Texture Packer

Packs standard PBR maps into Enfusion-ready, RGBA8 LZW TIFF files:

- `_BCR.tif`: RGB base colour, alpha roughness.
- `_NMO.tif`: RG DirectX normal, blue metalness, alpha ambient occlusion.

I made this while building a vehicle pack with more than 90 texture variants. It reduced roughly 2 GB of source/runtime textures to about 100 MB and fixed the common sRGB/linear import problems caused by bringing unpacked textures directly into Enfusion.

## GUI

Run `EnfusionTextureConverter.exe`, select the available maps, choose the resolution and output folder, then click **Pack Enfusion TIFFs**. The default output size is 1024×1024.

OpenGL normals are converted to Enfusion's DirectX convention by flipping green. Select DirectX when the source normal already uses that convention. Missing roughness and AO default to white; missing metalness defaults to black.

## CLI

Show every option:

```powershell
.\EnfusionTextureConverter.exe --help
```

Pack one material at 1024×1024:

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

Use `--normal-format directx` when green is already DirectX. Omit `--size` to retain the source resolution.

## PowerShell batch example

This example expects one folder per material using `_a`, `_r`, `_n`, `_m` and `_ao` filenames:

```powershell
$source = "C:\VehicleTextures"
$output = "C:\PackedVehicleTextures"

Get-ChildItem $source -Directory | ForEach-Object {
  $name = $_.Name
  .\EnfusionTextureConverter.exe `
    --name $name `
    --output-dir "$output\$name" `
    --albedo "$($_.FullName)\${name}_a.png" `
    --roughness "$($_.FullName)\${name}_r.png" `
    --normal "$($_.FullName)\${name}_n.png" `
    --metalness "$($_.FullName)\${name}_m.png" `
    --ao "$($_.FullName)\${name}_ao.png" `
    --size 1024 `
    --normal-format opengl
}
```

## Begal 90-variant batch script

`pack_begal_variants.py` handles the original `textures_new`, `textures_used` and `textures_abandoned` body/interior folder layout:

```powershell
py .\pack_begal_variants.py `
  --source-root "C:\Users\joshf\Desktop\BEGAL" `
  --output-root "Z:\Documents\My Games\ArmaReforgerWorkbench\addons\NarcosVehicles\Assets\Begal\Data\Varients" `
  --condition all `
  --size 1024
```

Validate existing outputs without rewriting them:

```powershell
py .\pack_begal_variants.py `
  --source-root "C:\Users\joshf\Desktop\BEGAL" `
  --output-root "Z:\Documents\My Games\ArmaReforgerWorkbench\addons\NarcosVehicles\Assets\Begal\Data\Varients" `
  --condition all `
  --size 1024 `
  --validate-only
```

## Workbench import

Place the generated TIFFs inside the addon and use **Register and Import** in Workbench. Materials reference the generated `.edds` files, not the TIFF sources. The `_BCR` suffix selects the colour/sRGB import path, while `_NMO` selects linear normal/material data. Scalar and normal channels are packed numerically without an accidental sRGB gamma conversion.

Official reference: [Arma Reforger: Textures](https://community.bistudio.com/wiki/Arma_Reforger:Textures)
