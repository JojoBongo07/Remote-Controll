#!/usr/bin/env python3
"""
Granola-Reel Renderer
=====================
Liest den Schnitt aus project.json und rendert das fertige Reel.

    python render.py                    # finales Reel (1080x1920)
    python render.py --preview          # schnelle Vorschau (540x960)
    python render.py --project other.json

Alles, was den Schnitt betrifft (Shots, Quellzeiten, Geschwindigkeiten,
Zooms, Bildausschnitte, Farblook, Musik, ASMR-Pegel), steht in project.json.
Die Originaldateien in media/source werden nur gelesen, nie verändert.
"""
import argparse, json, math, os, subprocess, sys, tempfile
from collections import OrderedDict

import cv2
import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 48000


# ----------------------------------------------------------------- helpers
def smoothstep(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def interp_keys(keys, u):
    """keys: Zahl oder Liste von [u, wert...] mit u in 0..1; weiche Übergänge."""
    if not isinstance(keys, list):
        return keys
    if not isinstance(keys[0], list):            # [a, b] = Start -> Ende
        a, b = keys
        if isinstance(a, list):
            return [x + (y - x) * smoothstep(u) for x, y in zip(a, b)]
        return a + (b - a) * smoothstep(u)
    if u <= keys[0][0]:
        return keys[0][1]
    for (u0, v0), (u1, v1) in zip(keys, keys[1:]):
        if u <= u1:
            k = smoothstep((u - u0) / max(u1 - u0, 1e-9))
            if isinstance(v0, list):
                return [x + (y - x) * k for x, y in zip(v0, v1)]
            return v0 + (v1 - v0) * k
    return keys[-1][1]


def center_at(c, u):
    """[x, y] = fest; [[x, y], [x, y]] = Start -> Ende; [[u, [x, y]], ...] = Keyframes."""
    if not isinstance(c[0], list):
        return c
    if isinstance(c[0][1], list):
        return interp_keys(c, u)
    k = smoothstep(u)
    return [a + (b - a) * k for a, b in zip(c[0], c[1])]


def shot_timemap(shot, dur, n=2000):
    """Gibt Funktion out_t -> src_t zurück (Integral der Geschwindigkeitskurve)."""
    us = np.linspace(0, 1, n)
    sp = np.array([interp_keys(shot.get("speed", 1.0), u) for u in us])
    dt = dur / (n - 1)
    src = shot["src"] + np.concatenate([[0], np.cumsum((sp[1:] + sp[:-1]) / 2 * dt)])
    ts = us * dur
    return (lambda t: float(np.interp(t, ts, src))), (lambda t: float(np.interp(t, ts, sp)))


# ----------------------------------------------------------- frame source
class FrameSource:
    def __init__(self, path):
        self.cap = cv2.VideoCapture(path)
        self.n = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.pos = 0
        self.cache = OrderedDict()

    def get(self, idx):
        idx = int(min(max(idx, 0), self.n - 1))
        if idx in self.cache:
            return self.cache[idx]
        if idx < self.pos or idx > self.pos + 45:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            self.pos = idx
        while self.pos <= idx:
            ok, fr = self.cap.read()
            if not ok:
                fr = self.cache[next(reversed(self.cache))] if self.cache else None
            self.cache[self.pos] = fr
            if len(self.cache) > 12:
                self.cache.popitem(last=False)
            self.pos += 1
        return self.cache[idx]


# ------------------------------------------------------------------ video
def render_video(P, preview, out_path):
    o, s = P["output"], P["source"]
    W, H = (o["width"] // 2, o["height"] // 2) if preview else (o["width"], o["height"])
    fps = o["fps"]
    beat = P["music"]["beat"]
    src = FrameSource(os.path.join(HERE, s["video"]))
    SW, SH, sfps = s["width"], s["height"], s["fps"]
    aspect = W / H

    g = P["grade"]
    vf = g["ffmpeg_filter"]
    if g.get("sharpen", 0) > 0:
        vf += f",unsharp=5:5:{g['sharpen']}:5:5:0"
    if preview:
        crf, preset = 22, "veryfast"
    else:
        crf, preset = o.get("crf", 16), o.get("preset", "slow")
    cmd = ["ffmpeg", "-hide_banner", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-vf", vf + ",format=yuv420p",
           "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           out_path]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    t_out = 0.0
    log = []
    for si, shot in enumerate(P["shots"]):
        dur = shot["beats"] * beat
        # Frames, die in dieses Shot-Fenster fallen (framegenau auf Beat-Raster)
        f0 = int(round(t_out * fps))
        f1 = int(round((t_out + dur) * fps))
        tmap, smap = shot_timemap(shot, dur)
        pulse = shot.get("pulse", 0.0)
        for f in range(f0, f1):
            lt = f / fps - t_out                     # Zeit im Shot
            u = lt / dur
            st = tmap(lt)
            speed = smap(lt)
            # Motion-Blur bei Zeitraffer: Mittel über die übersprungenen Frames (180°-Shutter)
            nblend = int(min(max(round(speed * 0.5), 1), 5)) if shot.get("blend", True) else 1
            fi = st * sfps
            frames = [src.get(int(round(fi)) - k) for k in range(nblend)]
            img = frames[0] if nblend == 1 else np.mean(np.stack(frames).astype(np.float32), 0)

            z = interp_keys(shot.get("zoom", 1.0), u)
            if pulse:                                 # dezenter Zoom-Kick auf jedem Taktanfang
                tb = (f / fps) % (beat * 4)
                z *= 1 + pulse * math.exp(-tb / 0.16)
            cx, cy = center_at(shot.get("center", [0.5, 0.5]), u)
            ch = SH / z
            cw = ch * aspect
            if cw > SW:
                cw = SW; ch = cw / aspect
            x0 = min(max(cx * SW - cw / 2, 0), SW - cw)
            y0 = min(max(cy * SH - ch / 2, 0), SH - ch)
            # Subpixel-genauer Ausschnitt per affiner Abbildung (ruckelfreie Zooms)
            sx, sy = W / cw, H / ch
            M = np.float32([[sx, 0, -x0 * sx], [0, sy, -y0 * sy]])
            interp = cv2.INTER_AREA if sx < 0.9 else cv2.INTER_LANCZOS4
            if interp == cv2.INTER_AREA:
                crop = img[int(y0):int(y0 + ch), int(x0):int(x0 + cw)]
                out = cv2.resize(crop, (W, H), interpolation=cv2.INTER_AREA)
            else:
                out = cv2.warpAffine(img, M, (W, H), flags=interp, borderMode=cv2.BORDER_REFLECT)
            enc.stdin.write(np.clip(out, 0, 255).astype(np.uint8).tobytes())
        log.append((si, shot["id"], round(t_out, 3), round(dur, 3), shot["src"], round(tmap(dur), 3)))
        t_out += dur
    enc.stdin.close()
    enc.wait()
    return t_out, log


# ------------------------------------------------------------------ audio
def load_audio(path):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp = tf.name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "2", "-ar", str(SR),
                    "-c:a", "pcm_f32le", tmp], check=True)
    a, _ = sf.read(tmp, dtype="float32")
    os.unlink(tmp)
    return a


def db(x):
    return 10 ** (x / 20)


def render_audio(P, total, tmpdir):
    m, A = P["music"], P["asmr"]
    beat = m["beat"]
    n = int(round(total * SR))
    music = load_audio(os.path.join(HERE, m["file"]))
    i0 = int(round((m["start"] - m.get("preroll", 0.0)) * SR))
    bed = music[i0:i0 + n].copy()
    bed = np.pad(bed, ((0, n - len(bed)), (0, 0)))
    bed *= db(m.get("gain_db", 0))
    fo = int(m.get("fade_out", 0.5) * SR)
    bed[-fo:] *= np.linspace(1, 0, fo)[:, None] ** 2
    fi = int(m.get("fade_in", 0.0) * SR)
    if fi:
        bed[:fi] *= np.linspace(0, 1, fi)[:, None]

    raw = load_audio(os.path.join(HERE, P["source"]["audio"]))
    asmr = np.zeros((n, 2), np.float32)
    duck = np.zeros(n, np.float32)
    t_out = 0.0
    xf = int(0.012 * SR)                                  # 12 ms Blenden an jedem Schnitt
    for shot in P["shots"]:
        dur = shot["beats"] * beat
        a0, a1 = int(round(t_out * SR)), min(int(round((t_out + dur) * SR)), n)
        tmap, smap = shot_timemap(shot, dur)
        lt = (np.arange(a0, a1) - a0) / SR
        us = np.linspace(0, dur, 400)
        st = np.interp(lt, us, [tmap(x) for x in us])
        sp = np.interp(lt, us, [smap(x) for x in us])
        si = st * SR
        k = np.clip(si.astype(int), 0, len(raw) - 2)
        fr = (si - k)[:, None]
        seg = raw[k] * (1 - fr) + raw[k + 1] * fr      # Zeitkurve folgt dem Bild (Varispeed)
        # bei starkem Zeitraffer leiser werden lassen, ab max_speed ganz stumm
        if A.get("mode") == "hits":
            # Nur kurze Akzent-Sounds: jeder Hit = [Quellzeit, Länge in s, optional Pegel dB]
            g = np.zeros_like(st)
            for h in shot.get("hits", []):
                ht, post = h[0], h[1]
                pre = A.get("hit_pre", 0.025)
                rise = np.clip((st - (ht - pre)) / 0.008, 0, 1)
                fstart = ht + post * 0.35
                fall = np.clip(1 - (st - fstart) / max(ht + post - fstart, 1e-3), 0, 1)
                fall = 0.5 - 0.5 * np.cos(np.pi * fall)        # weiches Ausklingen
                g = np.maximum(g, rise * fall * db(h[2] if len(h) > 2 else 0.0))
            hit_env = np.clip(g, 0, 1)
        else:
            lim = A.get("max_speed", 2.2)
            g = np.clip((lim - sp) / (lim - 1.0 + 1e-9), 0, 1) if lim > 1 else np.ones_like(sp)
            if "asmr_db" in shot and shot["asmr_db"] is None:   # null = Originalton stumm
                g = g * 0
            else:
                g = g * db(shot.get("asmr_db", 0.0))
        seg = seg * g[:, None]
        env = np.ones(len(seg), np.float32)
        e = min(xf, len(env) // 2)
        env[:e] = np.linspace(0, 1, e); env[-e:] = np.linspace(1, 0, e)
        if A.get("enabled", True):
            asmr[a0:a1] += seg * env[:, None]
            if A.get("mode") == "hits":
                duck[a0:a1] = hit_env * A.get("hit_duck_db", 0.0)
            else:
                duck[a0:a1] = shot.get("duck_db", 0.0)
        t_out += dur

    # Ducking-Kurve glätten (80 ms), damit die Musik weich unter ASMR-Momente geht
    w = int(0.08 * SR)
    duck = np.convolve(duck, np.ones(w) / w, mode="same")
    bed *= (10 ** (duck / 20))[:, None]

    mp, ap = os.path.join(tmpdir, "music_bed.wav"), os.path.join(tmpdir, "asmr_raw.wav")
    sf.write(mp, bed, SR, subtype="FLOAT")
    sf.write(ap, asmr, SR, subtype="FLOAT")
    return mp, ap


def mix_audio(P, mp, ap, out_wav):
    A = P["asmr"]
    chain = A["ffmpeg_filter"]
    vol = A.get("gain_db", 0) if A.get("enabled", True) else -120
    fc = (f"[1:a]{chain},volume={vol}dB[as];"
          f"[0:a][as]amix=inputs=2:normalize=0,alimiter=limit=0.89:level=false[mx]")
    tmp = out_wav + ".pre.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp, "-i", ap, "-filter_complex", fc,
                    "-map", "[mx]", "-c:a", "pcm_f32le", tmp], check=True)
    # Lautheit auf Instagram-Ziel (-14 LUFS, -1 dBTP) – zweistufig
    tgt = P["output"].get("loudness_lufs", -14)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af",
                        f"loudnorm=I={tgt}:TP=-1.0:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    js = json.loads(r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}") + 1])
    ln = (f"loudnorm=I={tgt}:TP=-1.0:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:"
          f"measured_LRA={js['input_lra']}:measured_thresh={js['input_thresh']}:"
          f"offset={js['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-af", ln, "-ar", str(SR),
                    "-c:a", "pcm_s24le", out_wav], check=True)
    os.unlink(tmp)
    return js


# ------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=os.path.join(HERE, "project.json"))
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--stems", action="store_true", help="Musik- und ASMR-Spur zusätzlich einzeln speichern")
    a = ap.parse_args()
    P = json.load(open(a.project))
    out = a.out or os.path.join(HERE, P["output"]["preview_file" if a.preview else "file"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with tempfile.TemporaryDirectory(dir=os.path.join(HERE, "media", "work")) as td:
        vid = os.path.join(td, "video.mp4")
        total, log = render_video(P, a.preview, vid)
        for row in log:
            print("  shot %2d %-18s @%6.2fs  %.2fs  src %.2f -> %.2f" % row)
        mp, asmr = render_audio(P, total, td)
        if a.stems:
            sd = os.path.join(os.path.dirname(out), "stems"); os.makedirs(sd, exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp, "-c:a", "pcm_s24le", os.path.join(sd, "music_bed.wav")], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", asmr, "-af", P["asmr"]["ffmpeg_filter"] + f",volume={P['asmr'].get('gain_db', 0)}dB",
                            "-c:a", "pcm_s24le", os.path.join(sd, "asmr.wav")], check=True)
        wav = os.path.join(td, "mix.wav")
        js = mix_audio(P, mp, asmr, wav)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", wav, "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", str(SR),
                        "-movflags", "+faststart", out], check=True)
    print(f"Fertig: {out}  ({total:.2f}s, Lautheit vorher {js['input_i']} LUFS)")


if __name__ == "__main__":
    main()
