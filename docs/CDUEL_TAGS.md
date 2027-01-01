# CDuel tag compatibility in Bob 2.0

The four old CDuel keywords map to the 2.0 generic GLB tag mechanism:

    part | tag(joint=8, mask="decorative", mat_flag=1.35, emissive=0)
    part | tag(node=[("joint", 8), ("mask", "decorative")],
               material=[("mat_flag", 1.35), ("emissive", 0)])

The two forms produce identical GLB node/material extras for valid
values. They use upstream Material.tags, its escaping, sorting,
material deduplication and export handling. No second data structure.
The aliases enforce the original CDuel numeric bounds (joint: integer
0..255; mask: quoted text or unsigned 32-bit integer; mat_flag/emissive:
nonnegative finite float32-range). The upstream text limit of 1024 bytes
now also applies to mask. Ordinary generic tags remain unrestricted
within upstream scalar rules. For a mixed call, legacy keywords
override a same-scope/key generic pair; later calls override either
spelling. Empty calls are a no-op.

Tagged parts remain separate under --merge to preserve their identity,
as in the prior CDuel build. Explicit zero stays present. The emissive
tag is export metadata; it does not change a part's PBR light output.

Run bench/test_cduel_tag_compat.py with BOB set to a candidate build.
It runs the original upstream tag suite and additional legacy fixtures.