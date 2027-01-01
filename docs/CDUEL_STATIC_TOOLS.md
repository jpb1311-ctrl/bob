# Bob 2.0 CDuel static asset authoring extensions

Base: official Bob v2.0, commit 26cd2390740abda49969008b268e73452331f9e6. This fork is a separate asset-authoring executable, not a game runtime. Existing 2.0 behavior is unchanged unless an extension is requested.

- Repeated --view NAME;FILE.png;PX,PY,PZ;TX,TY,TZ;FOV[;WIDTHxHEIGHT[;LIGHTING.pipe]] produces independently metered static views while retaining one evaluated geometry scene and BVH. Per-view render output reports bvh_reused. Named views reject animated, physical and unsupported motion-blur scenes. GPU/Metal variants deliberately use CPU for named views; ordinary rendering retains its backend.
- --bake-ao (or bake_ao(samples=64,radius=0.18,bias=0.001)) bakes one float32 SCALAR _CDUEL_AO accessor per POSITION, openness from 0 to 1. CLI parameters --ao-samples, --ao-radius and --ao-bias are in scene/source units. Transparent, cutout and textured occluders are conservatively excluded. Instance placements are evaluated separately when AO is on. The bake is an export operation, not a renderer change.
- --optimize-map (or optimize_map()) selects static scene GLB optimization: validated closed opaque axis-aligned box-face exclusion, per-part quantized position/normal weld, conservative coplanar merge and post-transform index ordering. No mutation of authoring geometry, unrelated output formats, or collision/navigation. Textured/deformation/transparent cases excluded; optimization is incompatible with --merge, and the static export extensions reject animated, physical, skinned and morphing scenes.
- Upstream 2.0 tag(node=[...],material=[...]) is the single representation for generic glTF extras. The legacy tag(joint=...,mask=...,mat_flag=...,emissive=...) syntax maps into that representation, without another exporter. See CDUEL_TAGS.md. Tagged parts are kept separate by --merge.

Focused regressions (set BOB to the built executable):
  python -B bench/test_multi_view.py
  python -B bench/test_cduel_tag_compat.py
  python -B tools/test_cduel_geometry.py <built-executable>

Use tools/text/pack.py after edits to embedded help messages/spec, and tools/native/build.py windows with the existing supported Rust toolchain. Translated Windows native compiler checks are not formal Rattle proof checks. GPU/Metal source preparation alone is not GPU hardware validation.