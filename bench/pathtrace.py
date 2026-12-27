"""pathtrace.py [--reps N] [--json OUT] PROGRAM : what glass, see-through and glowing things cost in path-traced pictures.

Every scene is the same 64 balls or a stack of panes at 320x240 and 32 samples a pixel; only the material changes. For each:

  ms       tracing time as the program reports it, median, all threads: without start-up, denoising and saving
  noise    how far the picture is from one with 512 samples, both without denoising: RMS of 8-bit levels, 0 to 255
  cleaned  the same for the denoised picture, which is what a user gets
  cost     time x noise squared against the plain balls: how much longer it takes to get equally clean without denoising

Needs Pillow and numpy. Run it with nothing else going on. It takes a few minutes, most of it for the 512-sample pictures.
"""
import argparse, json, os, pathlib, random, re, statistics, subprocess, tempfile

import numpy
from PIL import Image

LAMP = 'light("area", at=(-3,-4,6), look=(0,0,0), power=500, size=2)\n'
DARK = 'light("area", at=(-3,-4,6), look=(0,0,0), power=0.01, size=2)\n'  # any lamp turns the studio off
VIEW = 'camera((0,-6.5,4.2), (0,0,0.1), fov=38)\n'
GLOW = "color=(0.9,0.5,0.2), emissive=(0.9,0.5,0.2), emission="


def balls(look, lamp=LAMP): return f"b = sphere(0.35, z0=0) | array(8,(1,0,0)) | array(8,(0,1,0)) | move(-3.5,-3.5,0) | {look}\n{lamp}{VIEW}"


def some(n, other, k):
    """Every (8/n)th ball each way glows, the others look like `other`; n x n x k is the same for all, so the light is too."""
    step = 8 // n
    lit = f"[(x-3.5,y-3.5,0) for x in range(0,8,{step}) for y in range(0,8,{step})]"
    out = f'lit = sphere(0.35, at={lit}, z0=0) | mat("lamp", {GLOW}{k})\n'
    if n < 8: out += f'rest = sphere(0.35, at=[(x-3.5,y-3.5,0) for x in range(8) for y in range(8) if x%{step} + y%{step} > 0], z0=0) | {other}\n'
    return out + DARK + VIEW


def panes(n): return ('wall = box(4,0.05,3,at=(0,1.5,1.5)) | mat("w", color=(0.8,0.4,0.1))\n'
                      f'g = box(3,0.02,2.4,at=[(0,-0.1*i,1.3) for i in range({n})]) | mat("glass")\n{LAMP}camera((0,-7,1.6), (0,0,1.3), fov=30)\n')


PLASTIC = 'mat("plastic", color=(0.7,0.3,0.2))'
SCENES = {
    "plain": (balls(PLASTIC), ""),
    "glass": (balls('mat("glass")'), ""),
    "see-through": (balls('mat("film", color=(0.7,0.3,0.2), alpha=0.4)'), ""),
    "1 glowing ball": (some(1, PLASTIC, 64), ""),
    "16 glowing balls": (some(4, PLASTIC, 4), ""),
    "64 glowing balls": (some(8, "", 1), ""),
    "16 glowing, 48 glass": (some(4, 'mat("glass")', 4), ""),
    "4 panes": (panes(4), ""),
    "16 panes, bounces=12": (panes(16), "bounces=12, "),
    "16 panes, bounces=64": (panes(16), "bounces=64, "),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("program"); ap.add_argument("--reps", type=int, default=9); ap.add_argument("--json"); ap.add_argument("--keep", help="folder for the pictures")
    o = ap.parse_args(); program = os.path.abspath(o.program)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(o.keep or tmp); script = tmp / "scene.pipe"

        def shoot(name, spp, clean, more=None):
            text, extra = SCENES[name]; extra = extra if more is None else more
            script.write_text(f"{text}render(size=(320,240), exposure=0, {extra}spp={spp}, denoise={'true' if clean else 'false'})\n")
            png = tmp / f"{re.sub('[^a-z0-9]+', '-', name)}-{spp}{'-clean' if clean else ''}.png"
            said = subprocess.run([program, "eval", "--full", "--scene", "--render", str(png), str(script)], capture_output=True, text=True).stdout
            r = json.loads(said)
            if not r["ok"] or r["warnings"]: raise SystemExit(f"{name}: {said[:1500]}")
            info = r["render"]
            return float(re.search(r"trace=([\d.]+)ms", info)[1]), numpy.asarray(Image.open(png).convert("RGB"), dtype=float), dict(re.findall(r"(bounces|tris|lights|threads)=(\d+)", info))

        ms = {n: [] for n in SCENES}; jobs = list(SCENES); shoot("plain", 32, False)
        for _ in range(o.reps):
            random.shuffle(jobs)
            for n in jobs: ms[n].append(shoot(n, 32, False)[0])
        rows = {}; rms = lambda a, b: float(numpy.sqrt(numpy.mean((a - b) ** 2)))
        for n in SCENES:
            best = shoot(n, 512, False, "bounces=64, " if "panes" in n else None)[1]
            _, raw, info = shoot(n, 32, False); clean = shoot(n, 32, True)[1]
            rows[n] = {"ms": round(statistics.median(ms[n]), 1), "noise": round(rms(raw, best), 2), "cleaned": round(rms(clean, best), 2), **{k: int(v) for k, v in info.items()}}
    base = rows["plain"]; print(f"{'scene':24}{'ms':>8}{'x':>6}{'noise':>8}{'cleaned':>9}{'cost':>7}")
    for n, r in rows.items():
        r["cost"] = round(r["ms"] * r["noise"] ** 2 / (base["ms"] * base["noise"] ** 2), 2)
        print(f"{n:24}{r['ms']:8.0f}{r['ms'] / base['ms']:6.2f}{r['noise']:8.2f}{r['cleaned']:9.2f}{r['cost']:7.2f}  {r['tris']} triangles")
    if o.json: pathlib.Path(o.json).write_text(json.dumps({"reps": o.reps, "size": [320, 240], "spp": 32, "sculptis": subprocess.run([program, "--version"], capture_output=True, text=True).stdout.split("\n")[0], "scenes": rows}, indent=1) + "\n")


if __name__ == "__main__":
    main()
