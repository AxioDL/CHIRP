"""Generate the CHIRM row catalog from the registered CHIRB section types."""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADERS = ROOT / "include/libchirp"
COMPONENTS = HEADERS / "gx/material/component"

# Wire tables whose C++ representation uses getters or several chunk streams.
# [] denotes a variable tuple, [N] a fixed tuple. Records are positional.
FIELDS = {
    "VertexAttribute": "attribute:VtxAttribute size:VtxComponentSize type:VtxComponentType exponent:u8 values:f32[][]",
    "Mesh": "name:string material:string minimum:f32[3] maximum:f32[3] attributes:Attribute[] primitives:u16[][][]",
    "Attribute": "attribute:VtxAttribute type:VtxAttributeType",
    "Joint": "name:string parent:u16 children:u16[] flags:u16 position:f32[3] rotation:f32[4] scale:f32[3]",
    "Skin": "bindings:Binding[] matrices:f32[12][]",
    "Binding": "influences:Influence[]",
    "Influence": "joint:u16 weight:f32",
    "UserEntry": "key:string value:keyValue",
    "Material": "name:string stages:Stage[] textures:string[] texGens:TexCoordGen[] texMatrices:TexCoordMatrix[] lights:Light[] indirect:Indirect[] pixel:Pixel",
    "Stage": "color:TevColorCombiner alpha:TevAlphaCombiner order:TevOrder colors:StageColors",
    "StageColors": "konstColor:TevKColorSel konstAlpha:TevKAlphaSel konstSwap:TevSwapSel texSwap:TevSwapSel registers:s16[4][4] konst:u8[4][4] swaps:TevColorChan[4][4]",
    "Light": "channel:ChannelId ambient:ColorSrc material:ColorSrc mask:u8 diffuse:DiffuseFn attenuation:AttenuationFn ambientColors:u8[4][2] materialColors:u8[4][2]",
    "Indirect": "directStage:u8 indirectStage:u8 format:IndTexFormat bias:IndTexBiasSel matrix:IndTexMtxId wrapS:IndTexWrap wrapT:IndTexWrap addPrevious:bool lod:bool alpha:IndTexAlphaSel texCoord:TexCoordId texMap:TexMapId scaleS:IndTexScale scaleT:IndTexScale exponent:s8 transform:f32[12]",
    "Pixel": "colorWrites:bool alphaWrites:bool dithering:bool cull:CullMode alpha:AlphaCompare blend:BlendMode fog:Fog z:ZMode",
}
SECTIONS = {
    "ChirpBinaryVat": ("vertex_attributes", "VertexAttribute"),
    "ChirpBinaryGeo": ("meshes", "Mesh"),
    "ChirpBinaryJoints": ("joints", "Joint"),
    "ChirpBinarySkin": ("skin", "Skin"),
    "ChirpBinaryMaterials": ("materials", "Material"),
    "ChirpBinaryTextures": ("textures", "Texture"),
    "ChirpBinaryUserdata": ("userdata", "UserEntry"),
}


def source(path):
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", path.read_text(), flags=re.S)


def members(path, kind):
    body = re.search(rf"struct {kind} \{{(.*?)\n\}};", source(path), re.S)[1]
    result = {}
    for declaration in body.split(";"):
        if not declaration.strip():
            continue
        field = re.fullmatch(r"\s*(?:gx::|math::|chirp::gx::)?(\w+) m_(\w+)(\[\d+\])?(?:\{[^}]*\})?\s*", declaration)
        if not field:
            raise ValueError(f"{kind}: unrecognized declaration {declaration.strip()}")
        type_name, name, extent = field.groups()
        type_name = {"ChirpMatrix3x4": "f32[12]", "ChirpColor": "u8[4]",
                     "BlendMode": "GXBlendMode"}.get(type_name, type_name)
        result[name] = type_name + (extent or "")
    return result


def catalog():
    records = {name: dict(pair.split(":") for pair in fields.split()) for name, fields in FIELDS.items()}
    for file, names in {
        "Combiner": ["TevColorCombiner", "TevAlphaCombiner", "TevOrder"],
        "Texture": ["TexCoordGen", "TexCoordMatrix"],
        "PixelEngine": ["AlphaCompare", "BlendMode", "Fog", "ZMode"],
    }.items():
        for name in names:
            records[name] = members(COMPONENTS / (file + "Component.hpp"), name)
    texture_fields = members(ROOT / "lib/libchirp/section/ChirpBinaryTextures.cpp", "TextureEntry")
    records["Texture"] = {"name": "string", **{k: v for k, v in texture_fields.items()
        if not k.endswith(("Offset", "Size")) and k != "padding0"}, "image": "hex", "palette": "hex"}

    enums = {}
    for name, body in re.findall(r"enum (?:class )?(\w+)\s*:\s*u\d+\s*\{([^}]+)\}", source(HEADERS / "gx/GXEnum.hpp")):
        values = {}
        value = -1
        for entry in filter(None, map(str.strip, body.split(","))):
            key, sep, explicit = map(str.strip, entry.partition("="))
            value = (values[explicit] if explicit in values else int(explicit, 0)) if sep else value + 1
            values[key] = value
        enums["GXBlendMode" if name == "BlendMode" else name] = values

    registrations = re.findall(r'RegisterSection\(FourCC\("(\w{4})"\),\s*binary::(\w+)::', source(ROOT / "lib/libchirp/libchirp.cpp"))
    if {cls for _, cls in registrations} != SECTIONS.keys():
        raise ValueError("update CHIRM projections for the registered binary sections")
    sections = {}
    for fourcc, cls in registrations:
        table, record = SECTIONS[cls]
        header = next(p for p in (HEADERS / "section").glob("*.hpp") if f"class {cls} :" in source(p))
        chunks = re.search(r"enum class ChunkId\s*:\s*u8\s*\{([^}]+)\}", source(header))[1]
        sections[table] = {"fourcc": fourcc, "row": record, "chunks": [s.strip() for s in chunks.split(",")]}
    used = {t.split("[")[0] for fields in records.values() for t in fields.values()}
    primitives = {"u8", "u16", "s8", "s16", "bool", "f32", "string", "hex", "keyValue"}
    if unknown := used - records.keys() - enums.keys() - primitives:
        raise ValueError(f"unknown field types: {unknown}")
    skin_limit = int(re.search(r"kMaxSkinBindCount\{(\d+)\}", source(HEADERS / "section/ChirpBinarySkin.hpp"))[1])
    return {"document": "chirp_model", "sections": sections, "records": records,
            "enums": {k: v for k, v in enums.items() if k in used}, "maxSkinBindings": skin_limit}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = ROOT / "schema/chirm.json"
    content = json.dumps(catalog(), indent=2) + "\n"
    if args.check:
        if output.read_text() != content:
            parser.exit(1, "schema/chirm.json needs regeneration\n")
    else:
        output.write_text(content)


if __name__ == "__main__":
    main()
