"""astronaut.glb als base64 in gestrandet.html einbetten (zwischen den Markern ASTRO_GLB_BEGIN/END, nach dem GLTFLoader-Script)."""
import base64, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); HTML = os.path.join(HERE, '..', '..', 'gestrandet.html')
b = base64.b64encode(open(os.path.join(HERE, 'astronaut.glb'), 'rb').read()).decode()
block = '<!-- ASTRO_GLB_BEGIN (generiert von tools/blender/embed_glb.py, Quelle: tools/blender/astronaut.py) -->\n<script>const ASTRO_GLB_B64 = "' + b + '";</script>\n<!-- ASTRO_GLB_END -->'
s = open(HTML, encoding='utf-8').read()
if 'ASTRO_GLB_BEGIN' in s:
    s = re.sub(r'<!-- ASTRO_GLB_BEGIN.*?<!-- ASTRO_GLB_END -->', lambda m: block, s, flags=re.S)
else:
    a = '<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/loaders/GLTFLoader.js"></script>'
    t = '<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>'
    assert t in s
    if a not in s: s = s.replace(t, t + '\n' + a, 1)
    s = s.replace(a, a + '\n' + block, 1)
open(HTML, 'w', encoding='utf-8').write(s); print('embedded', len(b))
