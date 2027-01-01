#!/usr/bin/env python3
"""Run a built Bob against deterministic vertex AO fixtures (stdlib only).

    python tools/test_vertex_ao.py path/to/bob

No preexisting assets, image packages, or renderer required.
"""
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

BOB = Path(sys.argv[1]).resolve()


def read_glb(path):
    data = path.read_bytes()
    magic, version, size, n, kind = struct.unpack_from('<4sIIII', data)
    assert (magic, version, size, kind) == (b'glTF', 2, len(data), 0x4E4F534A)
    doc = json.loads(data[20:20+n])
    size_bin, kind_bin = struct.unpack_from('<II', data, 20+n)
    assert kind_bin == 0x004E4942
    raw = data[28+n:28+n+size_bin]
    return doc, raw


def scalar(doc, raw, index):
    a = doc['accessors'][index]
    v = doc['bufferViews'][a['bufferView']]
    assert a['type'] == 'SCALAR' and a['componentType'] == 5126
    assert not a.get('normalized', False)
    offset = a.get('byteOffset', 0) + v.get('byteOffset', 0)
    assert offset % 4 == 0
    assert v['byteLength'] >= a['count'] * 4
    assert offset + a['count'] * 4 <= len(raw)
    assert v.get('byteStride', 4) == 4
    result = struct.unpack_from('<' + 'f' * a['count'], raw, offset)
    assert all(math.isfinite(x) and 0 <= x <= 1 for x in result)
    return result


def vertex_ao(doc, raw):
    result = {}
    for mesh in doc['meshes']:
        for p in mesh['primitives']:
            a = p['attributes']
            values = scalar(doc, raw, a['_CDUEL_AO'])
            assert len(values) == doc['accessors'][a['POSITION']]['count']
            result[mesh['name']] = values
    return result


# Two equal placements. The first is under opaque cover; second in open air.
# A tinted cover hovering over another receiver must not cast opaque AO.
SCENE = '''inst(plane(1,1), name="receiver", at=[(0,0,0),(5,0,0)])
cover = box(3,3,0.1, at=(0,0,0.4))
transparent_receiver = plane(1,1, at=(10,0,0))
transparent_cover = box(3,3,0.1, at=(10,0,0.4)) | mat(alpha=0.2)
inst(plane(1,1), name="workers", at=[(20+i*5,0,0) for i in range(24)])
'''


def main():
    with tempfile.TemporaryDirectory(prefix='bob-vertex-ao-') as td:
        d = Path(td)
        pipe = d / 'sample.pipe'
        path = d / 'sample.glb'

        def run(script, *extra, good=True):
            pipe.write_text(script, encoding='utf8')
            if path.exists():
                path.unlink()
            ran = subprocess.run([str(BOB), 'eval', str(pipe), '--scene', '--quiet', '--out', str(path), *extra],
                                 capture_output=True, text=True)
            assert (ran.returncode == 0) == good, ran.stdout + ran.stderr
            if not good:
                assert not path.exists()
                return ran
            return read_glb(path)

        d0, b0 = run(SCENE)
        assert all('_CDUEL_AO' not in p['attributes'] for m in d0['meshes'] for p in m['primitives'])
        d1, b1 = run(SCENE, '--bake-ao', '--ao-samples', '128', '--ao-radius', '2', '--ao-bias', '0.001')
        r = vertex_ao(d1, b1)
        # The covered receiver is darker; far receiver cannot see either cover, despite being instanced.
        assert min(r['receiver_0']) < 0.15 and max(r['receiver_0']) == 1.0, r
        assert sum(map(len, r.values())) > 512, 'need enough vertices for four worker chunks'
        assert min(r['receiver_1']) == 1.0, r
        assert min(r['transparent_receiver']) == 1.0, r
        ds, bs = run(SCENE + '\nbake_ao(samples=128, radius=2, bias=0.001)\n')
        assert vertex_ao(ds, bs) == r, 'DSL and CLI differ'
        dr, br = run(SCENE, '--bake-ao', '--ao-radius', '0.1')
        assert min(vertex_ao(dr, br)['receiver_0']) == 1.0, 'out-of-radius cover occludes'
        dd, bd = run(SCENE + '\nbake_ao(samples=128, radius=2, bias=0.001)\nrender(threads=1)\n')
        assert vertex_ao(dd, bd) == r, 'worker-count-dependent AO'
        de, be = run(SCENE + '\nbake_ao(samples=128, radius=2, bias=0.001)\nrender(threads=4)\n')
        assert vertex_ao(de, be) == r, 'worker-count-dependent AO'
        # Explicit CLI values override the DSL.
        dc, bc = run(SCENE + '\nbake_ao(samples=1, radius=0.1)\n', '--ao-radius', '2', '--ao-samples', '128')
        assert vertex_ao(dc, bc) == r
        for invalid in (['--ao-samples', '0'], ['--ao-samples', '4097'], ['--ao-radius', '0'],
                        ['--ao-radius', '0.1', '--ao-bias', '0.1'], ['--bake-ao', '--frames', '2']):
            run(SCENE, *invalid, good=False)
        run(SCENE + '\nbake_ao(samples=1.5)\n', good=False)
        # Create a real two-color alpha mask (not a guessed material mode).
        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        tex = d / 'mask.png'
        scanlines = bytes([0, 255, 255, 255, 0, 255, 255, 255, 255]) * 2
        tex.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 2, 2, 8, 6, 0, 0, 0))
                        + chunk(b'IDAT', zlib.compress(scanlines)) + chunk(b'IEND', b''))
        mask = ('mask_receiver = plane(1,1)\nmask_cover = box(3,3,0.1,at=(0,0,0.4)) | unwrap()'
                + ' | mat(texture="' + tex.as_posix() + '")\n')
        dm, bm = run(mask, '--ao-radius', '2')
        assert any(m.get('alphaMode') == 'MASK' for m in dm['materials'])
        assert min(vertex_ao(dm, bm)['mask_receiver']) == 1.0, 'alpha-mask material occludes'
        dg, bg = run('glass_receiver = plane(1,1)\nglass_cover = box(3,3,0.1,at=(0,0,0.4)) | mat(transmission=1)\n', '--ao-radius', '2')
        assert min(vertex_ao(dg, bg)['glass_receiver']) == 1.0, 'transmission material occludes'
        # A scene with exclusively transparent surfaces has no AO occluders.
        da, ba = run('only = plane(1,1) | mat(alpha=0.2)\n', '--bake-ao')
        assert min(vertex_ao(da, ba)['only']) == 1.0
        # Map optimizer keeps exterior surfaces and material identity, removes shared/enclosed box faces.
        geometry = 'a=box(2,2,2) | mat("left",color=(.5,.4,.3))\nb=box(2,2,2,at=(2,0,0)) | mat("right",color=(.3,.4,.5))\ninner=box(.5,.5,.5,at=(0,0,.5))\n'
        g0, raw0 = run(geometry)
        g1, raw1 = run(geometry, '--optimize-map')
        def part(doc, name):
            v = next(n for n in doc['nodes'] if n['name'] == name)
            return doc['meshes'][v['mesh']]['primitives'][0] if 'mesh' in v else None
        def tris(doc, name):
            p=part(doc,name)
            return doc['accessors'][p['indices']]['count']//3 if p else 0
        assert [tris(g0,n) for n in ('a','b','inner')]==[12,12,12]
        assert [tris(g1,n) for n in ('a','b','inner')]==[10,10,0]
        for name in ('a','b'):
            assert g0['materials'][part(g0,name)['material']]==g1['materials'][part(g1,name)['material']]
        g2, raw2=run(geometry+'\noptimize_map()\n')
        assert g1==g2 and raw1==raw2
        g3, raw3=run(geometry,'--optimize-map','--bake-ao','--ao-samples','32')
        assert [tris(g3,n) for n in ('a','b','inner')]==[10,10,0]
        assert vertex_ao(g3,raw3)
        gap='a=box(2,2,2)\nb=box(2,2,2,at=(2.0001,0,0))\n'
        dgap,bgap=run(gap,'--optimize-map')
        assert [tris(dgap,n) for n in ('a','b')]==[12,12]
        joined='joined=join(box(2,2,2),box(2,2,2,at=(2,0,0)))\n'
        dj,bj=run(joined,'--optimize-map')
        assert tris(dj,'joined')==12
        protected=('outer=box(6,6,6)\nuv=box(.5,.5,.5,at=(-1,0,1)) | unwrap()\n'
                   'transparent=box(.5,.5,.5,at=(1,0,1)) | mat(alpha=.5)\n'
                   'procedural=box(.5,.5,.5,at=(0,1,1)) | mat(shader="wood")\n')
        dp,bp=run(protected,'--optimize-map')
        for n in ('uv','transparent','procedural'):
            assert tris(dp,n)==12
        assert 'TEXCOORD_0' in part(dp,'uv')['attributes']
        # Fail closed for time-varying or physics-authored geometry, and incompatible export modes.
        for dynamic in ('render(frames=2,fps=2)\na=box(1,at=(t,0,0))\n',
                        'a=box(1,z0=1)\ndrop(a)\n',
                        'rig=skeleton("biped",1.7)\na=box(.5,.5,2) | bind(rig)\n',
                        'a=plane(1,1,t=0,z0=1) | cloth()\n',
                        'def shape(lift=0) = box(1,1,1) | move(0,0,lift)\na=morph(shape,lift=0.4)\n'):
            for flag in ('--bake-ao','--optimize-map'):
                rejected=run(dynamic,flag,good=False)
                assert 'static' in rejected.stdout+rejected.stderr,(flag,rejected.stdout,rejected.stderr)
        run(geometry,'--merge','--optimize-map',good=False)
        print('Map optimization checks passed (box culling, gaps, material identity, coplanar merging, UV and transparent preservation, DSL/CLI parity, combined AO, static guard).')
        print('AO checks passed (opaque cover, open placement, transparent/masked/transmissive covers, attributes, CLI/DSL, radius, threads, invalid options, empty occluder BVH).')


if __name__ == '__main__':
    main()
