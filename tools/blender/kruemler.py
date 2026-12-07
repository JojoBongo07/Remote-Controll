"""
Gestrandet - Kruemler (Blender, headless).  Reproduzierbar:
    tools/.venv/bin/python tools/blender/kruemler.py              # Modell + Rig + Clips -> kruemler.glb (+ .blend)
    tools/.venv/bin/python tools/blender/kruemler.py --previews   # zusaetzlich Vorschau-PNGs (tools/blender/previews/kruemler_*.png)
    ... --quick  (nur wenige, schnelle Vorschauen)

Aufbau: Alle Teile als Einzelteile (Loft / Ikosphaere + Rauschen -> Subsurf -> Decimate = handgemachte Facetten),
rechte Haelfte per Mirror kopiert, zu EINEM Mesh verschmolzen (Gewichte pro Knochen, Beine/Fuehler weich ueber das Gelenk),
Vertexfarben = Facetten-Toenung + AO.  Blickrichtung: -Y (Blender) = +Z (glTF).  .L = +X.
Materialien (6): Body, Shell, Belly, KrGlow (emissiv, Fuehlerspitzen), EyeW (Weiss), Detail (Farbe ueber Vertexfarbe: Iris, Pupille, Mund).
Clips: Idle, Sneak, Run, Grab, Scared, Carry  (30 fps, Beine per eigenem IK-Loeser mit Fuss-Planting).
"""
import bpy, bmesh, math, os, sys, random
from math import pi, sin, cos, sqrt, radians
from mathutils import Vector, Matrix, Euler, Quaternion
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'kruemler.glb')
PREV = os.path.join(HERE, 'previews')
V = Vector

# ------------------------------------------------------------------ Materialien
def lin(h):
    h = h.lstrip('#'); r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (f(r), f(g), f(b), 1)

MAT_DEF = [  # name, color, rough, emissive
    ('Body',   '#9a6a8c', 0.78, None),
    ('Shell',  '#5e3550', 0.85, None),
    ('Belly',  '#c98f4f', 0.80, None),
    ('KrGlow', '#ffc04d', 0.30, '#ff8f1a'),
    ('EyeW',   '#fbf6ee', 0.22, None),
    ('Detail', '#ffffff', 0.45, None),     # Farbe kommt aus der Vertexfarbe (Iris, Pupille, Mund, Erz)
]
MATS = {}; MATCOL = {}
def make_mats():
    for i, (n, c, r, em) in enumerate(MAT_DEF):
        mat = bpy.data.materials.new(n); mat.use_nodes = True
        nt = mat.node_tree; b = nt.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = (1, 1, 1, 1); MATCOL[n] = lin(c)
        b.inputs['Roughness'].default_value = r; b.inputs['Metallic'].default_value = 0.0
        # Vertexfarbe * Basisfarbe (wie glTF es beim Export macht)
        ca = nt.nodes.new('ShaderNodeVertexColor'); ca.layer_name = 'Col'
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1.0
        mx.inputs[6].default_value = (1, 1, 1, 1)   # Materialfarbe steckt in der Vertexfarbe (glTF-Export liest keine Mix-Knoten)
        nt.links.new(ca.outputs['Color'], mx.inputs[7]); nt.links.new(mx.outputs[2], b.inputs['Base Color'])
        if em:
            b.inputs['Emission Color'].default_value = lin(em); b.inputs['Emission Strength'].default_value = 0.9
        MATS[n] = (i, mat)
MAT_ORDER = [m[0] for m in MAT_DEF]

# ------------------------------------------------------------------ Hilfsfunktionen
def hn(p, seed=0):
    s = sin(p[0] * 12.9898 + p[1] * 78.233 + p[2] * 37.719 + seed * 4.1) * 43758.5453
    return s - math.floor(s)

def xf(bm, loc=(0, 0, 0), rot=(0, 0, 0), sc=(1, 1, 1)):
    m = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1))
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts[:]); return bm

def to_obj(bm, name='t'):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); return ob

def from_obj_eval(ob):
    dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg); me2 = bpy.data.meshes.new_from_object(ev)
    nb = bmesh.new(); nb.from_mesh(me2); bpy.data.meshes.remove(me2); return nb

def kill(ob):
    me = ob.data; bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)

def subsurf(bm, lv=1):
    ob = to_obj(bm); md = ob.modifiers.new('s', 'SUBSURF'); md.levels = lv; md.render_levels = lv
    nb = from_obj_eval(ob); kill(ob); return nb

def decim(bm, ratio):
    """Collapse-Decimate -> unregelmaessige, handgemacht wirkende Facetten"""
    ob = to_obj(bm); md = ob.modifiers.new('d', 'DECIMATE'); md.decimate_type = 'COLLAPSE'; md.ratio = ratio
    nb = from_obj_eval(ob); kill(ob)
    bmesh.ops.triangulate(nb, faces=nb.faces[:]); return nb

def mirror(bm):
    nb = bm.copy(); bmesh.ops.transform(nb, matrix=Matrix.Diagonal((-1, 1, 1, 1)), verts=nb.verts[:])
    bmesh.ops.reverse_faces(nb, faces=nb.faces[:]); return nb

def jitter(bm, amt, seed=0):
    for v in bm.verts:
        v.co += V((hn(v.co, seed) - .5, hn(v.co, seed + 1) - .5, hn(v.co, seed + 2) - .5)) * 2 * amt
    return bm

def blob(rad, loc=(0, 0, 0), rot=(0, 0, 0), sub=2, jit=0.05, seed=1, keep=None):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    for v in bm.verts:
        j = 1 + (hn(v.co, seed) - .5) * 2 * jit
        v.co = V((v.co.x * rad[0] * j, v.co.y * rad[1] * j, v.co.z * rad[2] * j))
    if keep:
        bad = [f for f in bm.faces if not keep(f.calc_center_median())]
        bmesh.ops.delete(bm, geom=bad, context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    return xf(bm, loc, rot)

def uvs(rad, loc=(0, 0, 0), rot=(0, 0, 0), seg=12, rings=8):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0)
    return xf(bm, loc, rot, rad)

def loftY(secs, seg=14, sq=2.4):
    """Loft entlang Y.  secs: (y, rx, rz, cz[, cx])  -> Querschnitt = Superellipse in XZ."""
    bm = bmesh.new(); rings = []
    for s in secs:
        y, rx, rz, cz = s[:4]; cx = s[4] if len(s) > 4 else 0
        ring = []
        for i in range(seg):
            a = 2 * pi * i / seg; c, sn = cos(a), sin(a); k = (abs(c) ** sq + abs(sn) ** sq) ** (1 / sq)
            ring.append(bm.verts.new((cx + rx * c / k, y, cz + rz * sn / k)))
        rings.append(ring)
    for r in range(len(rings) - 1):
        for i in range(seg):
            bm.faces.new((rings[r][i], rings[r + 1][i], rings[r + 1][(i + 1) % seg], rings[r][(i + 1) % seg]))
    bm.faces.new(rings[0]); bm.faces.new(rings[-1][::-1])
    return bm

def limb(pts, radii, seg=7, n=3, flat=1.0):
    """Roehre entlang Punkten (Catmull-Rom), radii = Radius je Stuetzpunkt (linear interpoliert). flat: Breite/Tiefe."""
    P = [V(p) for p in pts]; path = []; rad = []
    for i in range(len(P) - 1):
        p0 = P[max(0, i - 1)]; p1 = P[i]; p2 = P[i + 1]; p3 = P[min(len(P) - 1, i + 2)]
        for j in range(n):
            t = j / n; t2, t3 = t * t, t * t * t
            path.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
            rad.append(radii[i] + (radii[i + 1] - radii[i]) * t)
    path.append(P[-1]); rad.append(radii[-1])
    bm = bmesh.new(); rings = []; prev = None
    for i, p in enumerate(path):
        T = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        if prev is None:
            ref = V((0, 0, 1)) if abs(T.z) < 0.9 else V((1, 0, 0)); N = T.cross(ref).normalized()
        else:
            N = (prev - T * prev.dot(T)).normalized()
        prev = N; Bv = T.cross(N)
        rings.append([bm.verts.new(p + (N * cos(2 * pi * k / seg) * flat + Bv * sin(2 * pi * k / seg)) * rad[i]) for k in range(seg)])
    for a in range(len(rings) - 1):
        for k in range(seg):
            bm.faces.new((rings[a][k], rings[a][(k + 1) % seg], rings[a + 1][(k + 1) % seg], rings[a + 1][k]))
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    return bm

# ------------------------------------------------------------------ Skelett
def bn(name, par, h, t): return (name, par, h, t)
BONES = [
    bn('root', None, (0, 0, 0), (0, 0, 0.10)),
    bn('body', 'root', (0, 0.10, 0.43), (0, -0.12, 0.45)),
    bn('head', 'body', (0, -0.28, 0.54), (0, -0.50, 0.58)),
    bn('smile', 'head', (0, -0.66, 0.50), (0, -0.70, 0.50)),
    bn('mouth', 'head', (0, -0.72, 0.50), (0, -0.76, 0.50)),
    bn('shell', 'body', (0, -0.02, 0.70), (0, 0.12, 0.72)),
    bn('shell2', 'shell', (0, 0.14, 0.72), (0, 0.30, 0.64)),
    bn('shell3', 'shell2', (0, 0.34, 0.62), (0, 0.55, 0.50)),
    bn('hold', 'body', (0, -0.53, 0.26), (0, -0.59, 0.26)),
]
EYE_C = (0.150, -0.465, 0.715)
EYE_DIR = V((0.30, -0.92, 0.12)).normalized()
ANT = {'base': (0.08, -0.335, 0.785), 'mid': (0.125, -0.365, 0.925), 'tip': (0.205, -0.41, 1.06)}
LEG = {  # hip, knee, ankle  (fuer +X)
    'f': ((0.25, -0.17, 0.44), (0.41, -0.22, 0.245), (0.36, -0.345, 0.085)),
    'h': ((0.28, 0.27, 0.42), (0.47, 0.15, 0.225), (0.43, 0.245, 0.075)),
}
for sfx, s in ((".L", 1), (".R", -1)):
    BONES.append(bn('eye' + sfx, 'head', (s * EYE_C[0], EYE_C[1], EYE_C[2]), (s * EYE_C[0] + s * EYE_DIR.x * .1, EYE_C[1] + EYE_DIR.y * .1, EYE_C[2] + EYE_DIR.z * .1)))
    BONES.append(bn('ant1' + sfx, 'head', (s * ANT['base'][0], ANT['base'][1], ANT['base'][2]), (s * ANT['mid'][0], ANT['mid'][1], ANT['mid'][2])))
    BONES.append(bn('ant2' + sfx, 'ant1' + sfx, (s * ANT['mid'][0], ANT['mid'][1], ANT['mid'][2]), (s * ANT['tip'][0], ANT['tip'][1], ANT['tip'][2])))
    for k, nm in (('f', 'fleg'), ('h', 'hleg')):
        hp, kn, an = LEG[k]
        foot = (s * an[0], an[1] - (0.07 if k == 'f' else -0.01), 0.03)
        BONES.append(bn(nm + '1' + sfx, 'body', (s * hp[0], hp[1], hp[2]), (s * kn[0], kn[1], kn[2])))
        BONES.append(bn(nm + '2' + sfx, nm + '1' + sfx, (s * kn[0], kn[1], kn[2]), (s * an[0], an[1], an[2])))
BNAMES = [b[0] for b in BONES]

def make_armature():
    bpy.ops.object.armature_add(location=(0, 0, 0)); arm = bpy.context.object; arm.name = 'Armature'; arm.data.name = 'Armature'
    bpy.ops.object.mode_set(mode='EDIT'); eb = arm.data.edit_bones
    for b in list(eb): eb.remove(b)
    for n, par, h, t in BONES:
        e = eb.new(n); e.head = h; e.tail = t
        if par: e.parent = eb[par]
    bpy.ops.object.mode_set(mode='OBJECT'); return arm

# ------------------------------------------------------------------ Master-Mesh
MASTER = None; DEF = None; GROUPS = {}; STAT = {}; FACE_COL = []; FACE_PART = []
def master_init():
    global MASTER, DEF
    MASTER = bmesh.new(); DEF = MASTER.verts.layers.deform.verify()
    for i, b in enumerate(BNAMES): GROUPS[b] = i

def commit(bm, bone, mat, smooth=False, col=None, tag='', matfn=None, colfn=None):
    """bone: Name oder Funktion(co)->{bone: w}.  mat: Name oder matfn(face)->Name.  col: feste Vertexfarbe (fuer Detail)."""
    bm.normal_update(); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    vm = {}
    for v in bm.verts:
        nv = MASTER.verts.new(v.co)
        if isinstance(bone, str): nv[DEF][GROUPS[bone]] = 1.0
        else:
            for b, w in bone(v.co).items(): nv[DEF][GROUPS[b]] = w
        vm[v] = nv
    n = 0
    for f in bm.faces:
        try: nf = MASTER.faces.new([vm[v] for v in f.verts])
        except ValueError: continue
        m = matfn(f) if matfn else mat
        nf.material_index = MATS[m][0]; nf.smooth = smooth
        c = colfn(f) if colfn else col
        FACE_COL.append(c); FACE_PART.append((tag, m)); n += 1
    STAT[tag or str(bone)] = STAT.get(tag or str(bone), 0) + sum(len(f.verts) - 2 for f in bm.faces)
    MASTER.verts.ensure_lookup_table(); bm.free()

def pair(fn, bone_fmt, mat, **kw):
    """fn(sign)->bmesh   (x-Seite wird einmal gebaut und gespiegelt)"""
    a = fn(1); b = mirror(a.copy())
    for bm, sfx in ((a, '.L'), (b, '.R')):
        commit(bm, bone_fmt.replace('%', sfx) if isinstance(bone_fmt, str) else bone_fmt(sfx), mat, **kw)

# ------------------------------------------------------------------ Modell
BODY_C = '#9a6a8c'
def build_model(arm):
    master_init()
    # --- Koerper: Loft -> Subsurf -> Decimate. Bauch (ochre) per Flaechenlage
    secs = [(-0.25, 0.05, 0.05, 0.45), (-0.23, 0.2, 0.18, 0.45), (-0.15, 0.29, 0.25, 0.45), (0.0, 0.335, 0.285, 0.44), (0.22, 0.34, 0.285, 0.43),
            (0.40, 0.26, 0.22, 0.42), (0.50, 0.14, 0.13, 0.405), (0.54, 0.03, 0.03, 0.40)]
    body = loftY(secs, seg=16, sq=2.3)
    for v in body.verts:   # flacher, ausladender Bauch
        if v.co.z < 0.43: v.co.z = 0.43 + (v.co.z - 0.43) * 0.80
    body = subsurf(body, 2); body = decim(body, 0.125)
    def belly(f):
        c = f.calc_center_median(); n = f.normal
        if n.z < -0.10 and c.y < 0.40: return 'Belly'
        if n.y < -0.25 and abs(c.x) < 0.27 and c.z < 0.54: return 'Belly'
        return 'Body'
    commit(body, 'body', None, tag='body', matfn=belly)

    # --- Kopf: ein Loft (Schaedel -> breite Schnauze), Kehle ochre
    hs = [(-0.24, 0.05, 0.05, 0.57), (-0.27, 0.20, 0.17, 0.57), (-0.36, 0.28, 0.225, 0.575), (-0.47, 0.285, 0.215, 0.565),
          (-0.58, 0.265, 0.175, 0.535), (-0.67, 0.235, 0.135, 0.505), (-0.725, 0.175, 0.105, 0.49), (-0.76, 0.09, 0.07, 0.485), (-0.775, 0.025, 0.03, 0.482)]
    head = loftY(hs, seg=16, sq=2.2)
    head = subsurf(head, 2); head = decim(head, 0.125)
    def throat(f):
        n = f.normal; c = f.calc_center_median()
        return 'Belly' if (n.z < -0.62 and c.y < -0.40 and c.z < 0.48) else 'Body'
    # Kopf-Objekt fuer Raycasts (Lächeln, Nasenloecher) merken
    hobj = to_obj(head.copy(), 'headRay')
    commit(head, 'head', None, tag='head', matfn=throat)

    def surf(x, z, y0=-1.4, off=0.004, direction=(0, 1, 0)):
        o = V((x, y0, z)); ok, loc, nor, idx = hobj.ray_cast(o, V(direction))
        return (loc + nor * off, nor) if ok else (V((x, -0.7, z)), V((0, -1, 0)))

    # --- Schnauze: Laecheln (Linie ueber die Schnauzenfront) + Nasenloecher
    pts = []
    for i in range(13):
        u = -1 + 2 * i / 12
        x = 0.215 * u; z = 0.468 + 0.065 * u * u
        p, nr = surf(x, z, off=0.0035); pts.append(p)
    sm = limb(pts, [0.005, 0.0105, 0.0125, 0.0125, 0.0125, 0.0125, 0.0125, 0.0125, 0.0125, 0.0125, 0.0125, 0.0105, 0.005], seg=5, n=1, flat=1.0)
    commit(sm, 'smile', 'Detail', col=(0.20, 0.09, 0.14), tag='smile')
    # Mundgruebchen
    for s in (1, -1):
        p, nr = surf(s * 0.215, 0.525, off=0.003)
        d = blob((0.016, 0.016, 0.016), p, sub=1, jit=0.0)
        commit(d, 'smile', 'Detail', col=(0.20, 0.09, 0.14), tag='smile')
    for s in (1, -1):   # Nasenloecher (von oben)
        ok, loc, nor, idx = hobj.ray_cast(V((s * 0.055, -0.70, 0.9)), V((0, 0, -1)))
        if ok: commit(blob((0.02, 0.015, 0.009), loc + V((0, 0, 0.0)), sub=1, jit=0.0), 'head', 'Detail', col=(0.16, 0.07, 0.12), tag='nose')
    # offener Mund (Scared): dunkelrote Scheibe + Zunge, per Knochen 'mouth' ein-/ausgeblendet
    p, nr = surf(0.0, 0.455, off=0.0)
    q = nr.to_track_quat('Z', 'Y').to_euler()
    om = blob((0.15, 0.10, 0.02), p - nr * 0.012, q, sub=2, jit=0.0)
    commit(om, 'mouth', 'Detail', col=(0.10, 0.015, 0.04), tag='mouth', smooth=True)
    tg = blob((0.085, 0.045, 0.012), p - nr * 0.002 + V((0, 0, -0.04)), q, sub=1, jit=0.0)
    commit(tg, 'mouth', 'Detail', col=(0.85, 0.34, 0.42), tag='mouth', smooth=True)
    kill(hobj)

    # --- Augen (je 4 Einzelmeshes: Sklera, Iris, Pupille, Glanzlicht)
    d = EYE_DIR; q = d.to_track_quat('Z', 'Y').to_euler()   # lokales +Z -> Blickrichtung
    def eye(s):
        bm = uvs((0.108, 0.108, 0.108), (0, 0, 0), seg=12, rings=8); xf(bm, EYE_C); return bm
    pair(eye, 'eye%', 'EyeW', smooth=True, tag='sclera')
    def iris(s):
        c = V(EYE_C); bm = uvs((0.097, 0.097, 0.034), (0, 0, 0), seg=12, rings=5); xf(bm, (0, 0, 0), q); xf(bm, c + d * 0.079); return bm
    pair(iris, 'eye%', 'Detail', smooth=True, col=(0.96, 0.50, 0.08), tag='iris')
    def pup(s):
        c = V(EYE_C); bm = uvs((0.056, 0.060, 0.022), (0, 0, 0), seg=10, rings=5); xf(bm, (0, 0, 0), q); xf(bm, c + d * 0.101); return bm
    pair(pup, 'eye%', 'Detail', smooth=True, col=(0.06, 0.03, 0.05), tag='pupil')
    def hl(s):
        c = V(EYE_C) + d * 0.117 + V((-0.016, 0, 0.024)); bm = uvs((0.021, 0.021, 0.009), (0, 0, 0), seg=6, rings=4); xf(bm, (0, 0, 0), q); xf(bm, c); return bm
    pair(hl, 'eye%', 'EyeW', smooth=True, tag='highlight')
    def hl2(s):
        c = V(EYE_C) + d * 0.110 + V((0.014, 0, -0.02)); bm = uvs((0.010, 0.010, 0.006), (0, 0, 0), seg=5, rings=3); xf(bm, (0, 0, 0), q); xf(bm, c); return bm
    pair(hl2, 'eye%', 'EyeW', smooth=True, tag='highlight')

    # --- Fuehler: Stiel (weich auf 2 Knochen) + leuchtende Spitze
    def ant_stalk(s):
        pts = [ANT['base'], (0.095, -0.345, 0.85), ANT['mid'], (0.16, -0.39, 1.0), ANT['tip']]
        bm = limb(pts, [0.024, 0.021, 0.019, 0.017, 0.015], seg=6, n=3); return bm
    def ant_w(sfx):
        mid = V(ANT['mid']).z
        def f(co):
            t = max(0.0, min(1.0, (co.z - (mid - 0.06)) / 0.12)); t = t * t * (3 - 2 * t)
            return {'ant1' + sfx: 1 - t, 'ant2' + sfx: t} if 0 < t < 1 else ({'ant1' + sfx: 1.0} if t <= 0 else {'ant2' + sfx: 1.0})
        return f
    pair(ant_stalk, ant_w, 'Body', tag='antenna')
    def ant_base(s):
        return blob((0.04, 0.04, 0.024), ANT['base'], sub=1, jit=0.04, seed=3)
    pair(ant_base, 'ant1%', 'Body', tag='antenna')
    def ant_tip(s):
        t = ANT['tip']; return uvs((0.05, 0.05, 0.05), (t[0] + 0.012, t[1] - 0.01, t[2] + 0.025), seg=10, rings=7)
    pair(ant_tip, 'ant2%', 'KrGlow', smooth=True, tag='tip')

    # --- Panzer: 3 ueberlappende, kantige Plattenschilde (dunkle Pflaume)
    def plate(c, r, rot, seed, sub=2, jit=0.11):
        return blob(r, c, rot, sub=sub, jit=jit, seed=seed, keep=lambda p: p.z > -0.35 * r[2])
    commit(plate((0, -0.07, 0.76), (0.34, 0.27, 0.22), (radians(-6), 0, 0), 11), 'shell', 'Shell', tag='plate1')
    commit(plate((0, 0.15, 0.70), (0.46, 0.33, 0.25), (radians(-14), 0, 0), 23), 'shell2', 'Shell', tag='plate2')
    commit(plate((0, 0.39, 0.54), (0.45, 0.27, 0.24), (radians(-36), 0, 0), 37), 'shell3', 'Shell', tag='plate3')
    # kleine Splitter / Kanten (Detailreichtum)
    for i, (c, r) in enumerate([((0.17, -0.21, 0.66), (0.07, 0.06, 0.04)), ((-0.19, 0.0, 0.73), (0.075, 0.065, 0.04)), ((0.0, 0.43, 0.54), (0.08, 0.05, 0.04)), ((0.23, 0.2, 0.7), (0.06, 0.06, 0.035))]):
        commit(blob(r, c, (0.3 * i, 0.2, 0.5 * i), sub=1, jit=0.12, seed=40 + i), 'shell2' if i in (0, 3) else ('shell' if i == 1 else 'shell3'), 'Shell', tag='chip')

    # --- Beine: weich geskinnter Roehrenloft + Fuss/Hand starr am Unterknochen
    for k, nm in (('h', 'hleg'), ('f', 'fleg')):
        hp, kn, an = LEG[k]
        def leg_mesh(s, k=k, hp=hp, kn=kn, an=an):
            H, K, A = V(hp), V(kn), V(an); mid1 = (H + K) / 2 + V((0, 0, 0.03)); mid2 = (K + A) / 2
            if k == 'h':
                pts = [H + V((-0.08, -0.02, 0.03)), H, mid1, K, mid2, A]; rad = [0.20, 0.20, 0.175, 0.14, 0.115, 0.105]
            else:
                pts = [H + V((-0.07, 0, 0.03)), H, mid1, K, mid2, A]; rad = [0.125, 0.125, 0.105, 0.088, 0.076, 0.068]
            bm = limb(pts, rad, seg=7, n=2, flat=1.0); jitter(bm, 0.004, 9 + (k == 'h')); return bm
        def leg_w(sfx, hp=hp, kn=kn, nm=nm):
            u = V(kn) - V(hp)   # Gewicht ueber Projektion entlang Oberschenkel -> Knie
            kv = V((kn[0], kn[1], kn[2]))
            def f(co):
                c = V((abs(co.x), co.y, co.z)); t = (c - V(hp)).dot(u) / u.dot(u)   # 0 Hueft, 1 Knie
                w = max(0.0, min(1.0, (t - 0.80) / 0.44)); w = w * w * (3 - 2 * w)
                return {nm + '1' + sfx: 1 - w, nm + '2' + sfx: w} if 0 < w < 1 else ({nm + '1' + sfx: 1.0} if w <= 0 else {nm + '2' + sfx: 1.0})
            return f
        pair(leg_mesh, leg_w, 'Body', tag=nm)
        def foot(s, k=k, an=an):
            if k == 'h':
                bm = blob((0.115, 0.15, 0.052), (an[0] + 0.01, an[1] - 0.075, 0.048), (0, 0, radians(-8)), sub=2, jit=0.05, seed=61)
                for j, (tx, ty) in enumerate([(-0.075, -0.115), (0.0, -0.17), (0.075, -0.125)]):
                    t = blob((0.043, 0.055, 0.036), (an[0] + 0.01 + tx, an[1] + ty - 0.05, 0.036), (0, 0, radians(-8 + (j - 1) * 10)), sub=1, jit=0.05, seed=70 + j)
                    bm = join(bm, t)
            else:
                bm = blob((0.075, 0.105, 0.045), (an[0] + 0.0, an[1] - 0.055, 0.045), (0, 0, radians(-6)), sub=2, jit=0.05, seed=62)
                for j, tx in enumerate((-0.05, 0.0, 0.05)):
                    t = blob((0.03, 0.058, 0.03), (an[0] + tx, an[1] - 0.135 - (0.01 if j == 1 else 0), 0.03), (0, 0, 0), sub=1, jit=0.05, seed=80 + j)
                    bm = join(bm, t)
            return bm
        pair(foot, nm + '2%', 'Body', tag=nm + 'foot')

    # --- Erz-Brocken (Pebble) in den Haenden (separates Objekt, an 'hold' gebunden)
    return None

def join(a, b): return merge_bm(a, b)

def merge_bm(a, b):
    vm = {}
    for v in b.verts: vm[v] = a.verts.new(v.co)
    for f in b.faces:
        try: a.faces.new([vm[v] for v in f.verts])
        except ValueError: pass
    b.free(); return a

# ------------------------------------------------------------------ Pebble
def make_pebble(arm):
    bm = blob((0.13, 0.12, 0.125), (0, 0, 0), (0.4, 0.3, 0.1), sub=1, jit=0.16, seed=91)
    ob = to_obj(bm, 'Pebble'); me = ob.data
    for p in me.polygons: p.use_smooth = False; p.material_index = MATS['Detail'][0]
    for n in MAT_ORDER: me.materials.append(MATS[n][1])
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
    rnd = random.Random(5)
    for p in me.polygons:
        k = 0.82 + 0.26 * rnd.random()
        for li in p.loop_indices: ca.data[li].color = (0.93 * k, 0.70 * k, 0.30 * k, 1)
    me.color_attributes.active_color = ca
    hp = V(BONE_POS['hold'][0])
    ob.location = hp
    ob.parent = arm; ob.parent_type = 'BONE'; ob.parent_bone = 'hold'
    bpy.context.view_layer.update()
    pm = ob.matrix_world @ ob.matrix_basis.inverted()
    ob.matrix_parent_inverse = pm.inverted(); bpy.context.view_layer.update()
    return ob

BONE_POS = {b[0]: (b[2], b[3]) for b in BONES}

# ------------------------------------------------------------------ Fertigstellen (Mesh, Vertexfarben)
def finish_master(arm):
    me = bpy.data.meshes.new('Kruemler'); MASTER.to_mesh(me); MASTER.free()
    for n in MAT_ORDER: me.materials.append(MATS[n][1])
    ob = bpy.data.objects.new('Kruemler', me); bpy.context.collection.objects.link(ob)
    for b in BNAMES: ob.vertex_groups.new(name=b)
    # Vertexfarbe: pro Flaeche leichte Tonvariation (handgemachter Facetten-Look) + AO nach Hoehe/Normale
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
    rnd = random.Random(3)
    for pi_, p in enumerate(me.polygons):
        tag, m = FACE_PART[pi_]; base = FACE_COL[pi_]
        c = p.center; n = p.normal
        if m == 'KrGlow': k = 1.0
        elif m in ('EyeW',): k = 1.0
        else:
            v = 0.96 + 0.12 * hn(c * 53.0, 3)
            ao = 0.80 + 0.20 * min(1.0, max(0.0, c.z / 0.55))
            ao *= 0.88 + 0.12 * (n.z * 0.5 + 0.5)
            if tag in ('plate1', 'plate2', 'plate3', 'chip'): ao = 0.80 + 0.28 * min(1.0, max(0.0, (c.z - 0.35) / 0.4)); v = 0.88 + 0.2 * hn(c * 47.0, 5)
            k = v * ao
        col = (MATCOL[m][0] * k, MATCOL[m][1] * k, MATCOL[m][2] * k, 1) if base is None else (base[0] * k, base[1] * k, base[2] * k, 1)
        if tag in ('iris',): col = (base[0], base[1], base[2], 1)
        for li in p.loop_indices: ca.data[li].color = col
    me.color_attributes.active_color = ca
    ob.parent = arm; md = ob.modifiers.new('Armature', 'ARMATURE'); md.object = arm
    return ob

# ------------------------------------------------------------------ Rig / Animation
def eul(e):
    cx, cy, cz = cos(e[0]), cos(e[1]), cos(e[2]); sx, sy, sz = sin(e[0]), sin(e[1]), sin(e[2])
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]); Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]); Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx

EZ = np.array([0, 0, 1.0])
def solve_leg(H, K, A, tgt, Wb, p0, bias, tilt_w, kpref=None, wk=0.0):
    """2-Knochen-IK in Rest-Koerperraum. p = [e1(3), d, f] (W1 = eul(e1), W2 = eul((d,0,f))). Liefert p."""
    def res(p):
        W1 = eul(p[:3]); W2 = eul((p[3], 0, p[4]))
        pos = H + W1 @ (K - H) + W1 @ W2 @ (A - K)
        R = Wb @ W1 @ W2
        extra = []
        if kpref is not None: extra = [sqrt(wk) * (H + W1 @ (K - H) - kpref)]
        return np.concatenate(extra + [sqrt(3000) * (pos - tgt), sqrt(0.06) * (p[:3] - bias[:3]), sqrt(0.12) * (p[3:] - bias[3:]), sqrt(tilt_w) * (R @ EZ - EZ)])
    p = np.array(p0, float); mu = 1e-2; r = res(p); c = r @ r
    for _ in range(40):
        J = np.zeros((len(r), 5))
        for j in range(5):
            q = p.copy(); q[j] += 1e-4; J[:, j] = (res(q) - r) / 1e-4
        for _k in range(6):
            dp = np.linalg.solve(J.T @ J + mu * np.eye(5), -J.T @ r)
            q = p + dp; rq = res(q); cq = rq @ rq
            if cq < c: p, r, c = q, rq, cq; mu = max(mu * 0.4, 1e-6); break
            mu *= 4
        else: break
    return p

LEGKEYS = [('fl', 'f', '.L', 1), ('fr', 'f', '.R', -1), ('hl', 'h', '.L', 1), ('hr', 'h', '.R', -1)]
class Rig:
    def __init__(self, arm):
        self.arm = arm; self.R = {b.name: np.array(b.matrix_local.to_3x3()) for b in arm.data.bones}
        self.Rm = {b.name: b.matrix_local.to_3x3() for b in arm.data.bones}
        for pb in arm.pose.bones: pb.rotation_mode = 'QUATERNION'
        self.P = np.array(BONE_POS['body'][0]); self.legs = {}; self.prev = {}
        for key, kind, sfx, sg in LEGKEYS:
            nm = 'fleg' if kind == 'f' else 'hleg'
            H = np.array(BONE_POS[nm + '1' + sfx][0]); K = np.array(BONE_POS[nm + '1' + sfx][1]); A = np.array(BONE_POS[nm + '2' + sfx][1])
            self.legs[key] = (H, K, A, nm + '1' + sfx, nm + '2' + sfx)
            self.prev[key] = np.zeros(5)
        self.rest_ank = {k: v[2].copy() for k, v in self.legs.items()}
        # Eye: lokale Achse, die am staerksten vertikal liegt (fuer Blinzeln)
        self.eye_axis = {}
        for sfx in ('.L', '.R'):
            Rc = self.Rm['eye' + sfx]; best = max((0, 2), key=lambda i: abs(Rc[2][i])); self.eye_axis[sfx] = best

    def reset_warm(self):
        for k in self.prev: self.prev[k] = np.zeros(5)

    def apply(self, pose, frame=None):
        P = self.P
        rt = np.array(pose.get('root_t', (0, 0, 0)), float); bt = np.array(pose.get('body_t', (0, 0, 0)), float)
        Wb = eul(pose.get('body', (0, 0, 0)))
        W = {}   # bone -> 3x3 world-axis rotation
        for b in BNAMES:
            if b in pose and isinstance(pose[b], (tuple, list)): W[b] = eul(pose[b])
        W['body'] = Wb
        feet = pose.get('feet', {}); fbody = pose.get('feet_body', {}); bias = pose.get('leg_bias', {}); tilt = pose.get('tilt', {})
        for key, kind, sfx, sg in LEGKEYS:
            H, K, A, b1, b2 = self.legs[key]
            if key in fbody: tl = np.array(fbody[key], float)
            else:
                off = np.array(feet.get(key, (0, 0, 0)), float); tw = self.rest_ank[key] + off
                tl = P + Wb.T @ (tw - rt - bt - P)
            bi = np.array(bias.get(key, (0, 0, 0, 0, 0)), float)
            kp = pose.get('kpref', {}).get(key)
            p = solve_leg(H, K, A, tl, Wb, self.prev[key], bi, tilt.get(key, 6.0), None if kp is None else np.array(kp[0], float), 0.0 if kp is None else kp[1])
            self.prev[key] = p
            W[b1] = eul(p[:3]); W[b2] = eul((p[3], 0, p[4]))
        for pb in self.arm.pose.bones:
            n = pb.name; Rc = self.R[n]
            Wn = W.get(n, np.eye(3)); q = Matrix((Rc.T @ Wn @ Rc).tolist()).to_quaternion()
            pb.rotation_quaternion = q
            loc = V((0, 0, 0))
            if n == 'root': loc = self.Rm[n].inverted() @ V(rt.tolist())
            if n == 'body': loc = self.Rm[n].inverted() @ V(bt.tolist())
            if n == 'hold' and 'hold_t' in pose: loc = self.Rm[n].inverted() @ V(pose['hold_t'])
            pb.location = loc
            sc = [1.0, 1.0, 1.0]
            if n.startswith('eye'):
                a = self.eye_axis[n[3:]]; es = pose.get('eye', 1.0); big = pose.get('eyebig', 1.0)
                sc = [big, big, big]; sc[a] = big * es
            elif n == 'mouth': k = pose.get('mouth', 0.02); sc = [k, k, k]
            elif n == 'smile': k = pose.get('smile', 1.0); sc = [k, k, k]
            pb.scale = sc
            if frame is not None:
                pb.keyframe_insert('rotation_quaternion', frame=frame)
                if n in ('root', 'body', 'hold'): pb.keyframe_insert('location', frame=frame)
                if n.startswith('eye') or n in ('mouth', 'smile'): pb.keyframe_insert('scale', frame=frame)

# ---- Clip-Bausteine
def sm(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def S(x): return sin(2 * pi * x)
def C(x): return cos(2 * pi * x)

def foot_off(ph, S_, Hh, duty):
    """Fussversatz (dy, dz) im Koerperraum. Vorwaerts = -Y. Stand: Fuss gleitet nach hinten (+Y), Schwung: nach vorn (-Y) mit Hub."""
    ph %= 1.0
    if ph < duty:
        u = ph / duty; return (S_ / 2 - S_ * u, 0.0)
    u = (ph - duty) / (1 - duty); return (-S_ / 2 + S_ * sm(u), Hh * sin(pi * u) ** 1.2)

def gait(t, Sf, Sh, Hf, Hh, duty, side=0.0, front_lead=0.0):
    f = {}
    ph = {'fl': 0.0 + front_lead, 'hr': 0.0, 'fr': 0.5 + front_lead, 'hl': 0.5}
    for k, p in ph.items():
        d = foot_off(t + p, Sf if k[0] == 'f' else Sh, Hf if k[0] == 'f' else Hh, duty)
        f[k] = (0.0, d[0], d[1])
    return f

def antennae(t, amp=1.0, base_rx=0.0, lag=0.12, fr=1.0, spread=0.0):
    d = {}
    for sfx, sg in (('.L', 1), ('.R', -1)):
        ph = 0.0 if sg > 0 else 0.23
        d['ant1' + sfx] = (base_rx + 0.10 * amp * S(fr * t + ph), 0.0, sg * spread + 0.07 * amp * C(fr * t * 0.5 + ph))
        d['ant2' + sfx] = (0.0 + 0.20 * amp * S(fr * t + ph - lag), 0.0, 0.14 * amp * C(fr * t + ph - lag))
    return d

def blink(t, centers=(0.35, 0.83), w=0.035):
    v = 1.0
    for c in centers:
        d = abs((t - c + 0.5) % 1.0 - 0.5)
        if d < w: v = min(v, 0.12 + 0.88 * (d / w) ** 1.5)
    return v

# Ruhepunkt der Haende am Brustkorb (Koerperraum) fuer Idle / Grab / Carry
HOLD = np.array(BONE_POS['hold'][0])
def hands_hold(sg, spread=0.15, dz=0.0, dy=0.0):
    return (sg * spread, HOLD[1] + 0.02 + dy, HOLD[2] - 0.01 + dz)

def clip_idle(t):
    br = S(t)
    pose = {'body_t': (0, 0, 0.007 * br), 'body': (0.012 * br, 0.0, 0.025 * S(t * 0.5)), 'head': (-0.04 + 0.02 * br, 0.0, 0.22 * S(t * 0.5 + 0.1) + 0.05),
            'shell': (-0.015 * br, 0, 0), 'shell2': (-0.01 * S(t - 0.08), 0, 0), 'shell3': (-0.012 * S(t - 0.16), 0, 0)}
    pose.update(antennae(t, 1.0, 0.0, 0.14, 1.0))
    # Vorderpfoten vor der Brust, leichtes Fingerspiel
    pose['feet_body'] = {'fl': (0.19 + 0.005 * S(t), -0.45 + 0.01 * C(t), 0.215 + 0.012 * S(t + 0.2)), 'fr': (-0.19 - 0.005 * S(t), -0.45 + 0.01 * C(t + .3), 0.215 + 0.012 * S(t + 0.5))}
    pose['kpref'] = {'fl': ((0.42, -0.14, 0.24), 25.0), 'fr': ((-0.42, -0.14, 0.24), 25.0)}
    pose['tilt'] = {'fl': 0.05, 'fr': 0.05}
    pose['eye'] = blink(t); pose['feet'] = {'hl': (0, 0, 0), 'hr': (0, 0, 0)}
    return pose

def clip_sneak(t):
    g = gait(t, 0.40, 0.36, 0.08, 0.075, 0.62)
    bob = 0.012 * abs(S(t * 2)) 
    pose = {'body_t': (0, 0, -0.085 + bob), 'body': (0.10 + 0.012 * C(t * 2), 0.0, 0.06 * S(t)), 'head': (0.08 + 0.03 * C(t * 2), 0.0, -0.09 * S(t) + 0.04 * S(t * 3)),
            'shell': (0.02 * S(t * 2), 0, 0), 'shell2': (0.02 * S(t * 2 - 0.1), 0, 0), 'shell3': (0.025 * S(t * 2 - 0.2), 0, 0)}
    pose.update(antennae(t, 0.6, 0.45, 0.14, 2.0, 0.12))
    pose['feet'] = g; pose['eye'] = 0.62 + 0.0 * blink(t, (0.6,), 0.05); pose['tilt'] = {k: 3.0 for k in g}
    pose['eye'] = min(0.62, blink(t, (0.55,), 0.05))
    return pose

def clip_run(t):
    g = gait(t, 0.80, 0.78, 0.16, 0.15, 0.42, front_lead=0.08)
    pose = {'body_t': (0, 0, -0.03 + 0.055 * abs(S(t)) * 1.0 * 0 + 0.045 * C(t * 2)), 'body': (0.04 + 0.11 * S(t * 2 + 0.1), 0.0, 0.10 * S(t)), 'head': (0.0 - 0.07 * S(t * 2 + 0.1), 0.0, -0.12 * S(t)),
            'shell': (0.03 * S(t * 2 + .2), 0, 0), 'shell2': (0.05 * S(t * 2 + .1), 0, 0), 'shell3': (0.07 * S(t * 2), 0, 0)}
    pose.update(antennae(t, 1.4, -0.55, 0.16, 2.0, 0.0))
    pose['feet'] = g; pose['eye'] = 1.0; pose['eyebig'] = 1.04; pose['tilt'] = {k: 0.8 for k in g}
    return pose

def clip_carry(t):
    g = gait(t, 0.0, 0.74, 0.0, 0.14, 0.42)
    pose = {'body_t': (0, 0, -0.045 + 0.04 * C(t * 2)), 'body': (0.20 + 0.07 * S(t * 2 + 0.1), 0.0, 0.07 * S(t)), 'head': (0.05 - 0.04 * S(t * 2 + 0.1), 0.0, -0.08 * S(t)),
            'shell': (0.03 * S(t * 2 + .2), 0, 0), 'shell2': (0.05 * S(t * 2 + .1), 0, 0), 'shell3': (0.06 * S(t * 2), 0, 0)}
    pose.update(antennae(t, 1.3, -0.5, 0.16, 2.0, 0.0))
    pose['feet'] = {'hl': g['hl'], 'hr': g['hr']}
    pose['feet_body'] = {'fl': hands_hold(1, 0.165, 0.0, -0.01), 'fr': hands_hold(-1, 0.165, 0.0, -0.01)}; pose['kpref'] = {'fl': ((0.40, -0.20, 0.25), 25.0), 'fr': ((-0.40, -0.20, 0.25), 25.0)}
    pose['tilt'] = {'hl': 0.8, 'hr': 0.8, 'fl': 0.05, 'fr': 0.05}; pose['eye'] = 1.0; pose['eyebig'] = 1.03
    return pose

def clip_grab(t):
    # 0..0.22 Ducken + Greifen nach vorn/unten, 0.22..0.5 Heranziehen (Erz hebt sich), 0.5..0.8 festhalten, Rest: Carry-Haltung
    a = sm(t / 0.22); b = sm((t - 0.18) / 0.3); c = sm((t - 0.78) / 0.22)
    reach = np.array([0.0, -0.10, -0.30])      # Brocken liegt vor/unter dem Kopf auf dem Boden
    pose = {}
    pose['body_t'] = (0, 0, -0.075 * a * (1 - b) + 0.035 * b * (1 - c) - 0.05 * c)
    pose['body'] = (0.20 * a * (1 - b) - 0.06 * b * (1 - c) + 0.20 * c, 0.0, 0.0)
    pose['head'] = (0.12 * a * (1 - b) + 0.22 * b * (1 - c) + 0.05 * c, 0.0, 0.05 * S(t * 3) * b)
    pose['shell'] = (0.03 * b * (1 - c), 0, 0); pose['shell2'] = (0.05 * sin(pi * min(1, t / 0.6)), 0, 0); pose['shell3'] = (0.07 * sin(pi * min(1, t / 0.6)), 0, 0)
    pose.update(antennae(t, 1.0 - 0.5 * b, 0.2 * a, 0.12, 2.0, 0.0))
    ground = np.array([0.0, -0.58, 0.05])
    fb = {}
    for key, sg in (('fl', 1), ('fr', -1)):
        rest = np.array(RESTANK[key]); hold = np.array(hands_hold(sg, 0.17, 0.0, -0.01))
        grasp = np.array([sg * 0.12, -0.60, 0.06])            # beide Pfoten greifen von aussen
        wide = np.array([sg * 0.26, -0.60, 0.06])
        p0 = rest * (1 - a) + wide * a                        # Pfote holt aus
        p1 = wide * (1 - sm(t / 0.3 - 0.4)) + grasp * sm(t / 0.3 - 0.4)
        # Phasen: a (Aushol) -> Greifen -> Heranziehen
        tgt = rest.copy()
        if t < 0.18: tgt = rest * (1 - sm(t / 0.18)) + wide * sm(t / 0.18)
        elif t < 0.32: u = sm((t - 0.18) / 0.14); tgt = wide * (1 - u) + grasp * u
        elif t < 0.5: u = sm((t - 0.32) / 0.18); tgt = grasp * (1 - u) + hold * u
        else: tgt = hold
        fb[key] = tuple(tgt + (np.array([0, 0.012 * sin(2 * pi * t * 3 + sg), 0.01 * sin(2 * pi * t * 2.3)]) if t > 0.5 else 0))
    pose['feet_body'] = fb; pose['kpref'] = {'fl': ((0.40, -0.20, 0.27), 25.0), 'fr': ((-0.40, -0.20, 0.27), 25.0)}
    hl = np.array([0, 0, 0.0]); pose['feet'] = {'hl': (0, 0, 0), 'hr': (0, 0, 0)}
    pose['tilt'] = {'fl': 0.05, 'fr': 0.05, 'hl': 3.0, 'hr': 3.0}
    pose['hold_t'] = (0, -0.20 * (1 - sm((t - 0.2) / 0.3)) + 0.0, -0.30 * (1 - sm((t - 0.2) / 0.3)))   # Brocken wird vom Boden hochgezogen
    pose['eye'] = blink(t, (0.66,), 0.04) if t > 0.2 else 1.0; pose['eyebig'] = 1.0 + 0.04 * a * (1 - b)
    return pose

RESTANK = {}
def clip_scared(t):
    # 0..0.12 Anspannen (Ducken), 0.12..0.5 Hopser zurueck (Luft, Arme hoch), 0.5..0.62 Landung, dann Zittern
    pre = sm(t / 0.12) * (1 - sm((t - 0.12) / 0.06))
    air = sin(pi * min(1.0, max(0.0, (t - 0.12) / 0.38))) if 0.12 < t < 0.5 else 0.0
    land = sin(pi * min(1.0, max(0.0, (t - 0.5) / 0.14))) if 0.5 < t < 0.64 else 0.0
    shock = sm((t - 0.1) / 0.1)
    fear = sm((t - 0.12) / 0.2)
    trem = 0.5 * (1 + shock) * max(0.0, t - 0.5) / 0.5
    pose = {}
    pose['root_t'] = (0, 0.14 * sm((t - 0.12) / 0.38) * (1 - sm((t - 0.5) / 0.5)) * 0, 0.26 * air)
    pose['body_t'] = (0, 0.06 * fear, -0.07 * pre - 0.06 * land + 0.01 * sin(2 * pi * t * 9) * trem)
    pose['body'] = (0.1 * pre - 0.32 * fear + 0.1 * land + 0.02 * sin(2 * pi * t * 8) * trem, 0.0, 0.03 * sin(2 * pi * t * 9) * trem)
    pose['head'] = (0.06 * fear + 0.1 * land, 0.0, 0.05 * sin(2 * pi * t * 7) * trem)
    pose['shell'] = (-0.06 * air + 0.05 * land, 0, 0); pose['shell2'] = (-0.10 * air + 0.08 * land, 0, 0); pose['shell3'] = (-0.14 * air + 0.12 * land, 0, 0)
    for sfx, sg in (('.L', 1), ('.R', -1)):
        pose['ant1' + sfx] = (-0.25 * fear + 0.05 * sin(2 * pi * t * 11 + sg) * (0.5 + fear), 0, sg * 0.25 * fear)
        pose['ant2' + sfx] = (0.10 * fear + 0.16 * sin(2 * pi * t * 11 + 1.2 + sg) * (0.4 + fear), 0, sg * 0.18 * fear + 0.1 * sin(2 * pi * t * 9 + sg))
    fb = {}
    for key, sg in (('fl', 1), ('fr', -1)):
        up = np.array([sg * 0.40, -0.40, 0.66 + 0.05 * (1 - sg) * 0]); rest = np.array(RESTANK[key])
        h = 0.5 * fear + 0.5 * air; kk = np.array([sg * 0.012 * sin(2 * pi * t * 10 + sg) * trem, 0, 0.015 * sin(2 * pi * t * 12) * trem])
        fb[key] = tuple(rest * (1 - fear) + up * fear + kk)
    pose['feet_body'] = fb; pose['kpref'] = {'fl': ((0.50, -0.12, 0.62), 12.0), 'fr': ((-0.50, -0.12, 0.62), 12.0)}
    # Hinterbeine: in der Luft angezogen, bei der Landung weit auseinander
    ft = {}
    for key, sg in (('hl', 1), ('hr', -1)):
        ft[key] = (sg * 0.06 * land, 0.10 * fear, 0.17 * air)
    pose['feet'] = ft; pose['tilt'] = {'fl': 0.05, 'fr': 0.05, 'hl': 1.0 if air > 0.01 else 4.0, 'hr': 1.0 if air > 0.01 else 4.0}
    pose['mouth'] = 0.02 + 0.98 * sm((t - 0.1) / 0.06); pose['smile'] = 1.0 - 0.98 * sm((t - 0.1) / 0.06)
    pose['eye'] = 1.0; pose['eyebig'] = 1.0 + 0.2 * shock
    return pose

# name, fn, frames
CLIPS = [('Idle', clip_idle, 72), ('Sneak', clip_sneak, 30), ('Run', clip_run, 16), ('Grab', clip_grab, 36), ('Scared', clip_scared, 36), ('Carry', clip_carry, 16)]
ONESHOT = ('Grab', 'Scared')

def make_actions(arm, rig):
    ad = arm.animation_data_create(); scn = bpy.context.scene; scn.render.fps = 30
    for name, fn, n in CLIPS:
        act = bpy.data.actions.new(name); ad.action = act
        try: act.use_fake_user = True
        except Exception: pass
        rig.reset_warm()
        frames = n + 1 if name in ONESHOT else n + 1      # Loop-Clips: letzter Key == erster Key
        for f in range(frames):
            tt = (f % n) / n if name not in ONESHOT else min(f / n, 0.9999)
            rig.apply(fn(tt), frame=1 + f)
        tr = ad.nla_tracks.new(); tr.name = name
        st = tr.strips.new(name, 1, act); st.name = name
        ad.action = None

# ------------------------------------------------------------------ Render
def setup_render(res=(900, 900), samples=40, bg=(0.78, 0.72, 0.72)):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples
    try: sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = -0.2
    w = bpy.data.worlds.new('W'); w.use_nodes = True; sc.world = w
    b = w.node_tree.nodes['Background']; b.inputs[0].default_value = (*bg, 1); b.inputs[1].default_value = 1.1
    def light(name, kind, loc, energy, size, color=(1, 1, 1), target=V((0, 0, 0.4))):
        ld = bpy.data.lights.new(name, kind); ld.energy = energy; ld.color = color
        if kind == 'AREA': ld.size = size
        if kind == 'SUN': ld.angle = 0.25
        ob = bpy.data.objects.new(name, ld); bpy.context.collection.objects.link(ob); ob.location = loc
        ob.rotation_euler = (target - V(loc)).to_track_quat('-Z', 'Y').to_euler(); return ob
    light('key', 'SUN', (2.5, -3.5, 4.0), 2.0, 0, (1.0, 0.95, 0.9))
    light('fill', 'AREA', (-3, -2.5, 1.8), 60, 3.0, (0.9, 0.9, 1.0))
    light('rim', 'AREA', (-1, 3.5, 2.8), 200, 2.0, (1.0, 0.92, 0.85))
    cam = bpy.data.cameras.new('Cam'); co = bpy.data.objects.new('Cam', cam); bpy.context.collection.objects.link(co); sc.camera = co
    bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, 0)); fl = bpy.context.object; fl.name = 'Floor'
    fm = bpy.data.materials.new('Floor'); fm.use_nodes = True; fb = fm.node_tree.nodes['Principled BSDF']
    fb.inputs['Base Color'].default_value = (bg[0] * .8, bg[1] * .75, bg[2] * .75, 1); fb.inputs['Roughness'].default_value = 1.0
    fl.data.materials.append(fm)
    return co

def shoot(co, name, loc, target, lens=50, res=None):
    sc = bpy.context.scene
    co.data.lens = lens; co.location = loc; co.rotation_euler = (V(target) - V(loc)).to_track_quat('-Z', 'Y').to_euler()
    if res: sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = os.path.join(PREV, 'kruemler_' + name + '.png'); bpy.ops.render.render(write_still=True)

def label_montage(names, caps, out, size=None):
    from PIL import Image, ImageDraw, ImageFont
    ims = [Image.open(os.path.join(PREV, 'kruemler_' + n + '.png')).convert('RGB') for n in names]
    w = sum(i.width for i in ims); h = max(i.height for i in ims) + 60
    bgc = ims[0].getpixel((4, 4)); m = Image.new('RGB', (w, h), bgc); d = ImageDraw.Draw(m); x = 0
    try: fnt = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 26)
    except Exception: fnt = ImageFont.load_default()
    for im, c in zip(ims, caps):
        m.paste(im, (x, 0)); tw = d.textlength(c, font=fnt); d.text((x + (im.width - tw) / 2, im.height + 8), c, fill=(60, 40, 55), font=fnt); x += im.width
    m.save(os.path.join(PREV, 'kruemler_' + out + '.png'))

def previews(rig):
    os.makedirs(PREV, exist_ok=True)
    quick = '--quick' in sys.argv
    co = setup_render(samples=16 if quick else 36)
    def pose(fn, t, peb=False):
        bpy.data.objects['Pebble'].hide_render = not peb; bpy.data.objects['Pebble'].hide_viewport = not peb
        rig.reset_warm(); rig.apply(fn(t)); bpy.context.view_layer.update()
    T = (0, -0.05, 0.50)
    pose(clip_idle, 0.0)
    shoot(co, 'front', (0, -4.0, 0.62), T, 50, (640, 640)); shoot(co, 'side', (4.0, 0, 0.62), T, 50, (700, 640)); shoot(co, 'back', (0, 4.0, 0.62), T, 50, (640, 640))
    label_montage(['front', 'side', 'back'], ['FRONT', 'SEITE', 'RÜCKEN'], 'turnaround')
    shoot(co, 'three_quarter', (2.3, -2.8, 1.1), (0, -0.1, 0.45), 50, (900, 800))
    pose(clip_sneak, 0.1); shoot(co, 'pose_sneak', (2.6, -2.7, 1.0), (0, -0.05, 0.38), 50, (800, 640))
    # Grab: Haltepose
    pose(clip_grab, 0.62, True); shoot(co, 'pose_grab', (2.0, -2.5, 1.0), (0, -0.2, 0.45), 50, (800, 700))
    pose(clip_scared, 0.42); shoot(co, 'pose_scared', (2.3, -2.7, 1.0), (0, -0.05, 0.55), 50, (800, 700))
    if quick: return
    pose(clip_run, 0.15); shoot(co, 'pose_run', (3.0, -2.4, 0.9), (0, 0, 0.4), 50, (800, 640))
    pose(clip_carry, 0.15, True); shoot(co, 'pose_carry', (3.0, -2.4, 0.9), (0, 0, 0.4), 50, (800, 640))
    pose(clip_idle, 0.25); shoot(co, 'closeup', (0.9, -1.35, 0.9), (0, -0.4, 0.62), 60, (800, 800))
    pose(clip_scared, 0.42); shoot(co, 'closeup_scared', (0.9, -1.55, 0.95), (0, -0.4, 0.66), 60, (800, 800))
    # Blaetterbare Posen-Leiste
    label_montage(['pose_sneak', 'pose_grab', 'pose_scared'], ['VORSICHTIGES SCHLEICHEN', 'ERZPEBBLE ERGREIFEN', 'ERSCHROCKENES ZURÜCKWEICHEN'], 'poses')

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make_mats()
    arm = make_armature()
    build_model(arm)
    body = finish_master(arm)
    peb = make_pebble(arm)
    rig = Rig(arm)
    for key in rig.rest_ank: RESTANK[key] = rig.rest_ank[key].tolist()
    bpy.context.view_layer.objects.active = arm
    tri = sum(len(p.vertices) - 2 for p in body.data.polygons) + sum(len(p.vertices) - 2 for p in peb.data.polygons)
    print('TRIANGLES', tri, sorted(STAT.items(), key=lambda kv: -kv[1])[:16])
    if '--model' in sys.argv:
        os.makedirs(PREV, exist_ok=True)
        rig.apply(clip_idle(0.0)); bpy.context.view_layer.update()
        co = setup_render((640, 640), 16)
        T = (0, -0.05, 0.50)
        shoot(co, 'm_front', (0, -4.0, 0.62), T, 50); shoot(co, 'm_side', (4.0, 0, 0.62), T, 50); shoot(co, 'm_back', (0, 4.0, 0.62), T, 50)
        shoot(co, 'm_34', (2.3, -2.8, 1.1), (0, -0.1, 0.45), 50)
        return
    if '--face' in sys.argv:
        os.makedirs(PREV, exist_ok=True); co = setup_render((560, 560), 12)
        def fp(fn, t, nm, loc, tgt, lens=70):
            bpy.data.objects['Pebble'].hide_render = True; rig.reset_warm(); rig.apply(fn(t)); bpy.context.view_layer.update(); shoot(co, nm, loc, tgt, lens)
        fp(clip_scared, 0.42, 'f_scared', (0.6, -2.4, 1.5), (0, -0.5, 0.6)); fp(clip_scared, 0.42, 'f_scared_s', (2.4, -0.9, 0.95), (0, -0.5, 0.62), 60)
        fp(clip_idle, 0.25, 'f_idle', (0.5, -2.2, 0.8), (0, -0.4, 0.5)); fp(clip_idle, 0.35, 'f_blink', (0.3, -1.5, 0.8), (0, -0.5, 0.62))
        return
    if '--previews' in sys.argv and '--no-export' in sys.argv:
        previews(rig); return
    make_actions(arm, rig)
    rig.apply({})
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'kruemler.blend'))
    for o in bpy.data.objects: o.select_set(False)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_animations=True, export_animation_mode='NLA_TRACKS',
                              export_apply=False, export_yup=True, export_normals=True, export_vertex_color='ACTIVE',
                              export_skins=True, export_def_bones=False, export_optimize_animation_size=False, export_force_sampling=True,
                              export_image_format='NONE', export_cameras=False, export_lights=False, export_extras=False)
    print('EXPORTED', OUT, os.path.getsize(OUT))
    if '--previews' in sys.argv: previews(rig)

main()
