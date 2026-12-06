"""GLB verkleinern: COLOR_0 -> ubyte (normalized), JOINTS_0 -> ubyte, WEIGHTS_0 -> ubyte (normalized), NORMAL -> byte (normalized).
Nutzung: python optimize_glb.py in.glb out.glb"""
import json, struct, sys
import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}

def main(src, dst):
    d = open(src, 'rb').read(); n = struct.unpack('<I', d[12:16])[0]
    j = json.loads(d[20:20 + n]); bin0 = d[20 + n + 8:]
    # Animationen: Skalierung + Translation (ausser root/hips) entfernen, unbenutzte Accessoren verwerfen
    names = [nd.get('name') for nd in j['nodes']]
    for an in j.get('animations', []):
        keep = []
        for c in an['channels']:
            pth = c['target']['path']; nm = names[c['target']['node']]
            if pth == 'scale' or (pth == 'translation' and nm not in ('root', 'hips')): continue
            keep.append(c)
        an['channels'] = keep
        used = sorted({c['sampler'] for c in keep}); mp = {o: i for i, o in enumerate(used)}
        an['samplers'] = [an['samplers'][o] for o in used]
        for c in keep: c['sampler'] = mp[c['sampler']]
    ref = set()
    for m in j['meshes']:
        for p in m['primitives']:
            ref.update(p['attributes'].values())
            if 'indices' in p: ref.add(p['indices'])
    for sk in j.get('skins', []):
        if 'inverseBindMatrices' in sk: ref.add(sk['inverseBindMatrices'])
    for an in j.get('animations', []):
        for sm in an['samplers']: ref.add(sm['input']); ref.add(sm['output'])
    order = sorted(ref); amap = {o: i for i, o in enumerate(order)}
    accs = [j['accessors'][o] for o in order]
    for m in j['meshes']:
        for p in m['primitives']:
            p['attributes'] = {k: amap[v] for k, v in p['attributes'].items()}
            if 'indices' in p: p['indices'] = amap[p['indices']]
            for t in p.get('targets', []): pass
    for sk in j.get('skins', []):
        if 'inverseBindMatrices' in sk: sk['inverseBindMatrices'] = amap[sk['inverseBindMatrices']]
    for an in j.get('animations', []):
        for sm in an['samplers']: sm['input'] = amap[sm['input']]; sm['output'] = amap[sm['output']]
    j['accessors'] = accs
    bvs = j['bufferViews']; out = bytearray(); newbvs = []
    conv = {}
    for m in j['meshes']:
        for p in m['primitives']:
            for k, a in p['attributes'].items():
                if k in ('COLOR_0', 'JOINTS_0', 'WEIGHTS_0', 'NORMAL'): conv[a] = k
    for i, a in enumerate(j['accessors']):
        bv = bvs[a['bufferView']]; dt = CT[a['componentType']]; nc = NC[a['type']]; cnt = a['count']
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0); stride = bv.get('byteStride')
        isz = np.dtype(dt).itemsize * nc
        if stride and stride != isz:
            raw = np.frombuffer(bin0, np.uint8, count=stride * cnt, offset=off).reshape(cnt, stride)[:, :isz].copy(); arr = raw.view(dt).reshape(cnt, nc)
        else:
            arr = np.frombuffer(bin0, dt, count=cnt * nc, offset=off).reshape(cnt, nc)
        k = conv.get(i); target = None
        if k == 'COLOR_0':
            arr = np.clip(np.round(arr[:, :4].astype(np.float32) * 255), 0, 255).astype(np.uint8) if arr.shape[1] == 4 else np.concatenate([np.clip(np.round(arr * 255), 0, 255).astype(np.uint8), np.full((cnt, 1), 255, np.uint8)], 1)
            a['type'] = 'VEC4'; a['componentType'] = 5121; a['normalized'] = True; target = 34962
        elif k == 'JOINTS_0':
            arr = arr.astype(np.uint8); a['componentType'] = 5121; target = 34962
        elif k == 'WEIGHTS_0':
            arr = np.clip(np.round(arr * 255), 0, 255).astype(np.uint8); a['componentType'] = 5121; a['normalized'] = True; target = 34962
        elif k == 'NORMAL':
            arr = np.clip(np.round(arr * 127), -127, 127).astype(np.int8); pad = np.zeros((cnt, 1), np.int8); arr = np.concatenate([arr, pad], 1)
            a['componentType'] = 5120; a['normalized'] = True; target = 34962
            a['_pad'] = True
        for key in ('min', 'max'):
            if k in ('COLOR_0', 'JOINTS_0', 'WEIGHTS_0', 'NORMAL'): a.pop(key, None)
        data = np.ascontiguousarray(arr).tobytes()
        while len(out) % 4: out += b'\0'
        bvd = {'buffer': 0, 'byteOffset': len(out), 'byteLength': len(data)}
        if k and a.get('_pad'): bvd['byteStride'] = 4
        elif k in ('COLOR_0', 'JOINTS_0', 'WEIGHTS_0'): bvd['byteStride'] = 4
        t = bv.get('target', target)
        if k: t = 34962
        if t: bvd['target'] = t
        out += data
        newbvs.append(bvd); a['bufferView'] = len(newbvs) - 1; a.pop('byteOffset', None); a.pop('_pad', None)
    j['bufferViews'] = newbvs; j['buffers'] = [{'byteLength': len(out)}]
    while len(out) % 4: out += b'\0'
    js = json.dumps(j, separators=(',', ':')).encode()
    while len(js) % 4: js += b' '
    glb = struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(out)) + struct.pack('<I4s', len(js), b'JSON') + js + struct.pack('<I4s', len(out), b'BIN\0') + bytes(out)
    open(dst, 'wb').write(glb); print('optimized', len(d), '->', len(glb))

main(sys.argv[1], sys.argv[2])
