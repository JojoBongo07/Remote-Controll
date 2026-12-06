"""kruemler.glb (bzw. kruemler.opt.glb, falls vorhanden) als base64 in gestrandet.html einbetten
(zwischen den Markern KRUEMLER_GLB_BEGIN/END, direkt hinter dem Astronauten-Block bzw. dem GLTFLoader-Script)."""
import base64, os, re
HERE = os.path.dirname(os.path.abspath(__file__)); HTML = os.path.join(HERE, '..', '..', 'gestrandet.html')
src = os.path.join(HERE, 'kruemler.opt.glb')
if not os.path.exists(src): src = os.path.join(HERE, 'kruemler.glb')
b = base64.b64encode(open(src, 'rb').read()).decode()
block = '<!-- KRUEMLER_GLB_BEGIN (generiert von tools/blender/embed_kruemler.py, Quelle: tools/blender/kruemler.py) -->\n<script>const KRUEMLER_GLB_B64 = "' + b + '";</script>\n<!-- KRUEMLER_GLB_END -->'
s = open(HTML, encoding='utf-8').read()
if 'KRUEMLER_GLB_BEGIN' in s:
    s = re.sub(r'<!-- KRUEMLER_GLB_BEGIN.*?<!-- KRUEMLER_GLB_END -->', lambda m: block, s, flags=re.S)
else:
    anchors = ['<!-- ASTRO_GLB_END -->', '<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/loaders/GLTFLoader.js"></script>']
    t = '<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>'
    gl = anchors[1]
    if gl not in s: s = s.replace(t, t + '\n' + gl, 1)
    a = anchors[0] if anchors[0] in s else gl
    s = s.replace(a, a + '\n' + block, 1)
open(HTML, 'w', encoding='utf-8').write(s); print('embedded', src, len(b))
