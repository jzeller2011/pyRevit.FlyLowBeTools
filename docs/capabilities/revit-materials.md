# Revit materials

What a Revit material's **appearance** can hold, and what a pyRevit script can read and set. Written for Revit 2025; the API reference pages linked are the 2026 edition (the closest online), so re-check anything version-sensitive.

Status and source rules: see [README.md](README.md).

## 1. How a material is built

A Revit material is a bundle of separate "assets". The appearance asset is the one renderers (Revit's own, and Enscape) use.

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| A material can have up to six assets, one of each kind: Identity, Graphics, Appearance, Physical, Thermal, Carbon. | Verified | [Autodesk: About Material Properties and Assets (2027)](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-Customize/files/GUID-8D1A49AB-849C-49DF-A7B9-34C596E0C6F2.htm) (Official) | 2026-11-30 |
| The Graphics asset controls non-rendered views (shaded, hidden line). The Appearance asset controls rendered, Realistic and Ray Trace views. | Verified | Same page (Official) | 2026-11-30 |
| There are two families of appearance asset: older "legacy" assets (shown with an icon in the Material Browser) and newer physically based ones. Both are still supported. | Verified | [Autodesk: About Appearance Assets (2024)](https://help.autodesk.com/cloudhelp/2024/ENU/Revit-Customize/files/GUID-6E3C9EF0-F657-4F79-90BD-A2FB88B0467D.htm) (Official) | 2026-11-30 |
| To switch a material to a physically based appearance, use **Replace** on the Appearance tab and pick an asset without the legacy icon. | Verified | Same page (Official) | 2026-11-30 |
| The physically based ("Advanced") appearances arrived in Revit 2019. | Verified | [IMAGINiT: Advanced Materials in Revit (2025)](https://resources.imaginit.com/building-solutions-blog/advanced-materials-in-revit) (Community) | 2026-11-30 |

## 2. Appearance types and their slots

The API lists one "schema" class per appearance type. Each class names the properties (slots) that type has. Source for the list: [Revit API: Autodesk.Revit.DB.Visual namespace](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/f5a10581-6ac2-be19-0e32-f87d05bc8b83.htm) (Official, checked 2026-11-30).

- **Generic** (legacy): `Generic`
- **Class-specific** (legacy presets): `Ceramic`, `Concrete`, `Glazing`, `Hardwood`, `Masonry` (`MasonryCMU`), `Metal`, `MetallicPaint`, `Mirror`, `PlasticVinyl`, `SolidGlass`, `Stone`, `WallPaint`, `Water`
- **Advanced / physically based**: `AdvancedOpaque`, `AdvancedMetal`, `AdvancedLayered`, `AdvancedTransparent`, `AdvancedGlazing`, `AdvancedWood`
- **Textures** (plugged into a slot): `UnifiedBitmap` (an image file), `BumpMap`, and procedurals `Checker`, `Gradient`, `Marble`, `Noise`, `Speckle`, `Tile`, `Wave`, `Wood`

### Generic

All 19 slots, with the label you see in the Material Browser. Source: [Revit API: Generic class](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/dd16eb59-16ec-f121-289b-a69d26d7c789.htm) (Official, checked 2026-11-30).

| API name | Label in Revit | Takes an image? |
| --- | --- | --- |
| GenericDiffuse | Color / Image | Yes. Verified (the API example connects a bitmap to `generic_diffuse`, see section 3) |
| GenericDiffuseImageFade | Image Fade | No (a number) |
| GenericGlossiness | Glossiness | Yes. Verified in the Revit UI by Aaron (screenshot, 2026-11-30). Setting it from the API: Untested |
| GenericReflectivityAt0deg / At90deg | Reflectivity: Direct / Oblique | Inferred yes (the UI offers an image on these); API Untested |
| GenericTransparency | Transparency | Inferred yes; Untested |
| GenericTransparencyImageFade | Image Fade (transparency) | No |
| GenericCutoutOpacity | Cutouts | Inferred yes (a cutout is an image); Untested |
| GenericSelfIllumFilterMap | Self Illumination: Filter Color | Inferred yes; Untested |
| GenericSelfIllumLuminance / ColorTemperature | Luminance / Color Temperature | No |
| GenericBumpMap | Bump | Inferred yes (a bump is an image); Untested |
| GenericBumpAmount | Bump Amount | No |
| GenericIsMetal | Highlights (metal or non-metal) | No |
| GenericRefractionIndex / RefractionTranslucencyWeight | Refraction / Translucency | No |
| CommonTintToggle / CommonTintColor | Tint / Tint Color | No |
| ColorByObject | Color By Object | No |

The API page doesn't say which slots accept an image, so "Inferred" rows rest on what the Material Browser shows. A quick API test settles them.

### AdvancedOpaque (physically based, non-metal)

Source: [Revit API: AdvancedOpaque class](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/e8a19a97-fc76-71ad-c713-f2a62415475f.htm) (Official, checked 2026-11-30).

| API name | Label | Notes |
| --- | --- | --- |
| SurfaceAlbedo / OpaqueAlbedo | Color | The base colour. The forum answer below says the image for an Advanced material lives in `opaque_albedo`. |
| SurfaceRoughness | Roughness | Takes a roughness **map**: Verified (Community, IMAGINiT). Setting the map from the API: Untested. |
| SurfaceNormal | Image (normal) | Normal map slot. API: Untested. |
| SurfaceCutout | Image (cutout) | Cutout slot. API: Untested. |
| SurfaceAnisotropy / SurfaceRotation / SurfaceNdfType | Anisotropy / Rotation / NDF | Numbers and options. |
| OpaqueF0 | Specular reflectance | A number. IMAGINiT: 0.04 suits most non-metals. |
| OpaqueEmission / OpaqueLuminance / OpaqueLuminanceModifier | Emission / Emissive Luminance / Luminance Scale | Glow. |
| OpaqueTranslucency / OpaqueMfp / OpaqueMfpModifier | Translucency / Depth / Weight | Light passing through. |

### AdvancedMetal

Same surface slots as AdvancedOpaque (Color, Roughness, Normal image, Cutout image, Anisotropy, Rotation, NDF) plus `MetalF0` (Reflectance). Source: [Revit API: AdvancedMetal class](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/762ef4cc-3219-0f8a-8cd5-137e20225eb0.htm) (Official, checked 2026-11-30).

### Class-specific appearances

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| Class-specific types (Ceramic, Stone, Wall Paint and so on) exist as their own schemas with their own fixed slots. | Verified | Visual namespace page above (Official) | 2026-11-30 |
| They suit imported texture sets less well than Generic or Advanced, so Valet should skip them. | Inferred | From their fixed preset slots; not checked slot by slot | 2026-11-30 |

## 3. What a pyRevit script can do

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| The API has been able to edit appearance assets since Revit 2018.1 (the "Visual Materials API"). | Verified | [Building Coder: Setting Material Render Appearance](https://raw.githubusercontent.com/jeremytammik/tbc/gh-pages/a/1603_material_visual_app.html) (Vendor staff) | 2026-11-30 |
| Every edit must happen inside an `AppearanceAssetEditScope`, inside a Transaction. Editing the asset outside one throws "Asset can be edited only in an edit scope". | Verified | [Revit API: AppearanceAssetEditScope](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/743c74ba-12de-4d77-a677-325229525955.htm) (Official); [Building Coder: Set Material Texture Path in EditScope](https://raw.githubusercontent.com/jeremytammik/tbc/gh-pages/a/1735_editscope_texture.html) (Vendor staff) | 2026-11-30 |
| One edit scope edits one appearance asset and the textures directly attached to it. | Verified | Both pages above | 2026-11-30 |
| A new material can get its own appearance by duplicating an existing Generic appearance (`AppearanceAssetElement.Duplicate`) and pointing the material's `AppearanceAssetId` at the copy. | Verified | [Autodesk dev blog: Creating Material Texture and Retaining Pixels (2020)](https://blog.autodesk.io/creating-material-texture-and-retaining-pixels/) (Vendor staff) | 2026-11-30 |
| The API can't build an appearance from nothing, so we must copy a template. | Untested | Claimed in the material library thread. No source found yet either way; `AppearanceAssetElement.Create` with a library asset may work. Re-check before relying on it. | 2026-11-30 |
| A texture's file path is the `UnifiedbitmapBitmap` ("Source") string on the bitmap attached to a slot. | Verified | [Revit API: UnifiedBitmap class](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/de22f405-e0d8-e50a-096f-7e199c64fd00.htm) (Official); Building Coder 1735 (Vendor staff) | 2026-11-30 |
| If a slot has no image yet, `AddConnectedAsset(...)` attaches a new bitmap, which can then be given a path. | Verified | [Autodesk forum: generic_diffuse null on PBR asset (2023)](https://forums.autodesk.com/t5/revit-api-forum/editableasset-findbyname-quot-generic-diffuse-quot-showing-null/m-p/12060222) (Community); Autodesk dev blog above (Vendor staff) | 2026-11-30 |
| The schema name to pass to `AddConnectedAsset` is `"UnifiedBitmapSchema"`. | Untested | The dev blog uses `"UnifiedBitmapSchema"`, the forum answer uses `"UnifiedBitmap"`. Test which Revit 2025 accepts. | 2026-11-30 |
| The path must point at a file that exists, or Revit won't accept it (check with `IsValidValue` first). | Verified | Building Coder 1735; Autodesk dev blog above | 2026-11-30 |
| A slot's plain value (for example a colour) is ignored while an image is attached to it. | Verified | Building Coder 1603 (Vendor staff) | 2026-11-30 |
| Advanced materials have no `generic_diffuse`; code must look for `opaque_albedo` (and so on) instead. Code written for Generic returns nothing on an Advanced material. | Verified | Autodesk forum above (Community, accepted answer) | 2026-11-30 |
| Each texture's real-world size, offset and angle can be set: `TextureRealWorldScaleX/Y` ("Size X/Y"), `TextureRealWorldOffsetX/Y`, `TextureWAngle` ("Angle"), plus U/V repeat, invert and brightness. | Verified (the properties exist) | UnifiedBitmap class page above (Official). Setting them from a script: Untested. | 2026-11-30 |
| Attaching images to the Advanced roughness and normal slots from a script works the same way as for Generic colour. | Untested | No example found. First test. | 2026-11-30 |

## 4. Texture paths

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| Options > Rendering > **Additional render appearance paths** lists folders Revit searches for texture images. It tries the stored full path first, then each listed folder in order. | Verified | [Autodesk: Options Dialog, Rendering Tab (2024)](https://help.autodesk.com/cloudhelp/2024/ENU/Revit-Customize/files/GUID-232814AE-2B53-4452-B6ED-379A5C721706.htm) (Official) | 2026-11-30 |
| Revit stores a texture path as relative if the file is inside the default material library or one of the Additional render appearance paths, and as a full path otherwise. | Verified | Building Coder 1603 (Vendor staff). Autodesk's help page doesn't mention it. | 2026-11-30 |
| So a server material folder listed in that option survives a drive-letter or server move better than full paths. | Inferred | From the two rows above | 2026-11-30 |
| Enscape also finds textures through the Additional render appearance paths. | Verified | [Chaos: Enscape for Revit, Materials](https://docs-chaos.atlassian.net/wiki/spaces/EREVIT/pages/128385040/Materials) (Official) | 2026-11-30 |

## 5. Rendering from the API

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| The API can't start Revit's own Render. Posting the Render command only opens the dialog. | Verified | [Autodesk forum: How to render view by Revit API (2020)](https://forums.autodesk.com/t5/revit-api-forum/how-to-render-view-by-revitapi/m-p/9890216) (Vendor staff, relaying the dev team: "available only through the UI") | 2026-11-30 |
| `IPhotoRenderContext` is for custom export (it hands geometry to your own code). It doesn't render an image. | Verified | [Revit API: IPhotoRenderContext](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/d09d4ea2-1090-f2b9-8073-5fb8a796babf.htm) (Official) | 2026-11-30 |

## 6. Reading a material's image (MatList v0.1)

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| A material's appearance is read with `AppearanceAssetElement.GetRenderingAsset()` on the element `Material.AppearanceAssetId` points to; no edit scope is needed to read. | Verified | [Building Coder: Material Texture Path](https://raw.githubusercontent.com/jeremytammik/tbc/gh-pages/a/1596_texture_path.html) (Vendor staff); [GetRenderingAsset](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/fdf7c733-319d-d355-3dc5-4c776b8ba9e5.htm) (Official) | 2026-12-09 |
| Textures hang off a slot as connected assets (`NumberOfConnectedProperties`, `GetConnectedProperty(i)`); a bitmap's path is its `unifiedbitmap_Bitmap` string. Textures can be nested, so the lookup should be recursive. | Verified | Building Coder 1596 (Vendor staff) | 2026-12-09 |
| A stored path is relative to the Autodesk material library or an Additional render appearance path, or full when the file is elsewhere. Resolve relative ones against the library first, then the Revit.ini paths. | Verified | Building Coder 1596 (Vendor staff) | 2026-12-09 |
| Revit.ini holds the Additional render appearance paths as `AdditionalRenderAppearancePaths` (Directories settings). | Verified | [Autodesk: Directories Settings in Revit.ini (2025)](https://help.autodesk.com/cloudhelp/2025/ENU/Revit-Customize/files/GUID-C1EAD1F7-0897-4C04-9F0E-E5E4376AB6DB.htm) (Official) | 2026-12-09 |
| The user's Revit.ini is in `%APPDATA%\Autodesk\Revit\<product and release>` once Revit has run. | Verified | [Autodesk: About the Revit.ini file (2024)](https://help.autodesk.com/cloudhelp/2024/ENU/Revit-Customize/files/GUID-ECD1B2C6-7612-431E-ACDE-92A557862020.htm) (Official) | 2026-12-09 |
| Several paths in that setting are separated by a pipe character, and relative ones are relative to the Revit.exe folder. | Inferred | One forum question (no answer) shows both: [Resolve relative Additional Render Appearance Paths](https://forums.autodesk.com/t5/revit-api-forum/resolve-relative-additional-render-appearance-paths/m-p/10768905) (Community) | 2026-12-09 |
| The colour image slot is `generic_diffuse` for Generic and `opaque_albedo` / `surface_albedo` for Advanced; class-specific types use names like `hardwood_color`. | Verified for Generic and Advanced (section 2 and 3 above); class-specific names Untested | | 2026-12-09 |
| `GetRenderingAsset()` can return an empty asset for some library appearances. | Untested | Forum report: [Why is AppearanceAssetElement empty in API?](https://forums.autodesk.com/t5/revit-api-forum/why-is-appearanceassetelement-empty-in-api/m-p/13388041) (Community, not read in full). MatList falls back to the colour. | 2026-12-09 |

## Corrections to earlier thinking

- **Revit has a glossiness image.** An earlier design note said Revit's Generic material only had a glossiness slider. Aaron showed the Glossiness slot takes an image (2026-11-30).
- **Revit has physically based materials.** The same note compared Rhino PBR against Revit Generic only. Revit's Advanced appearances (since 2019) have roughness and normal slots too, so the gap with Rhino is smaller than first said. The one map Revit has no slot for is displacement.

## Open questions

1. Can a script attach images to the AdvancedOpaque roughness and normal slots? (Decides which appearance type Valet creates.)
2. Which schema name does `AddConnectedAsset` want in Revit 2025: `UnifiedBitmapSchema` or `UnifiedBitmap`?
3. Can a script set the Generic glossiness image and the bump image the same way as the colour image?
4. Can `AppearanceAssetElement.Create` make an appearance without a template, or must we duplicate one?
5. Do the texture size properties set from a script give the right real-world scale in a rendered view?
