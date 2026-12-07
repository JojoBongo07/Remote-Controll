"""
Gestrandet - Astronaut (Blender, headless).  Reproduzierbar:
    tools/.venv/bin/python tools/blender/astronaut.py            # Modell + Rig + Clips -> astronaut.glb
    tools/.venv/bin/python tools/blender/astronaut.py --previews # zusaetzlich Vorschau-PNGs (tools/blender/previews)

Aufbau: alle Teile werden als starre Einzelteile modelliert (Loft/Soft-Box/Bevel/Subsurf per bmesh), zu EINEM Mesh
verschmolzen (je Teil 100% auf einen Knochen gewichtet), Weighted-Normals, Vertexfarben (Schmutz/AO).
Blickrichtung: -Y (Blender) = +Z (glTF).  Anatomisch rechts = -X.
"""
import bpy, bmesh, math, os, sys, random
from math import pi, sin, cos, sqrt
from mathutils import Vector, Matrix, Euler, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'astronaut.glb')
PREV = os.path.join(HERE, 'previews')
V = Vector
random.seed(7)

# ------------------------------------------------------------------ Materialien
def lin(h):
    h = h.lstrip('#'); r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (f(r), f(g), f(b), 1)

SUIT_C = '#d8cfc3'
MAT_DEF = [  # name, color, rough, metal, emissive(color or None), alpha
    ('Suit',    SUIT_C, 0.62, 0.00, None, 1),
    ('Accent',  '#ee7f22', 0.42, 0.25, None, 1),
    ('Joint',   '#3c3d42', 0.70, 0.10, None, 1),
    ('Gear',    '#8b8782', 0.38, 0.70, None, 1),
    ('Glow',    '#5fe6ee', 0.30, 0.00, '#5fe6ee', 1),
    ('PackGlow', '#6ff0f4', 0.30, 0.00, '#6ff0f4', 1),
    ('Brown',   '#6b4a33', 0.80, 0.00, None, 1),
    ('Patch',   '#bf9d74', 0.90, 0.00, None, 1),
    ('Tape',    '#f0b927', 0.55, 0.00, None, 1),
    ('Skin',    '#cf9468', 0.65, 0.00, None, 1),
    ('Hair',    '#35241a', 0.75, 0.00, None, 1),
    ('Stubble', '#6a4d3d', 0.80, 0.00, None, 1),
    ('Glass',   '#cfeef4', 0.04, 0.00, None, 0.16),
]
MATS = {}
def make_mats():
    for i, (n, c, r, m, em, al) in enumerate(MAT_DEF):
        mat = bpy.data.materials.new(n); mat.use_nodes = True
        b = mat.node_tree.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = lin(c); b.inputs['Roughness'].default_value = r; b.inputs['Metallic'].default_value = m
        if em:
            b.inputs['Emission Color'].default_value = lin(em); b.inputs['Emission Strength'].default_value = 1.0
        if al < 1:
            b.inputs['Alpha'].default_value = al
            try: mat.surface_render_method = 'BLENDED'
            except Exception: pass
        MATS[n] = (i, mat)
MAT_ORDER = [m[0] for m in MAT_DEF]
WEAR = {'Suit': 1.0, 'Accent': 0.8, 'Joint': 0.55, 'Gear': 0.5, 'Brown': 0.7, 'Patch': 0.8}

# ------------------------------------------------------------------ Master-Mesh
MASTER = None; DEF = None; GROUPS = {}; STAT = {}
def master_init(bones):
    global MASTER, DEF
    MASTER = bmesh.new(); DEF = MASTER.verts.layers.deform.verify()
    for i, b in enumerate(bones): GROUPS[b] = i
    MASTER.verts.layers.float_color.new('Col') if False else None

def commit(bm, bone, mat, hard=0.8, orient=None):
    """bmesh-Teil in den Master kopieren, 100% auf Knochen `bone`, Material `mat`."""
    bm.normal_update()
    if orient is None: bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    else:   # offene Huellen: Normalen explizit nach aussen (+1) bzw. innen (-1) bezueglich Zentrum
        c, sg = orient; bad = [f for f in bm.faces if f.normal.dot(f.calc_center_median() - c) * sg < 0]
        bmesh.ops.reverse_faces(bm, faces=bad); bm.normal_update()
    STAT[bone] = STAT.get(bone, 0) + sum(len(f.verts) - 2 for f in bm.faces)
    vm = {}
    for v in bm.verts:
        nv = MASTER.verts.new(v.co); nv[DEF][GROUPS[bone]] = 1.0; vm[v] = nv
    em = {}
    for f in bm.faces:
        try: nf = MASTER.faces.new([vm[v] for v in f.verts])
        except ValueError: continue
        nf.material_index = MATS[mat][0]; nf.smooth = True
    MASTER.verts.ensure_lookup_table()
    for e in bm.edges:
        if len(e.link_faces) == 2:
            ang = e.calc_face_angle(0)
            if ang > hard:
                a, b = vm[e.verts[0]], vm[e.verts[1]]
                ne = MASTER.edges.get((a, b))
                if ne: ne.smooth = False
    bm.free()

# ------------------------------------------------------------------ Geometrie-Helfer (liefern bmesh)
def xf(bm, loc=(0, 0, 0), rot=(0, 0, 0), sc=(1, 1, 1)):
    m = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1))
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts[:]); return bm

def subsurf(bm, lv=1):
    me = bpy.data.meshes.new('t'); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new('t', me); bpy.context.collection.objects.link(ob)
    md = ob.modifiers.new('s', 'SUBSURF'); md.levels = lv; md.render_levels = lv; md.subdivision_type = 'CATMULL_CLARK'
    dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg); me2 = bpy.data.meshes.new_from_object(ev)
    nb = bmesh.new(); nb.from_mesh(me2)
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me); bpy.data.meshes.remove(me2); return nb

def sbox(size, loc=(0, 0, 0), rot=(0, 0, 0), bev=0.01, seg=2, taper=None, sub=0):
    """abgerundete Box (Bevel). taper=(sx,sy) skaliert Oberseite (z+) relativ zur Unterseite."""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        s = [size[0], size[1], size[2]]
        x, y, z = v.co.x * s[0], v.co.y * s[1], v.co.z * s[2]
        if taper:
            k = (v.co.z + 0.5); x *= 1 + (taper[0] - 1) * k; y *= 1 + (taper[1] - 1) * k
        v.co = (x, y, z)
    if min(size) < 0.045: seg = 1
    if bev > 0: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev, segments=seg, profile=0.55, affect='EDGES')
    if sub: bm = subsurf(bm, sub)
    return xf(bm, loc, rot)

def ell(r, loc=(0, 0, 0), rot=(0, 0, 0), seg=14, rings=9):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0)
    return xf(bm, loc, rot, r if hasattr(r, '__len__') else (r, r, r))

def loft(secs, seg=14, sq=2.0, r0=0.0, r1=0.0, sub=0):
    """Loft entlang z. secs: (z, rx, ry[, cx, cy]).  r0/r1: Abrundung der Enden (Hoehe). sq: Superellipse-Exponent."""
    secs = [tuple(s) + (0, 0) if len(s) == 3 else tuple(s) for s in secs]
    def endcap(s0, s1, rr):
        d = 1 if s0[0] > s1[0] else -1
        out = []
        for f, h in ((0.55, 0.38), (0.9, 0.82)):
            k = (1 - h) ** 0.5 if h < 1 else 0
            out.append((s0[0] + d * rr * f, s0[1] * (0.86 - 0.5 * (f - 0.55) * 1.0), s0[2] * (0.86 - 0.5 * (f - 0.55) * 1.0), s0[3], s0[4]))
        return out
    S = list(secs)
    if r0 > 0: S = endcap(S[0], S[1], r0)[::-1] + S
    if r1 > 0: S = S + endcap(S[-1], S[-2], r1)
    bm = bmesh.new(); rings = []
    for (z, rx, ry, cx, cy) in S:
        ring = []
        for i in range(seg):
            a = 2 * pi * i / seg; c, s = cos(a), sin(a); k = (abs(c) ** sq + abs(s) ** sq) ** (1 / sq)
            ring.append(bm.verts.new((cx + rx * c / k, cy + ry * s / k, z)))
        rings.append(ring)
    for r in range(len(rings) - 1):
        for i in range(seg):
            bm.faces.new((rings[r][i], rings[r][(i + 1) % seg], rings[r + 1][(i + 1) % seg], rings[r + 1][i]))
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    if sub: bm = subsurf(bm, sub)
    return bm

def tube(pts, r0, r1=None, seg=8, caps=True, n=5):
    """Roehre entlang Punkten (Catmull-Rom), Radius r0->r1."""
    r1 = r0 if r1 is None else r1
    P = [V(p) for p in pts]
    path = []
    for i in range(len(P) - 1):
        p0 = P[max(0, i - 1)]; p1 = P[i]; p2 = P[i + 1]; p3 = P[min(len(P) - 1, i + 2)]
        for j in range(n):
            t = j / n; t2, t3 = t * t, t * t * t
            path.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    path.append(P[-1])
    bm = bmesh.new(); rings = []; prev = None
    for i, p in enumerate(path):
        T = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        if prev is None:
            ref = V((0, 0, 1)) if abs(T.z) < 0.9 else V((1, 0, 0)); N = T.cross(ref).normalized()
        else:
            N = (prev - T * prev.dot(T)).normalized()
        prev = N; B = T.cross(N); r = r0 + (r1 - r0) * i / (len(path) - 1)
        rings.append([bm.verts.new(p + (N * cos(2 * pi * k / seg) + B * sin(2 * pi * k / seg)) * r) for k in range(seg)])
    for a in range(len(rings) - 1):
        for k in range(seg):
            bm.faces.new((rings[a][k], rings[a][(k + 1) % seg], rings[a + 1][(k + 1) % seg], rings[a + 1][k]))
    if caps: bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    return bm

def ribbon(pts, nrm, w, t, inset=0.004):
    """Band entlang einer Oberflaeche (Punkte + Normalen)"""
    bm = bmesh.new(); secs = []
    for i, (p, n) in enumerate(zip(pts, nrm)):
        T = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized(); S = T.cross(n).normalized()
        a = p - S * w / 2 - n * inset; b = p + S * w / 2 - n * inset; c = b + n * (t + inset); d = a + n * (t + inset)
        secs.append([bm.verts.new(q) for q in (a, b, c, d)])
    for s in range(len(secs) - 1):
        for k in range(4): bm.faces.new((secs[s][k], secs[s][(k + 1) % 4], secs[s + 1][(k + 1) % 4], secs[s + 1][k]))
    bm.faces.new(secs[0][::-1]); bm.faces.new(secs[-1])
    return bm

def prism(poly, th, loc=(0, 0, 0), rot=(0, 0, 0), sc=1.0):
    bm = bmesh.new(); a = [bm.verts.new((x * sc, 0, y * sc)) for x, y in poly]
    f = bm.faces.new(a); r = bmesh.ops.extrude_face_region(bm, geom=[f]);
    vs = [e for e in r['geom'] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=(0, th, 0), verts=vs)
    return xf(bm, loc, rot)

def cyl_x(r, length, loc, rot=(0, 0, 0), seg=14, r1=None):
    """Zylinder entlang lokaler X-Achse (bevor rot)."""
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r1 is None else r1, depth=length)
    xf(bm, (0, 0, 0), (0, pi / 2, 0)); return xf(bm, loc, rot)

# ------------------------------------------------------------------ Skelett
BONES = [  # name, parent, head, tail
    ('root', None, (0, 0, 0), (0, 0, 0.12)),
    ('hips', 'root', (0, 0, 0.90), (0, 0, 1.0)),
    ('spine', 'hips', (0, 0, 1.0), (0, 0, 1.12)),
    ('chest', 'spine', (0, 0, 1.12), (0, 0, 1.45)),
    ('neck', 'chest', (0, 0, 1.46), (0, 0, 1.54)),
    ('head', 'neck', (0, 0, 1.54), (0, 0, 1.86)),
    ('pack', 'chest', (0, 0.13, 1.20), (0, 0.13, 1.42)),
]
for sfx, s in ((".L", 1), (".R", -1)):
    BONES += [
        ('shoulder' + sfx, 'chest', (s * 0.09, 0, 1.42), (s * 0.28, 0, 1.40)),
        ('upper_arm' + sfx, 'shoulder' + sfx, (s * 0.31, 0, 1.40), (s * 0.31, 0, 1.13)),
        ('forearm' + sfx, 'upper_arm' + sfx, (s * 0.31, 0, 1.13), (s * 0.31, 0, 0.88)),
        ('hand' + sfx, 'forearm' + sfx, (s * 0.31, 0, 0.88), (s * 0.31, 0, 0.72)),
        ('thigh' + sfx, 'hips', (s * 0.115, 0, 0.90), (s * 0.115, 0, 0.50)),
        ('shin' + sfx, 'thigh' + sfx, (s * 0.115, 0, 0.50), (s * 0.115, 0, 0.14)),
        ('foot' + sfx, 'shin' + sfx, (s * 0.115, 0, 0.14), (s * 0.115, -0.15, 0.06)),
    ]
BNAMES = [b[0] for b in BONES]

def make_armature():
    bpy.ops.object.armature_add(location=(0, 0, 0)); arm = bpy.context.object; arm.name = 'Armature'; arm.data.name = 'Armature'
    bpy.ops.object.mode_set(mode='EDIT'); eb = arm.data.edit_bones
    for b in list(eb): eb.remove(b)
    for n, par, h, t in BONES:
        e = eb.new(n); e.head = h; e.tail = t
        if par: e.parent = eb[par]
    bpy.ops.object.mode_set(mode='OBJECT'); return arm

def attach_bone(obj, arm, bone):
    mw = obj.matrix_world.copy(); obj.parent = arm; obj.parent_type = 'BONE'; obj.parent_bone = bone
    bpy.context.view_layer.update()
    pm = obj.matrix_world @ obj.matrix_basis.inverted()
    obj.matrix_parent_inverse = pm.inverted(); bpy.context.view_layer.update()

# ------------------------------------------------------------------ Torso-Oberflaeche (fuer Gurte)
TS = 1.07
T_SECS = [(z, rx * TS, ry * TS) for z, rx, ry in [(1.04, 0.185, 0.125), (1.10, 0.195, 0.132), (1.20, 0.215, 0.142), (1.33, 0.232, 0.152), (1.42, 0.225, 0.148), (1.48, 0.17, 0.115)]]
T_N = 3.0
def _tr(z):
    for a, b in zip(T_SECS, T_SECS[1:]):
        if a[0] <= z <= b[0]:
            t = (z - a[0]) / (b[0] - a[0]); return a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t
    s = T_SECS[0] if z < T_SECS[0][0] else T_SECS[-1]; return s[1], s[2]
def torso_pt(x, z, off=0.0):
    rx, ry = _tr(z); u = min(abs(x) / rx, 0.999); y = -ry * (1 - u ** T_N) ** (1 / T_N)
    e = 0.004
    def F(x_, y_, z_): a, b = _tr(z_); return (abs(x_) / a) ** T_N + (abs(y_) / b) ** T_N
    g = V(((F(x + e, y, z) - F(x - e, y, z)), (F(x, y + e, z) - F(x, y - e, z)), (F(x, y, z + e) - F(x, y, z - e))))
    if g.length < 1e-6: g = V((0, -1, 0))
    n = g.normalized();
    if n.y > 0: n = -n
    return V((x, y, z)) + n * off, n

def strap_on_torso(xs, zs, w, t, back=False):
    pts, nr = [], []
    for x, z in zip(xs, zs):
        p, n = torso_pt(x, z, 0.0)
        if back: p = V((p.x, -p.y, p.z)); n = V((n.x, -n.y, n.z))
        pts.append(p); nr.append(n)
    return ribbon(pts, nr, w, t)

# ------------------------------------------------------------------ Modell
def build_model(arm):
    master_init(BNAMES)
    C = commit
    # ===== Becken / Huefte =====
    C(loft([(0.74, 0.10, 0.09), (0.80, 0.175, 0.125), (0.92, 0.195, 0.14), (1.00, 0.185, 0.13), (1.03, 0.15, 0.11)], seg=20, sq=2.6, r0=0.03), 'hips', 'Suit')
    C(loft([(0.930, 0.202, 0.148), (0.936, 0.208, 0.153), (1.0, 0.208, 0.153), (1.006, 0.202, 0.148)], seg=24, sq=2.6), 'hips', 'Joint')  # Guertel
    C(sbox((0.075, 0.025, 0.055), (0, -0.162, 0.968), bev=0.008), 'hips', 'Gear')                                                         # Schnalle
    C(sbox((0.04, 0.012, 0.03), (0, -0.176, 0.968), bev=0.005), 'hips', 'Joint')
    for s in (1, -1):
        C(sbox((0.075, 0.095, 0.11), (s * 0.205, -0.045, 0.88), (0, 0, s * 0.12), bev=0.014), 'hips', 'Brown')                              # Guertelasche
        C(sbox((0.07, 0.09, 0.025), (s * 0.205, -0.045, 0.94), (0, 0, s * 0.12), bev=0.01), 'hips', 'Brown')
        C(sbox((0.012, 0.03, 0.04), (s * 0.205, -0.098, 0.915), bev=0.004), 'hips', 'Gear')
    C(sbox((0.10, 0.06, 0.09), (0.0, 0.158, 0.925), bev=0.014), 'hips', 'Brown')                                                          # Ruecken-Tasche
    # Holster + Schraubenschluessel (rechte Huefte, -X)
    C(sbox((0.045, 0.075, 0.15), (-0.215, 0.035, 0.84), (0.0, 0, 0.1), bev=0.012, taper=(0.9, 0.9)), 'hips', 'Accent')
    C(tube([(-0.215, 0.035, 0.90), (-0.215, 0.03, 1.02), (-0.218, 0.03, 1.06)], 0.012, 0.011, seg=8), 'hips', 'Gear')
    C(tube([(-0.215, 0.035, 0.915), (-0.215, 0.032, 0.97)], 0.018, 0.018, seg=8), 'hips', 'Tape')
    C(ell((0.026, 0.01, 0.026), (-0.218, 0.03, 1.075), seg=10, rings=6), 'hips', 'Gear')
    # Schlaufen/Karabiner links
    C(tube([(0.19, -0.095, 0.99), (0.215, -0.11, 0.95), (0.205, -0.115, 0.90), (0.18, -0.108, 0.94), (0.19, -0.095, 0.99)], 0.007, seg=6), 'hips', 'Tape')
    # Oberschenkelansatz-Gurte am Becken
    # ===== Bauch =====
    C(loft([(0.98, 0.185, 0.125), (1.04, 0.188, 0.128), (1.10, 0.19, 0.13), (1.14, 0.195, 0.132)], seg=20, sq=2.6), 'spine', 'Suit')
    C(loft([(1.045, 0.178, 0.12), (1.06, 0.18, 0.123), (1.075, 0.178, 0.12)], seg=20, sq=2.6), 'spine', 'Joint')
    for zz in (1.0, 1.1):
        C(loft([(zz - 0.012, 0.19, 0.133), (zz, 0.201, 0.141), (zz + 0.012, 0.19, 0.133)], seg=20, sq=2.6), 'spine', 'Suit')
    # ===== Brust =====
    C(loft([(1.09, 0.19 * TS, 0.128 * TS)] + T_SECS[1:], seg=22, sq=T_N, r1=0.025), 'chest', 'Suit')
    # Gurtzeug (Schulter -> Guertel), V-foermig
    for s in (1, -1):
        zs = [1.455, 1.40, 1.33, 1.25, 1.17, 1.10, 1.03]
        xs = [s * 0.115, s * 0.125, s * 0.135, s * 0.14, s * 0.14, s * 0.135, s * 0.125]
        C(strap_on_torso(xs, zs, 0.045, 0.014), 'chest', 'Joint')
        # Querriemen / D-Ring
        C(strap_on_torso([s * 0.045, s * 0.09, s * 0.14], [1.19, 1.19, 1.19], 0.022, 0.011), 'chest', 'Joint')
        p, n = torso_pt(s * 0.14, 1.19, 0.014)
        C(sbox((0.03, 0.012, 0.03), p, bev=0.004), 'chest', 'Gear')
        # orange Schulter-/Brustplatten
        p, n = torso_pt(s * 0.185, 1.37, 0.0)
        C(sbox((0.08, 0.02, 0.09), p + n * 0.006, (0.12, 0, s * 0.55), bev=0.01, taper=(0.8, 1)), 'chest', 'Accent')
        # Schulterpolster-Gurt (Oberseite)
        C(sbox((0.075, 0.07, 0.016), (s * 0.115, -0.01, 1.485), (0.0, s * 0.35, 0), bev=0.006), 'chest', 'Joint')
    # Kontrollbox
    C(sbox((0.19, 0.06, 0.125), (0, -0.19, 1.27), bev=0.014), 'chest', 'Suit')
    C(sbox((0.19, 0.062, 0.022), (0, -0.19, 1.322), bev=0.008), 'chest', 'Joint')
    C(sbox((0.19, 0.062, 0.022), (0, -0.19, 1.218), bev=0.008), 'chest', 'Joint')
    C(sbox((0.07, 0.012, 0.045), (-0.04, -0.222, 1.27), bev=0.006), 'chest', 'Joint')        # Rahmen
    C(sbox((0.058, 0.01, 0.034), (-0.04, -0.2265, 1.27), bev=0.005), 'chest', 'Glow')         # Screen
    C(prism([(-0.5, 0), (-0.12, 0.62), (0.05, 0.3), (0.2, 0.62), (0.5, 0)], 0.008, (0.062, -0.2255, 1.245), (0, 0, 0), 0.075), 'chest', 'Joint')   # Berg-Emblem
    C(sbox((0.016, 0.01, 0.016), (0.065, -0.222, 1.30), bev=0.003), 'chest', 'Accent')
    C(sbox((0.016, 0.01, 0.016), (0.04, -0.222, 1.30), bev=0.003), 'chest', 'Glow')
    # Schlauch Kontrollbox -> Rucksack (um linke Flanke)
    C(tube([(0.05, -0.2, 1.215), (0.08, -0.205, 1.12), (0.16, -0.17, 1.055), (0.235, -0.08, 1.06), (0.235, 0.05, 1.10), (0.20, 0.15, 1.15)], 0.016, seg=8), 'chest', 'Joint')
    C(sbox((0.035, 0.03, 0.03), (0.05, -0.2, 1.205), bev=0.006), 'chest', 'Gear')
    # Reparatur-Fleck an der Brust links unten + Flicken
    p, n = torso_pt(-0.12, 1.12, 0.0)
    C(sbox((0.05, 0.01, 0.045), p + n * 0.004, (0, 0, 0.12), bev=0.004), 'chest', 'Patch')
    # Ruecken: Rahmen-/Gurt-Ansaetze
    for s in (1, -1):
        C(strap_on_torso([s * 0.10, s * 0.11, s * 0.12, s * 0.12], [1.46, 1.38, 1.26, 1.12], 0.045, 0.012, back=True), 'chest', 'Joint')
    # ===== Hals / Kragen =====
    C(loft([(1.43, 0.115, 0.115), (1.47, 0.112, 0.112), (1.52, 0.108, 0.108)], seg=20), 'neck', 'Joint')
    C(loft([(1.485, 0.150, 0.150), (1.50, 0.155, 0.155), (1.535, 0.152, 0.152), (1.55, 0.14, 0.14)], seg=24, r0=0.0), 'neck', 'Suit')
    for s in (1, -1): C(sbox((0.04, 0.05, 0.026), (s * 0.150, -0.02, 1.52), (0, 0, s * 0.3), bev=0.006), 'neck', 'Accent')
    C(sbox((0.07, 0.02, 0.025), (0, -0.155, 1.52), bev=0.006), 'neck', 'Gear')
    C(loft([(1.54, 0.095, 0.095), (1.58, 0.075, 0.075), (1.62, 0.07, 0.07)], seg=14), 'neck', 'Skin')   # Hals
    # ===== Kopf (im Helm) =====
    HC = V((0, -0.005, 1.675)); HR = V((0.200, 0.215, 0.215))
    # Innenschale (dunkel, flipped)
    inner = ell((HR.x * 0.95, HR.y * 0.95, HR.z * 0.95), HC, seg=20, rings=12)
    bmesh.ops.delete(inner, geom=[f for f in inner.faces if (f.calc_center_median() - HC).y < 0.02], context='FACES')
    bmesh.ops.reverse_faces(inner, faces=inner.faces[:])
    for f in inner.faces[:]:
        pass
    C(inner, 'head', 'Joint', orient=(HC, -1))
    # Helmschale mit Visieroeffnung
    sh = ell(HR, HC, seg=32, rings=18)
    sh.faces.ensure_lookup_table()
    vis_faces = []
    for f in sh.faces:
        c = (f.calc_center_median() - HC); u = V((c.x / HR.x, c.y / HR.y, c.z / HR.z)).normalized()
        if u.y < -0.22 and (abs(u.x) / 0.66) ** 4 + (abs(u.z - 0.02) / 0.74) ** 4 < 1.0: vis_faces.append(f)
    # Glasflaeche = Kopien der Visierflaechen
    gl = bmesh.new(); gmap = {}
    for f in vis_faces:
        vs = []
        for v in f.verts:
            if v not in gmap: gmap[v] = gl.verts.new(HC + (v.co - HC) * 1.012)
            vs.append(gmap[v])
        gl.faces.new(vs)
    bmesh.ops.delete(sh, geom=vis_faces, context='FACES')
    # Randleiste: Bohrung nach innen ziehen
    sh.edges.ensure_lookup_table()
    bedges = [e for e in sh.edges if e.is_boundary]
    ext = bmesh.ops.extrude_edge_only(sh, edges=bedges)
    nv = [g for g in ext['geom'] if isinstance(g, bmesh.types.BMVert)]
    for v in nv: v.co = HC + (v.co - HC) * 0.955
    # Wandfaeche (neu) = Dichtung dunkel: eigenes bmesh
    wall = [g for g in ext['geom'] if isinstance(g, bmesh.types.BMFace)]
    wb = bmesh.new(); wm = {}
    for f in wall:
        vs = []
        for v in f.verts:
            if v not in wm: wm[v] = wb.verts.new(v.co)
            vs.append(wm[v])
        wb.faces.new(vs)
    bmesh.ops.delete(sh, geom=wall, context='FACES')
    # duenne Dichtung nach aussen verdickt
    for v in wb.verts: pass
    # Helm-Schale bevel am Visierrand
    sh.edges.ensure_lookup_table()
    be = [e for e in sh.edges if e.is_boundary]
    C(sh, 'head', 'Suit', hard=1.2, orient=(HC, 1))
    # Gummi-Dichtung als Ring um die Oeffnung
    C(wb, 'head', 'Joint', hard=1.2)
    C(gl, 'head', 'Glass', hard=1.2, orient=(HC, 1))
    # orange Streifen/Panels
    def on_ell(u, off=0.0):
        u = V(u).normalized(); p = HC + V((u.x * HR.x, u.y * HR.y, u.z * HR.z)); n = V((u.x / HR.x, u.y / HR.y, u.z / HR.z)).normalized(); return p + n * off, n
    for (w, uh) in ((0.052, 0.0), ):
        pts, nr = [], []
        for k in range(22):
            ph = math.radians(58 + k * 150 / 21)       # Stirn -> Hinterkopf ueber die Mitte
            u = (0.0, -cos(ph) * 1.0, sin(ph))
            u = (0.0, -cos(ph), sin(ph)); p, n = on_ell(u); pts.append(p); nr.append(n)
        # (kein Streifen ueber dem Visier: Visier bleibt klar)
    for s in (1, -1):
        pts, nr = [], []
        for k in range(10):          # Seitenstreifen hinten oben
            ph = math.radians(55 + k * 4); u = (s * 0.55 * 0 + s * sin(math.radians(40)), cos(ph) * 0.5, sin(ph)); p, n = on_ell(u); pts.append(p); nr.append(n)
        # Rueckenpanels (Quadrate seitlich hinten)
        for uu, sz in (((s * 0.62, 0.55, 0.18), (0.075, 0.075)), ((s * 0.45, 0.2, 0.78), (0.06, 0.05))):
            p, n = on_ell(uu); q = n.to_track_quat('Z', 'Y'); C(sbox((sz[0], sz[1], 0.012), p, q.to_euler(), bev=0.006), 'head', 'Accent')
    # Ohr-Pods (Headset)
    for s in (1, -1):
        C(cyl_x(0.068, 0.05, (s * 0.205, 0.0, 1.66), (0, 0, 0), seg=20), 'head', 'Joint')
        C(cyl_x(0.058, 0.03, (s * 0.232, 0.0, 1.66), (0, 0, 0), seg=20, r1=0.050), 'head', 'Accent')
        C(cyl_x(0.03, 0.012, (s * 0.249, 0.0, 1.66), (0, 0, 0), seg=14), 'head', 'Gear')
        C(tube([(s * 0.205, -0.045, 1.70), (s * 0.20, -0.11, 1.66), (s * 0.16, -0.17, 1.60)], 0.0045, seg=6), 'head', 'Joint')   # Mikro-Arm
    C(ell((0.014, 0.014, 0.014), (-0.158, -0.176, 1.595), seg=8, rings=6), 'head', 'Glow')
    # Antennenstummel am Helm
    C(sbox((0.03, 0.03, 0.02), (0.0, 0.0, 1.885), bev=0.006), 'head', 'Gear')
    # Kopf
    CH = V((0, -0.015, 1.665))
    C(ell((0.098, 0.112, 0.126), CH, seg=24, rings=16), 'head', 'Skin')
    C(ell((0.021, 0.026, 0.021), (0, -0.122, 1.652), seg=10, rings=7), 'head', 'Skin')                        # Nase
    for s in (1, -1):
        C(ell((0.019, 0.012, 0.026), (s * 0.042, -0.1015, 1.672), seg=10, rings=7), 'head', 'Hair')              # Augen
        C(sbox((0.05, 0.012, 0.014), (s * 0.044, -0.099, 1.71), (0.0, s * 0.15, s * 0.12), bev=0.004), 'head', 'Hair')   # Brauen
        C(ell((0.013, 0.02, 0.025), (s * 0.097, 0.0, 1.655), seg=8, rings=6), 'head', 'Skin')                 # Ohren
    mouth = [(x * 0.04, -0.1115 + 0.02 * (x ** 2) * 0 , 1.623 - 0.006 * (1 - x * x) + 0.008 * x * x) for x in (-1, -0.66, -0.33, 0, 0.33, 0.66, 1)]
    # Mund: Lächeln – Punkte auf Kopfoberflaeche
    mp, mn = [], []
    for x in (-1, -0.66, -0.33, 0, 0.33, 0.66, 1):
        px = x * 0.036; pz = 1.622 - 0.008 * (1 - x * x) * 1.0 + 0.0
        # y auf Kopf-Ellipsoid
        yy = CH.y - 0.112 * sqrt(max(0.0, 1 - (px / 0.098) ** 2 - ((pz - CH.z) / 0.126) ** 2))
        mp.append(V((px, yy, pz))); mn.append(V((0, -1, 0)))
    C(ribbon(mp, mn, 0.006, 0.003, inset=0.0015), 'head', 'Hair')
    # Dreitagebart
    sb = ell((0.1, 0.114, 0.128), CH, seg=26, rings=18); dl = []
    for f in sb.faces:
        c = f.calc_center_median() - CH
        keep = c.z < -0.05 and c.y < 0.0 and not (abs(c.x) < 0.04 and -0.078 < c.z < -0.046 and c.y < -0.05) and not (c.z > -0.058 and abs(c.x) < 0.05)
        if not keep: dl.append(f)
    bmesh.ops.delete(sb, geom=dl, context='FACES'); sb.verts.ensure_lookup_table()
    C(sb, 'head', 'Stubble', orient=(CH, 1))
    # Haar: Kappe + Strubbel
    hc = ell((0.106, 0.118, 0.13), CH + V((0, 0.012, 0.012)), seg=24, rings=16); dl = []
    for f in hc.faces:
        c = f.calc_center_median() - CH
        if c.z < 0.04 or (c.y < -0.02 and c.z < 0.075 + 0.03 * (abs(c.x) / 0.1)): dl.append(f)
    bmesh.ops.delete(hc, geom=dl, context='FACES'); C(hc, 'head', 'Hair', orient=(CH, 1))
    rnd = random.Random(3)
    for i in range(11):
        a = rnd.uniform(0, 2 * pi); el = rnd.uniform(0.15, 1.2)
        d = V((cos(a) * cos(el), sin(a) * cos(el) * 1.0, sin(el)))
        if d.y < -0.4 and d.z < 0.5: continue
        base = CH + V((d.x * 0.105, d.y * 0.115, d.z * 0.128 + 0.01))
        tip = base + d * rnd.uniform(0.018, 0.034) + V((rnd.uniform(-0.01, 0.01), -0.012 if d.y < 0 else 0, 0.008))
        C(tube([base, (base + tip) / 2 + V((0, 0, 0.004)), tip], 0.024, 0.008, seg=6, n=2), 'head', 'Hair')
    for s in (1, -1):
        C(sbox((0.02, 0.05, 0.06), (s * 0.1, 0.0, 1.69), (0, 0, 0), bev=0.006), 'head', 'Hair')                  # Koteletten
    C(sbox((0.11, 0.03, 0.03), (0.0, -0.09, 1.76), (0.2, 0, 0.1), bev=0.01), 'head', 'Hair')                   # Stirnsträhne
    C(sbox((0.05, 0.025, 0.035), (-0.04, -0.105, 1.755), (0.3, 0, -0.5), bev=0.008), 'head', 'Hair')

    # ===== Arme =====
    for s, sfx in ((1, '.L'), (-1, '.R')):
        X = s * 0.31
        C(ell((0.075, 0.08, 0.075), (s * 0.30, 0, 1.40), seg=14, rings=9), 'shoulder' + sfx, 'Joint')            # Schultergelenk
        C(loft([(1.43, 0.102, 0.1, X, 0), (1.34, 0.1, 0.098, X, 0), (1.21, 0.088, 0.086, X, 0), (1.13, 0.076, 0.074, X, 0)], seg=16, r0=0.03), 'upper_arm' + sfx, 'Suit')
        # Schulterpanzer (orange) + Sicke
        C(sbox((0.125, 0.13, 0.045), (s * 0.355, 0.0, 1.455), (0, s * 0.62, 0), bev=0.016, taper=(0.9, 0.95), sub=0), 'upper_arm' + sfx, 'Accent')
        C(sbox((0.12, 0.125, 0.026), (s * 0.372, 0.0, 1.44), (0, s * 0.78, 0), bev=0.008), 'upper_arm' + sfx, 'Joint')
        C(sbox((0.09, 0.085, 0.015), (s * 0.34, -0.005, 1.478), (0, s * 0.45, 0), bev=0.007), 'upper_arm' + sfx, 'Accent')
        # Gurtband um den Oberarm
        C(loft([(1.285, 0.1, 0.098, X, 0), (1.31, 0.1, 0.098, X, 0)], seg=16), 'upper_arm' + sfx, 'Joint')
        C(loft([(1.145, 0.080, 0.078, X, 0), (1.12, 0.086, 0.084, X, 0), (1.10, 0.080, 0.078, X, 0)], seg=16), 'upper_arm' + sfx, 'Joint')
        # Ellbogen (dunkler Gelenkabschnitt + Polster hinten)
        C(loft([(1.145, 0.074, 0.072, X, 0), (1.12, 0.080, 0.078, X, 0), (1.095, 0.076, 0.072, X, 0), (1.07, 0.078, 0.074, X, 0), (1.045, 0.072, 0.07, X, 0)], seg=16), 'forearm' + sfx, 'Joint')
        C(sbox((0.08, 0.05, 0.085), (X, 0.062, 1.10), bev=0.018, sub=0), 'forearm' + sfx, 'Joint')
        C(loft([(1.06, 0.07, 0.068, X, 0), (0.98, 0.068, 0.066, X, 0), (0.915, 0.058, 0.056, X, 0)], seg=16), 'forearm' + sfx, 'Suit')
        C(sbox((0.026, 0.06, 0.12), (X + s * 0.066, 0.0, 0.99), (0, 0, 0), bev=0.008), 'forearm' + sfx, 'Accent')        # Aussenplatte
        C(sbox((0.07, 0.03, 0.12), (X, -0.052, 1.0), (0, 0, 0), bev=0.008), 'forearm' + sfx, 'Accent')                       # Vorderplatte
        C(loft([(0.925, 0.066, 0.064, X, 0), (0.905, 0.07, 0.068, X, 0), (0.88, 0.067, 0.065, X, 0)], seg=16), 'forearm' + sfx, 'Joint')   # Manschette
        C(loft([(0.915, 0.074, 0.072, X, 0), (0.895, 0.078, 0.076, X, 0), (0.865, 0.077, 0.075, X, 0)], seg=16), 'forearm' + sfx, 'Accent')
        if s == 1:   # Geraet am linken Unterarm
            C(sbox((0.022, 0.058, 0.075), (X + 0.075, 0.0, 1.0), bev=0.006), 'forearm' + sfx, 'Joint')
            C(sbox((0.012, 0.03, 0.045), (X + 0.087, 0.0, 1.0), bev=0.004), 'forearm' + sfx, 'Glow')
        # Handschuh (dunkel, kraeftig)
        hs = 1.08
        C(sbox((0.1, 0.068, 0.092), (X, 0.003, 0.83), (0, 0, 0), bev=0.02, taper=(0.95, 1.0)), 'hand' + sfx, 'Joint')                   # Handruecken/Handflaeche
        C(sbox((0.07, 0.015, 0.05), (X, 0.034, 0.84), (0, 0, 0), bev=0.006), 'hand' + sfx, 'Gear')                                         # Knoechelschutz
        for i, fx in enumerate((-0.033, -0.011, 0.011, 0.033)):
            ln = (0.062, 0.07, 0.065, 0.052)[i]
            pts = [V((X + fx, -0.006, 0.79)), V((X + fx, -0.022, 0.79 - ln * 0.55)), V((X + fx * 1.0, -0.04, 0.79 - ln * 0.85))]
            C(tube(pts, 0.0145, 0.012, seg=8, n=3), 'hand' + sfx, 'Joint')
        tp = [V((X - s * 0.044, -0.01, 0.855)), V((X - s * 0.058, -0.04, 0.83)), V((X - s * 0.052, -0.07, 0.815))]
        C(tube(tp, 0.0185, 0.014, seg=8, n=3), 'hand' + sfx, 'Joint')
        C(loft([(0.875, 0.056, 0.054, X, 0), (0.86, 0.062, 0.06, X, 0), (0.845, 0.056, 0.054, X, 0)], seg=14), 'hand' + sfx, 'Joint')

    # ===== Beine =====
    for s, sfx in ((1, '.L'), (-1, '.R')):
        X = s * 0.115
        C(loft([(0.93, 0.12, 0.12, X, 0), (0.80, 0.122, 0.122, X, 0), (0.64, 0.108, 0.106, X, 0), (0.525, 0.096, 0.096, X, 0)], seg=18, r0=0.02), 'thigh' + sfx, 'Suit')
        # Oberschenkelgurt mit Schnalle
        C(loft([(0.745, 0.118, 0.118, X, 0), (0.715, 0.119, 0.119, X, 0)], seg=20), 'thigh' + sfx, 'Joint')
        C(sbox((0.04, 0.02, 0.04), (X, -0.12, 0.73), bev=0.005), 'thigh' + sfx, 'Gear')
        C(loft([(0.585, 0.098, 0.097, X, 0), (0.558, 0.099, 0.098, X, 0)], seg=20), 'thigh' + sfx, 'Joint')
        # seitliche Naht-/Oranger Streifen
        C(sbox((0.016, 0.034, 0.22), (X + s * 0.103, -0.02, 0.76), (0, s * 0.03, 0), bev=0.005), 'thigh' + sfx, 'Accent') if s == -1 else None
        # Knie: Wellrohr-Gelenk (dunkel)
        C(loft([(0.54, 0.088, 0.088, X, 0), (0.525, 0.099, 0.099, X, 0), (0.51, 0.09, 0.09, X, 0), (0.495, 0.1, 0.1, X, 0), (0.48, 0.09, 0.09, X, 0), (0.465, 0.098, 0.098, X, 0), (0.45, 0.088, 0.088, X, 0)], seg=18), 'shin' + sfx, 'Joint')
        # Knieschutz gross orange
        C(sbox((0.115, 0.055, 0.15), (X, -0.095, 0.495), (-0.12, 0, 0), bev=0.02, taper=(0.9, 1)), 'shin' + sfx, 'Accent')
        C(sbox((0.095, 0.03, 0.115), (X, -0.113, 0.49), (-0.12, 0, 0), bev=0.012), 'shin' + sfx, 'Accent')
        C(sbox((0.13, 0.06, 0.03), (X, -0.09, 0.40), (-0.06, 0, 0), bev=0.01), 'shin' + sfx, 'Joint')      # unterer Halter
        C(sbox((0.13, 0.06, 0.028), (X, -0.09, 0.595), (0.1, 0, 0), bev=0.01), 'thigh' + sfx, 'Joint')
        C(loft([(0.455, 0.088, 0.088, X, 0.004), (0.36, 0.083, 0.088, X, 0.008), (0.25, 0.075, 0.085, X, 0.01), (0.20, 0.082, 0.09, X, 0.012)], seg=18), 'shin' + sfx, 'Suit')
        C(loft([(0.40, 0.092, 0.095, X, 0.008), (0.375, 0.093, 0.096, X, 0.008)], seg=18), 'shin' + sfx, 'Joint')
        # Waden-Panel
        C(sbox((0.07, 0.025, 0.14), (X, 0.098, 0.33), (0.1, 0, 0), bev=0.008), 'shin' + sfx, 'Gear')
        # Stiefel
        C(loft([(0.25, 0.085, 0.092, X, 0.01), (0.20, 0.092, 0.1, X, 0.012), (0.15, 0.095, 0.105, X, 0.012)], seg=18, sq=2.4), 'foot' + sfx, 'Joint')   # Knoechel-Manschette
        C(sbox((0.152, 0.20, 0.115), (X, -0.01, 0.135), (0, 0, 0), bev=0.026, taper=(0.97, 0.97)), 'foot' + sfx, 'Suit')      # Schaft
        C(sbox((0.16, 0.13, 0.085), (X, -0.115, 0.098), (0, 0, 0), bev=0.026), 'foot' + sfx, 'Suit')                           # Zehenkappe
        C(sbox((0.165, 0.075, 0.05), (X, -0.19, 0.075), (0, 0, 0), bev=0.02), 'foot' + sfx, 'Joint')                             # Gummi-Kappe
        C(sbox((0.168, 0.34, 0.052), (X, -0.035, 0.03), (0, 0, 0), bev=0.018), 'foot' + sfx, 'Joint')                          # Sohle
        C(sbox((0.16, 0.30, 0.012), (X, -0.035, 0.062), (0, 0, 0), bev=0.004), 'foot' + sfx, 'Gear')                           # Sohlenband
        for i in range(6):
            yy = -0.16 + i * 0.055
            C(sbox((0.19, 0.03, 0.028), (X, yy, 0.014), bev=0.007), 'foot' + sfx, 'Joint')
        C(sbox((0.012, 0.075, 0.055), (X + s * 0.086, -0.02, 0.15), bev=0.005), 'foot' + sfx, 'Accent')                         # orange Akzent
        C(sbox((0.13, 0.034, 0.016), (X, -0.1, 0.152), (0.1, 0, 0), bev=0.005), 'foot' + sfx, 'Joint')                           # Schnuerriemen
        C(sbox((0.13, 0.034, 0.016), (X, -0.045, 0.176), (0.1, 0, 0), bev=0.005), 'foot' + sfx, 'Joint')
        C(sbox((0.03, 0.036, 0.02), (X, -0.1, 0.162), bev=0.004), 'foot' + sfx, 'Gear')
    # Flicken (R Oberschenkel vorne, L Hueftseite, R Wade) + Stiche
    def patch(bone, c, w, h, rot=(0, 0, 0)):
        C(sbox((w, 0.011, h), c, rot, bev=0.003), bone, 'Patch')
        for i in range(6):
            t = (i + 0.5) / 6 - 0.5
            C(sbox((0.004, 0.013, 0.012), c + V((t * w * 0.9, 0, h * 0.43)), rot, bev=0.001, seg=1), bone, 'Joint')
            C(sbox((0.004, 0.013, 0.012), c + V((t * w * 0.9, 0, -h * 0.43)), rot, bev=0.001, seg=1), bone, 'Joint')
    patch('thigh.R', V((-0.115, -0.108, 0.70)), 0.085, 0.085, (0.05, 0, 0.08))
    patch('shin.L', V((0.115, -0.093, 0.31)), 0.07, 0.07, (-0.05, 0, -0.1))
    patch('thigh.L', V((0.2, 0.0, 0.64)), 0.08, 0.075, (0, 1.571, 0))

    # ===== Rucksack =====
    B = V((0, 0.245, 1.25))
    C(sbox((0.42, 0.19, 0.33), B, bev=0.024), 'pack', 'Suit')
    C(sbox((0.405, 0.18, 0.07), B + V((0, 0.0, 0.195)), bev=0.016), 'pack', 'Accent')                                  # orange Deckel
    C(sbox((0.34, 0.15, 0.03), B + V((0, 0, 0.245)), bev=0.01), 'pack', 'Joint')
    C(sbox((0.40, 0.17, 0.026), B + V((0, 0, -0.178)), bev=0.01), 'pack', 'Accent')
    # Seitenmodule
    for s in (1, -1):
        C(sbox((0.06, 0.15, 0.24), B + V((s * 0.235, 0.0, -0.02)), bev=0.014), 'pack', 'Gear')
        C(sbox((0.02, 0.1, 0.11), B + V((s * 0.272, 0.0, 0.01)), bev=0.006), 'pack', 'Joint')
        for k in range(4): C(sbox((0.022, 0.08, 0.008), B + V((s * 0.276, 0.0, -0.03 + k * 0.025)), bev=0.002, seg=1), 'pack', 'Gear')
        C(sbox((0.05, 0.12, 0.11), B + V((s * 0.215, -0.01, 0.17)), bev=0.012), 'pack', 'Accent') if False else None
    C(sbox((0.012, 0.04, 0.02), B + V((0.268, -0.04, 0.115)), bev=0.003), 'pack', 'Glow')
    # Ruecken-Panel + Emblem + Leuchtleiste
    C(sbox((0.30, 0.016, 0.20), B + V((0, 0.099, 0.04)), bev=0.01), 'pack', 'Suit')
    C(sbox((0.30, 0.016, 0.026), B + V((0, 0.103, 0.158)), bev=0.006), 'pack', 'Joint') if False else None
    C(prism([(-0.5, 0), (-0.14, 0.7), (0.04, 0.34), (0.22, 0.7), (0.5, 0)], -0.007, B + V((0, 0.108, 0.01)), (0, 0, 0), 0.20), 'pack', 'Joint')
    C(sbox((0.29, 0.02, 0.058), B + V((0, 0.101, -0.1)), bev=0.01), 'pack', 'Joint')                                  # Leiste Rahmen
    # Sockel-Rahmen am Ruecken (Streben)
    for s in (1, -1): C(sbox((0.018, 0.02, 0.30), B + V((s * 0.19, 0.098, 0.0)), bev=0.005), 'pack', 'Joint')
    # Schlafrolle / Tank
    BR = V((0, 0.265, 1.04))
    C(cyl_x(0.082, 0.40, BR, (0, 0, 0), seg=20), 'pack', 'Brown')
    for s in (1, -1):
        C(cyl_x(0.09, 0.012, BR + V((s * 0.206, 0, 0)), (0, 0, 0), seg=20), 'pack', 'Gear')
        C(cyl_x(0.087, 0.03, BR + V((s * 0.125, 0, 0)), (0, 0, 0), seg=20), 'pack', 'Joint')                          # Riemen
        C(sbox((0.03, 0.025, 0.03), BR + V((s * 0.125, -0.0, 0.09)), bev=0.005), 'pack', 'Gear')
    C(sbox((0.4, 0.06, 0.07), BR + V((0, -0.06, 0.02)), bev=0.012), 'pack', 'Joint')                                  # Halterung
    # Antenne links oben
    C(sbox((0.04, 0.04, 0.025), B + V((0.14, -0.02, 0.255)), bev=0.006), 'pack', 'Gear')
    C(tube([B + V((0.14, -0.02, 0.265)), B + V((0.14, -0.02, 0.42)), B + V((0.14, -0.02, 0.50))], 0.0075, 0.0055, seg=6), 'pack', 'Joint')
    C(ell((0.011, 0.011, 0.011), B + V((0.14, -0.02, 0.505)), seg=8, rings=6), 'pack', 'Accent')
    # Duesen
    for s in (1, -1):
        nx = s * 0.125
        C(loft([(0.965, 0.036, 0.036, nx, 0.285), (0.925, 0.042, 0.042, nx, 0.285), (0.865, 0.056, 0.056, nx, 0.285)], seg=14, r1=0.02), 'pack', 'Gear')
        C(loft([(0.865, 0.046, 0.046, nx, 0.285), (0.850, 0.040, 0.04, nx, 0.285)], seg=14), 'pack', 'Glow')
        C(loft([(0.955, 0.050, 0.05, nx, 0.285), (0.94, 0.05, 0.05, nx, 0.285)], seg=14), 'pack', 'Accent')
    return None

def make_packseg(arm):
    objs = []
    B = V((0, 0.245, 1.25))
    for k in range(5):
        bm = sbox((0.046, 0.014, 0.036), B + V((-0.106 + k * 0.053, 0.1125, -0.1)), bev=0.006)
        bm.normal_update(); me = bpy.data.meshes.new('PackSeg%d' % k); bm.to_mesh(me); bm.free()
        for p in me.polygons: p.use_smooth = True
        ob = bpy.data.objects.new('PackSeg%d' % k, me); bpy.context.collection.objects.link(ob); me.materials.append(MATS['PackGlow'][1]); attach_bone(ob, arm, 'pack'); objs.append(ob)
    return objs

def make_tool(arm):
    """Laser-Bohrer (orange/grau, industriell) in der rechten Hand. Achse: nach unten (-Z) = Verlaengerung des Unterarms."""
    X = -0.31
    parts = []
    def add(bm, mat): parts.append((bm, mat))
    add(cyl_x(0.016, 0.12, (X, 0.0, 0.825), seg=10), 'Joint')                                                       # Griff (durch die Faust)
    add(sbox((0.095, 0.075, 0.2), (X, -0.012, 0.64), bev=0.022, taper=(0.9, 0.9)), 'Accent')                       # Gehaeuse
    add(sbox((0.07, 0.06, 0.05), (X, 0.04, 0.70), bev=0.012), 'Joint')                                              # Akku hinten
    add(sbox((0.1, 0.08, 0.026), (X, -0.012, 0.745), bev=0.01), 'Joint')
    add(sbox((0.05, 0.012, 0.075), (X, -0.052, 0.65), bev=0.004), 'Joint')
    add(sbox((0.036, 0.008, 0.05), (X, -0.0585, 0.65), bev=0.003), 'Glow')                                          # Anzeige
    add(sbox((0.102, 0.082, 0.02), (X, -0.012, 0.585), bev=0.006), 'Tape')                                          # Warnstreifen
    add(loft([(0.54, 0.052, 0.05, X, -0.012), (0.50, 0.046, 0.044, X, -0.012), (0.42, 0.032, 0.03, X, -0.012), (0.37, 0.026, 0.026, X, -0.012)], seg=16), 'Gear')   # Lauf
    add(loft([(0.50, 0.056, 0.054, X, -0.012), (0.49, 0.056, 0.054, X, -0.012)], seg=16), 'Joint')
    add(loft([(0.455, 0.036, 0.034, X, -0.012), (0.44, 0.04, 0.038, X, -0.012), (0.425, 0.036, 0.034, X, -0.012)], seg=16), 'Accent')
    add(loft([(0.375, 0.032, 0.032, X, -0.012), (0.36, 0.034, 0.034, X, -0.012), (0.345, 0.03, 0.03, X, -0.012), (0.335, 0.02, 0.02, X, -0.012)], seg=16, r1=0.01), 'Glow')   # Emitter
    for s in (1, -1): add(sbox((0.012, 0.012, 0.15), (X + s * 0.032, -0.05, 0.47), bev=0.003), 'Gear')                   # Seitenschienen
    for bm_, _m in parts: bmesh.ops.scale(bm_, vec=(1.22, 1.22, 1.22), space=Matrix.Translation((-X, 0, -0.83)), verts=bm_.verts[:])
    # in ein Objekt mit mehreren Materialien
    me = bpy.data.meshes.new('Tool'); big = bmesh.new()
    mats = []
    for bm, mat in parts:
        if mat not in mats: mats.append(mat)
        bm.normal_update(); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        vm = {v: big.verts.new(v.co) for v in bm.verts}
        for f in bm.faces:
            try:
                nf = big.faces.new([vm[v] for v in f.verts]); nf.material_index = mats.index(mat); nf.smooth = True
            except ValueError: pass
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0) > 0.8:
                ne = big.edges.get((vm[e.verts[0]], vm[e.verts[1]]))
                if ne: ne.smooth = False
        bm.free()
    big.to_mesh(me); big.free()
    for m in mats: me.materials.append(MATS[m][1])
    ob = bpy.data.objects.new('Tool', me); bpy.context.collection.objects.link(ob)
    wn = ob.modifiers.new('wn', 'WEIGHTED_NORMAL'); wn.keep_sharp = True; wn.weight = 50
    with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]): bpy.ops.object.modifier_apply(modifier='wn')
    tint_vertex_colors(ob, None)
    attach_bone(ob, arm, 'hand.R')
    tip = bpy.data.objects.new('ToolTip', None); tip.empty_display_type = 'ARROWS'; tip.empty_display_size = 0.05
    bpy.context.collection.objects.link(tip); tip.location = (X, -0.012 * 1.22, 0.83 - (0.83 - 0.325) * 1.22); attach_bone(tip, arm, 'hand.R')
    tip.parent = ob; tip.parent_type = 'OBJECT'; tip.matrix_parent_inverse = ob.matrix_world.inverted(); bpy.context.view_layer.update()
    return ob, tip

def make_nozzles(arm):
    out = []
    for s, n in ((1, 'NozzleL'), (-1, 'NozzleR')):
        e = bpy.data.objects.new(n, None); e.empty_display_type = 'ARROWS'; e.empty_display_size = 0.05
        bpy.context.collection.objects.link(e); e.location = (s * 0.125, 0.285, 0.845); attach_bone(e, arm, 'pack'); out.append(e)
    return out

# ------------------------------------------------------------------ Vertexfarben (Schmutz / AO)
def tint_vertex_colors(ob, matnames=None):
    me = ob.data
    names = [m.name for m in me.materials]
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
    rnd = random.Random(11)
    # pro Vertex das staerkste Material (erste Flaeche)
    vm = {}
    for p in me.polygons:
        for vi in p.vertices: vm.setdefault(vi, names[p.material_index])
    mw = ob.matrix_world
    for i, v in enumerate(me.vertices):
        mn = vm.get(i, 'Suit'); k = WEAR.get(mn, 0.0)
        co = mw @ v.co
        d = 0.0
        if k > 0:
            low = max(0.0, (0.75 - co.z) / 0.75) ** 1.3
            n = (math.sin(co.x * 41 + co.z * 17) * math.sin(co.y * 37 - co.z * 23) + math.sin(co.z * 53 + co.x * 29)) * 0.5
            n = max(0.0, n) ** 2
            d = k * (0.46 * low + 0.22 * n)
            if co.z < 1.0 and abs(co.x) > 0.02 and mn in ('Suit',): d += 0.06 * k * max(0, math.sin(co.z * 90 + co.x * 13))
        d = min(d, 0.62)
        r, g, b = 1 - d * 0.35, 1 - d * 0.55, 1 - d * 0.78
        ca.data[i].color = (r, g, b, 1)
    me.color_attributes.active_color = ca

def finish_master(arm):
    me = bpy.data.meshes.new('Astronaut'); MASTER.to_mesh(me); MASTER.free()
    for n in MAT_ORDER: me.materials.append(MATS[n][1])
    ob = bpy.data.objects.new('Astronaut', me); bpy.context.collection.objects.link(ob)
    for b in BNAMES: ob.vertex_groups.new(name=b)
    # Gewichte aus Deform-Layer uebernommen (to_mesh schreibt sie)
    wn = ob.modifiers.new('wn', 'WEIGHTED_NORMAL'); wn.keep_sharp = True; wn.weight = 50
    with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]): bpy.ops.object.modifier_apply(modifier='wn')
    tint_vertex_colors(ob)
    ob.parent = arm; md = ob.modifiers.new('Armature', 'ARMATURE'); md.object = arm
    return ob

# ------------------------------------------------------------------ Animation
def bone_rest(arm):
    return {b.name: b.matrix_local.to_3x3() for b in arm.data.bones}

class Rig:
    def __init__(self, arm):
        self.arm = arm; self.R = bone_rest(arm)
        for pb in arm.pose.bones: pb.rotation_mode = 'QUATERNION'
    def apply(self, pose, frame=None):
        """pose: {bone: (rx, ry, rz)} Welt-Achsen-Rotation; 'hips_t'/'root_t': Verschiebung (x,y,z). Fehlende Knochen = Ruhe."""
        for pb in self.arm.pose.bones:
            n = pb.name; e = pose.get(n, (0, 0, 0)); Rc = self.R[n]
            W = Euler(e, 'XYZ').to_matrix(); q = (Rc.inverted() @ W @ Rc).to_quaternion()
            pb.rotation_quaternion = q
            t = pose.get(n + '_t')
            pb.location = (Rc.inverted() @ V(t)) if t else V((0, 0, 0))
            if frame is not None:
                pb.keyframe_insert('rotation_quaternion', frame=frame)
                if n in ('root', 'hips'): pb.keyframe_insert('location', frame=frame)

def S(x): return sin(x)
def relu(x): return max(0.0, x)

def clip_idle(t):
    p = 2 * pi * t; b = S(p); b2 = S(2 * p)
    P = {}
    P['hips_t'] = (0.008 * S(p + 0.6), 0, 0.006 * b - 0.012)
    P['hips'] = (0.0, 0.025 * S(p + 0.6), 0.03 * S(p))
    P['spine'] = (0.012 * b - 0.01, -0.012 * S(p + 0.6), -0.02 * S(p))
    P['chest'] = (0.02 * b + 0.015, -0.01 * S(p + 0.6), 0.015 * S(p + 0.5))
    P['neck'] = (0.02 * S(p - 0.9) - 0.015, 0, 0.05 * S(p + 1.2))
    P['head'] = (0.02 * S(p - 1.4) - 0.01, 0.015 * S(p + 1), 0.06 * S(p + 1.2) + 0.03 * b2)
    P['pack'] = (-0.012 * S(p - 1.0), 0, 0.01 * S(p - 0.8))
    for s, sfx in ((1, '.L'), (-1, '.R')):
        P['shoulder' + sfx] = (0, s * -0.015 * b, 0)
        P['upper_arm' + sfx] = (0.06 + 0.02 * S(p - 0.7 * s), -s * (0.07 + 0.015 * b), 0.0)
        P['forearm' + sfx] = (-0.28 - 0.03 * S(p - 1.0), 0, 0)
        P['hand' + sfx] = (0.05 * S(p - 1.3), 0, 0)
        P['thigh' + sfx] = (-0.03 * s * S(p) + 0.04, -s * 0.045, 0)
        P['shin' + sfx] = (0.07, 0, 0)
        P['foot' + sfx] = (-0.1, 0, 0)
    # Rechte Hand haelt Bohrer vor dem Koerper
    P['upper_arm.R'] = (-0.10 + 0.02 * b, 0.10, 0.0)
    P['forearm.R'] = (-0.40 - 0.02 * S(p - 1), 0, 0)
    P['hand.R'] = (-0.30, 0, 0)
    P['upper_arm.L'] = (0.04 + 0.02 * S(p - 0.7), -0.10 - 0.012 * b, 0.0)
    return P

def gait(ph, a_th, k_fl, a_arm, e0, e1, lean, bob, hy, cy, push, lift):
    P = {}
    # Hueft-/Koerperbewegung
    P['hips_t'] = (0.014 * S(ph) * (0.5 + lift), 0.0, bob * cos(2 * ph) - bob)
    P['hips'] = (lean * 0.35 + 0.02 * cos(2 * ph), 0.045 * S(ph) * (1 + lift), -hy * S(ph))
    P['spine'] = (lean * 0.35, -0.03 * S(ph), cy * S(ph) * 0.5)
    P['chest'] = (lean * 0.45 - 0.01 * cos(2 * ph), -0.025 * S(ph), cy * S(ph) * 0.6)
    P['neck'] = (-lean * 0.25 + 0.02 * S(2 * ph + 1.5), 0, -cy * 0.3 * S(ph))
    P['head'] = (-lean * 0.5 + 0.015 * cos(2 * ph + 1.0), 0.015 * S(ph), -cy * 0.25 * S(ph))
    P['pack'] = (0.05 * S(2 * ph - 1.1) * (0.6 + lift), 0.0, 0.025 * S(ph - 0.9))
    for s, sfx in ((1, '.L'), (-1, '.R')):
        p = ph if s == 1 else ph + pi
        fw = S(p)
        P['thigh' + sfx] = (-a_th * fw + 0.03, -s * 0.03, 0)
        sw = relu(cos(p + 0.45)) ** 1.15
        P['shin' + sfx] = (0.10 + k_fl * sw + 0.07 * relu(-fw) * 0.5, 0, 0)
        th = -a_th * fw + 0.03; sh = P['shin' + sfx][0]
        P['foot' + sfx] = (-(th + sh) * 0.92 + push * relu(-fw) ** 1.3 - 0.35 * relu(fw) * (0.5 + 0.5 * lift) * 0.5, 0, 0)
        # Arme: Gegenschwung
        pa = p + pi
        P['shoulder' + sfx] = (0, 0, 0)
        P['upper_arm' + sfx] = (a_arm * S(pa + pi) * -1 * -1 + 0.0, -s * (0.08 + 0.05 * lift), 0.0)
        P['upper_arm' + sfx] = (-a_arm * S(pa) + 0.05, -s * (0.09 + 0.06 * lift), 0)
        P['forearm' + sfx] = (-(e0 + e1 * relu(S(pa))), 0, 0)
        P['hand' + sfx] = (0.1 * S(pa), 0, 0)
    return P

def clip_walk(t):
    return gait(2 * pi * t, a_th=0.56, k_fl=1.0, a_arm=0.5, e0=0.22, e1=0.35, lean=0.07, bob=0.028, hy=0.10, cy=0.16, push=0.55, lift=0.0)

def clip_run(t):
    P = gait(2 * pi * t, a_th=1.12, k_fl=1.55, a_arm=0.95, e0=1.15, e1=0.35, lean=0.30, bob=0.05, hy=0.16, cy=0.26, push=0.9, lift=0.8)
    ph = 2 * pi * t
    P['hips_t'] = (0.012 * S(ph), 0, 0.06 * abs(cos(ph)) - 0.05)
    P['upper_arm.R'] = (P['upper_arm.R'][0], P['upper_arm.R'][1], 0)
    return P

def clip_jump(t):
    p = 2 * pi * t; b = S(p)
    P = {'hips_t': (0, 0, 0.0 + 0.012 * b), 'hips': (0.05, 0, 0.0), 'spine': (0.04, 0, 0), 'chest': (-0.03 + 0.02 * b, 0, 0), 'neck': (-0.12, 0, 0), 'head': (-0.1 + 0.02 * S(p + 1), 0, 0.04 * S(p)),
         'pack': (0.12 + 0.03 * S(p + 0.6), 0, 0)}
    for s, sfx in ((1, '.L'), (-1, '.R')):
        lead = 1 if s == 1 else 0
        P['thigh' + sfx] = (-0.75 if lead else -0.2, -s * 0.12, 0)
        P['shin' + sfx] = (1.15 + 0.06 * b if lead else 0.9 + 0.06 * S(p + 1), 0, 0)
        P['foot' + sfx] = (0.35, 0, 0)
        P['shoulder' + sfx] = (0, s * 0.22, 0)
        P['upper_arm' + sfx] = (-1.05 + 0.1 * S(p + s), -s * 0.75, 0.0)
        P['forearm' + sfx] = (-0.45, 0, 0)
        P['hand' + sfx] = (0.1 * S(p + 2), 0, 0)
    P['upper_arm.R'] = (-0.75, 0.42, 0); P['forearm.R'] = (-0.8, 0, 0); P['hand.R'] = (-0.3, 0, 0)
    return P

def clip_jet(t):
    p = 2 * pi * t; b = S(p); v = S(8 * p)
    P = {'hips_t': (0, 0, 0.018 * b), 'hips': (0.10 + 0.02 * S(p + 0.5), 0.02 * S(p), 0.03 * S(p + 1)), 'spine': (0.05, 0, 0), 'chest': (0.07 - 0.015 * b, 0.015 * S(p), 0.02 * S(p + 1.4)),
         'neck': (-0.14, 0, 0), 'head': (-0.12 + 0.02 * S(p - 0.8), 0, 0.05 * S(p + 1)),
         'pack': (-0.03 + 0.01 * v, 0.006 * S(5 * p), 0.012 * S(6 * p + 1))}
    for s, sfx in ((1, '.L'), (-1, '.R')):
        P['thigh' + sfx] = (0.18 + 0.1 * S(p - 0.6 * s) - 0.06, -s * (0.12 + 0.04 * b), 0)
        P['shin' + sfx] = (0.45 + 0.12 * S(p - 1.0 * s), 0, 0)
        P['foot' + sfx] = (0.55 + 0.1 * S(p - 1.7 * s), 0, 0)
        P['shoulder' + sfx] = (0, s * 0.1, 0)
        P['upper_arm' + sfx] = (-0.25 + 0.06 * S(p + 0.4 * s), -s * (0.62 + 0.05 * b), 0)
        P['forearm' + sfx] = (-0.35 - 0.05 * S(p), 0, 0)
        P['hand' + sfx] = (0.15 * S(p + 1 + s), 0, 0.0)
    P['upper_arm.R'] = (-0.55 + 0.05 * S(p), 0.38, 0); P['forearm.R'] = (-0.75, 0, 0); P['hand.R'] = (-0.35, 0, 0)
    return P

def clip_mine(t):
    p = 2 * pi * t; b = S(p); vib = 0.6 * S(10 * p) + 0.4 * S(17 * p + 1.3)
    P = {'hips_t': (0, 0.0, -0.045 + 0.004 * b + 0.002 * vib), 'hips': (0.12, 0, 0.12 + 0.01 * b), 'spine': (0.06 + 0.004 * vib, 0, -0.05), 'chest': (0.07 + 0.012 * b + 0.004 * vib, 0, -0.08),
         'neck': (-0.18, 0, 0.02), 'head': (-0.14 + 0.015 * S(p + 1), 0, -0.04 + 0.02 * S(p)),
         'pack': (-0.03 + 0.012 * S(10 * p + 1), 0.008 * S(10 * p), 0.012 * S(17 * p))}
    # breite, tiefe Haltung
    P['thigh.L'] = (-0.42, -0.28, 0); P['shin.L'] = (0.62, 0, 0); P['foot.L'] = (-0.2, 0, 0)
    P['thigh.R'] = (0.08, 0.12, 0); P['shin.R'] = (0.55, 0, 0); P['foot.R'] = (-0.3, 0, 0)
    P['shoulder.L'] = (0, 0.05, 0); P['shoulder.R'] = (0, -0.1, 0)
    # rechter Arm streckt den Bohrer nach vorn (Rueckstoss-Vibration)
    P['upper_arm.R'] = (-1.18 + 0.006 * vib, 0.2 + 0.005 * vib, -0.06); P['forearm.R'] = (-0.38 + 0.02 * vib, 0, 0); P['hand.R'] = (0.12 + 0.03 * vib, 0, 0)
    P['upper_arm.L'] = (-0.78 + 0.006 * vib, -0.3, 0.2); P['forearm.L'] = (-1.0 + 0.01 * vib, 0, 0); P['hand.L'] = (-0.2, 0, 0)
    return P

CLIPS = [('Idle', clip_idle, 90, 30), ("Walk", clip_walk, 18, 30), ("Run", clip_run, 15, 30), ('Jump', clip_jump, 36, 30), ('Mine', clip_mine, 60, 30), ('Jet', clip_jet, 48, 30)]

def make_actions(arm, rig):
    ad = arm.animation_data_create(); acts = {}
    scn = bpy.context.scene; scn.render.fps = 30
    for name, fn, n, fps in CLIPS:
        act = bpy.data.actions.new(name); ad.action = act
        try: act.use_fake_user = True
        except Exception: pass
        for f in range(n + 1): rig.apply(fn((f % n) / n), frame=1 + f)
        act.frame_range = (1, 1 + n) if hasattr(act, 'frame_range') else None
        tr = ad.nla_tracks.new(); tr.name = name
        st = tr.strips.new(name, 1, act); st.name = name
        ad.action = None; acts[name] = act
    return acts

# ------------------------------------------------------------------ Render
def setup_render(res=(900, 900), samples=40):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples
    try: sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = 'AgX' if 'AgX' in [i.identifier for i in sc.view_settings.bl_rna.properties['view_transform'].enum_items] else 'Standard'
    w = bpy.data.worlds.new('W'); w.use_nodes = True; sc.world = w
    bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (0.62, 0.64, 0.68, 1); bg.inputs[1].default_value = 0.8
    def light(name, kind, loc, energy, size, color=(1, 1, 1), target=V((0, 0, 1.0))):
        ld = bpy.data.lights.new(name, kind); ld.energy = energy; ld.color = color
        if kind == 'AREA': ld.size = size
        if kind == 'SUN': ld.angle = 0.2
        ob = bpy.data.objects.new(name, ld); bpy.context.collection.objects.link(ob); ob.location = loc
        d = target - V(loc); ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler(); return ob
    light('key', 'SUN', (2.5, -3.5, 4.0), 3.2, 0, (1.0, 0.95, 0.88))
    light('fill', 'AREA', (-3, -2.5, 1.8), 220, 3.0, (0.85, 0.9, 1.0))
    light('rim', 'AREA', (-1, 3.5, 2.8), 300, 2.0, (1.0, 0.9, 0.8))
    cam = bpy.data.cameras.new('Cam'); co = bpy.data.objects.new('Cam', cam); bpy.context.collection.objects.link(co); sc.camera = co
    # Boden
    bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0)); fl = bpy.context.object; fl.name = 'Floor'
    fm = bpy.data.materials.new('Floor'); fm.use_nodes = True; fm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.5, 0.42, 0.37, 1); fm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.9
    fl.data.materials.append(fm)
    return co

def shoot(co, name, loc, target, lens=50, res=None, ortho=None):
    sc = bpy.context.scene
    co.data.lens = lens; co.data.type = 'PERSP'
    co.location = loc; co.rotation_euler = (V(target) - V(loc)).to_track_quat('-Z', 'Y').to_euler()
    if res: sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = os.path.join(PREV, name + '.png'); bpy.ops.render.render(write_still=True)

def previews(arm, rig):
    os.makedirs(PREV, exist_ok=True)
    quick = '--quick' in sys.argv
    co = setup_render(samples=14 if quick else 40)
    rest = {}
    def pose(fn, t): rig.apply(fn(t) if fn else {}); bpy.context.view_layer.update()
    # Turnaround wie auf dem Referenzblatt
    pose(clip_idle, 0.0)
    D = 4.6; T = (0, 0, 0.93)
    shoot(co, 'front', (0, -D, 0.93), T, 55, (700, 1000))
    shoot(co, 'side', (D, 0, 0.93), T, 55, (700, 1000))
    shoot(co, 'back', (0, D, 0.93), T, 55, (700, 1000))
    shoot(co, 'three_quarter', (2.6, -3.4, 1.2), (0, 0, 0.92), 55, (900, 1100))
    shoot(co, 'helmet_closeup', (0.5, -1.15, 1.72), (0, 0, 1.64), 70, (900, 900))
    if quick:
        pose(clip_mine, 0.1); shoot(co, 'mine_0', (3.0, -3.0, 1.1), (0, 0, 0.9), 50, (700, 800)); return
    shoot(co, 'pack_closeup', (-1.1, 1.3, 1.35), (0, 0.2, 1.2), 60, (900, 900))
    shoot(co, 'tool_closeup', (-1.2, -1.2, 0.9), (-0.3, 0, 0.7), 60, (900, 900))
    for i, t in enumerate((0.0, 0.25, 0.5)):
        pose(clip_walk, t); shoot(co, 'walk_%d' % i, (3.2, -3.2, 1.1), (0, 0, 0.9), 50, (800, 900))
    pose(clip_run, 0.15); shoot(co, 'run_0', (3.2, -3.2, 1.1), (0, 0, 0.9), 50, (800, 900))
    pose(clip_mine, 0.1); shoot(co, 'mine_0', (3.0, -3.0, 1.1), (0, 0, 0.9), 50, (800, 900))
    pose(clip_mine, 0.1); shoot(co, 'mine_side', (3.5, 0.0, 1.1), (0, 0, 0.9), 50, (800, 900))
    pose(clip_jet, 0.1); shoot(co, 'jet_0', (3.2, -3.2, 1.1), (0, 0, 0.9), 50, (800, 900))
    pose(clip_jump, 0.1); shoot(co, 'jump_0', (3.2, -3.2, 1.1), (0, 0, 0.9), 50, (800, 900))
    # Turnaround-Montage
    try:
        from PIL import Image
        ims = [Image.open(os.path.join(PREV, n + '.png')) for n in ('front', 'side', 'back')]
        W = sum(i.width for i in ims); H = max(i.height for i in ims); m = Image.new('RGB', (W, H))
        x = 0
        for i in ims: m.paste(i, (x, 0)); x += i.width
        m.save(os.path.join(PREV, 'turnaround.png'))
    except Exception as ex: print('montage failed', ex)

# ------------------------------------------------------------------ main
def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    make_mats()
    arm = make_armature()
    build_model(arm)
    body = finish_master(arm)
    segs = make_packseg(arm)
    tool, tip = make_tool(arm)
    noz = make_nozzles(arm)
    rig = Rig(arm)
    bpy.context.view_layer.objects.active = arm
    tri = sum(len(p.vertices) - 2 for p in body.data.polygons) + sum(len(p.vertices) - 2 for o in segs + [tool] for p in o.data.polygons)
    print('TRIANGLES', tri, sorted(STAT.items(), key=lambda kv: -kv[1])[:14])
    if '--previews' in sys.argv:
        previews(arm, rig)
        return
    rig.apply({})
    make_actions(arm, rig)
    rig.apply({})
    for o in bpy.data.objects: o.select_set(False)
    RAW = OUT.replace('.glb', '.raw.glb')
    bpy.ops.export_scene.gltf(filepath=RAW, export_format='GLB', export_animations=True, export_animation_mode='NLA_TRACKS',
                              export_apply=False, export_yup=True, export_normals=True, export_vertex_color='ACTIVE',
                              export_skins=True, export_def_bones=False, export_optimize_animation_size=False, export_force_sampling=True,
                              export_image_format='NONE', export_cameras=False, export_lights=False, export_extras=False)
    import subprocess
    subprocess.run([sys.executable, os.path.join(HERE, 'optimize_glb.py'), RAW, OUT], check=True); os.remove(RAW)
    print('EXPORTED', OUT, os.path.getsize(OUT))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'astronaut.blend'))

main()
