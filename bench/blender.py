"""blender.py [--reps N] [--json OUT] sculptis=PROGRAM blender=PROGRAM : times Sculptis against Blender on the same models.

blender= is blender.exe, or a python.exe that can `import bpy` (Blender as a Python module; it needs numpy 1.x).
Models are the six of bench/large and eight of bench/parts. The Blender versions are below: bmesh shapes, all cutters of a
step joined so that Blender does one boolean, and the Manifold solver, Blender's fastest. Three times are kept:

  whole     start the program, build the model, save a GLB, quit: what a script or an agent waits for with one call each
  inside    the same without starting and quitting: what is left if Blender is kept open (its second time, when all is loaded)
  build     only making the shape in Blender, without saving it

As in compare.py the saved GLBs are measured here, and a model counts only if both made the same shape: closed, with
volume, surface area and size within 0.01%. Windows only (peak memory). Run it with nothing else going on.
"""
import argparse, json, math, os, pathlib, random, re, statistics, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
PARTS = ["hollow_cube", "l_bracket", "crossed_cyls", "flange_plate", "washer", "pegboard", "spool", "torus_link"]


def build(name):
    """Makes one model in Blender and leaves it as the only object."""
    import bmesh, bpy
    from mathutils import Matrix
    turned = {"x": Matrix.Rotation(math.pi / 2, 4, "Y"), "y": Matrix.Rotation(-math.pi / 2, 4, "X"), "z": Matrix()}

    def solid(make, *ats):
        bm = bmesh.new(); make(bm, Matrix()); me = bpy.data.meshes.new("m")
        ps = [v.co.copy() for v in bm.verts]; bm.verts.index_update(); fs = [[v.index for v in f.verts] for f in bm.faces]; bm.free()
        ms = [at if isinstance(at, Matrix) else Matrix.Translation(at) for at in ats or [Matrix()]]  # made once, then copied
        me.from_pydata([m @ p for m in ms for p in ps], [], [[i + k * len(ps) for i in f] for k in range(len(ms)) for f in fs])
        o = bpy.data.objects.new("m", me); bpy.context.collection.objects.link(o)
        return o

    def box(x, y, z, *ats): return solid(lambda bm, m: bmesh.ops.create_cube(bm, size=1, matrix=m @ Matrix.Diagonal((x, y, z, 1))), *ats)
    def cyl(r, h, segs, *ats, axis="z"): return solid(lambda bm, m: bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r, depth=h, matrix=m @ turned[axis]), *ats)
    def ball(r, segs, *ats): return solid(lambda bm, m: bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=segs // 2, radius=r, matrix=m), *ats)
    def ico(r, levels, *ats): return solid(lambda bm, m: bmesh.ops.create_icosphere(bm, subdivisions=levels + 1, radius=r, matrix=m), *ats)

    def ring(R, r, *ats, n=32, k=16):
        def make(bm, m):
            vs = [[bm.verts.new(m @ Matrix.Rotation(2 * math.pi * i / n, 4, "Z") @ Matrix.Translation((R + r * math.cos(2 * math.pi * j / k), 0, r * math.sin(2 * math.pi * j / k))).translation) for j in range(k)] for i in range(n)]
            for i in range(n):
                for j in range(k): bm.faces.new((vs[i][j], vs[(i + 1) % n][j], vs[(i + 1) % n][(j + 1) % k], vs[i][(j + 1) % k]))
        return solid(make, *ats)

    def apply(o, kind, **settings):
        m = o.modifiers.new("m", kind)
        for k, v in settings.items(): setattr(m, k, v)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=m.name)
        return o

    def join(a, b, how="DIFFERENCE"):
        apply(a, "BOOLEAN", object=b, operation=how, solver="MANIFOLD"); bpy.data.objects.remove(b)
        return a

    def around(n, x): return [Matrix.Rotation(2 * math.pi * i / n, 4, "Z") @ Matrix.Translation((x, 0, 0)) for i in range(n)]

    if name == "dense_spheres": join(ico(1, 5), ico(1, 5, (0.7, 0.13, 0.21)))
    elif name == "gear_60_teeth":
        o = join(cyl(2, 0.5, 96), box(0.3, 0.12, 0.5, *around(60, 2.05)), "UNION")
        join(join(o, cyl(0.6, 2, 96)), cyl(0.3, 2, 48, *around(8, 1.25)))
    elif name == "golf_ball":
        at = [(i * 2.39996, (i + 0.5) / 60 - 1) for i in range(120)]
        join(ball(1, 64), ball(0.12, 24, *[(1.02 * math.cos(a) * math.sqrt(1 - z * z), 1.02 * math.sin(a) * math.sqrt(1 - z * z), 1.02 * z) for a, z in at]))
    elif name == "plate_441_holes": join(box(20, 20, 0.5), cyl(0.18, 2, 32, *[(x * 0.9, y * 0.9, 0) for x in range(-10, 11) for y in range(-10, 11)]))
    elif name == "subdivided": apply(box(1, 2, 0.5), "SUBSURF", levels=4, use_limit_surface=False)  # subsurf(6) stops at 4 levels
    elif name == "vents_135":
        def panel(bm, m):
            bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((12, 8, 0.3, 1)))
            bmesh.ops.bevel(bm, geom=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.1], offset=0.5, offset_type="OFFSET", segments=8, profile=0.5, affect="EDGES")
        join(solid(panel), box(0.2, 1.2, 1, *[(x * 0.4, y * 1.6, 0) for x in range(-13, 14) for y in (-2, -1, 0, 1, 2)]))
    elif name == "hollow_cube":
        o = box(2, 2, 2)
        for s in ((1.6, 1.6, 3), (3, 1.6, 1.6), (1.6, 3, 1.6)): join(o, box(*s))
    elif name == "l_bracket":
        o = join(box(2, 1, 0.4, (0, 0, -0.8)), box(0.4, 1, 2, (-0.8, 0, 0)), "UNION")
        join(join(o, cyl(0.25, 0.6, 48, (0.4, 0, -0.8))), cyl(0.25, 0.6, 48, (-0.8, 0, 0.4), axis="x"))
    elif name == "crossed_cyls": join(cyl(0.5, 2, 48, axis="x"), cyl(0.5, 2, 48, axis="y"), "INTERSECT")
    elif name == "flange_plate": join(join(box(4, 2, 0.4), cyl(0.5, 0.6, 48)), cyl(0.25, 0.6, 32, *[(x, y, 0) for x in (1.4, -1.4) for y in (0.5, -0.5)]))
    elif name == "washer": join(cyl(0.8, 0.12, 64), cyl(0.4, 0.3, 64))
    elif name == "pegboard": join(box(3, 2, 0.2), cyl(0.08, 0.4, 16, *[(-1.2 + 0.4 * i, y, 0) for i in range(7) for y in (-0.7, 0.7)]))
    elif name == "spool": join(join(cyl(0.4, 1, 48), cyl(1, 0.1, 48, (0, 0, 0.5), (0, 0, -0.5)), "UNION"), cyl(0.15, 1.4, 32))
    elif name == "torus_link": join(ring(1, 0.2), ring(1, 0.2, Matrix.Translation((1, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "X")), "UNION")


def inside_blender(name, out, warm):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build(name); bpy.ops.export_scene.gltf(filepath=out, export_format="GLB")
    if warm:  # once more, timed: the first time also loads the exporter, which a Blender that is open has done
        bpy.ops.wm.read_factory_settings(use_empty=True)
    else: return
    t0 = time.perf_counter(); build(name)
    t1 = time.perf_counter(); bpy.ops.export_scene.gltf(filepath=out, export_format="GLB")
    print(f"\nTIMES {(t1 - t0) * 1000} {(time.perf_counter() - t0) * 1000} {bpy.app.version_string}")


def main():
    from compare import Memory, measure
    import ctypes
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("engines", nargs=2); ap.add_argument("--reps", type=int, default=5); ap.add_argument("--json")
    o = ap.parse_args(); engines = {k: os.path.abspath(v) for k, v in (e.split("=", 1) for e in o.engines)}
    files = sorted((HERE / "large").glob("*.pipe")) + [HERE / "parts" / f"{n}.pipe" for n in PARTS]
    inner = ["--background", "--factory-startup", "--python-exit-code", "1", "--python"] if "blender" in pathlib.Path(engines["blender"]).stem.lower() else []
    version = ""

    def run(e, p, out, warm=False):
        nonlocal version
        cmd = [engines[e], "eval", "--json", "--out", str(out), str(p)] if e == "sculptis" else [engines[e], *inner, str(HERE / "blender.py"), "--", "build", *(["warm"] if warm else []), p.stem, str(out)]
        start = time.perf_counter(); q = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        said = q.communicate()[0]; whole = (time.perf_counter() - start) * 1000
        m = Memory(cb=ctypes.sizeof(Memory)); ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(q._handle)), ctypes.byref(m), m.cb)
        if e == "sculptis": made = float(re.search(r'"elapsed_ms":([\d.]+)', said)[1]), None
        elif not warm: made = None, None
        else:
            t = re.search(r"^TIMES (\S+) (\S+) (.*)$", said, re.M)
            if not t: sys.exit(f"{p.stem} failed in Blender, exit code {q.returncode:#x}:\n{said[-2000:]}")
            made = float(t[2]), float(t[1]); version = t[3]
        if q.returncode: sys.exit(f"{e} fails on {p.stem}:\n{said[-2000:]}")
        return whole, *made, m.peak / 1e6

    rows, runs = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        jobs = [(e, p) for p in files for e in engines]
        for e in engines: run(e, files[0], pathlib.Path(tmp, "warm.glb"))
        for _ in range(o.reps):
            random.shuffle(jobs)
            for e, p in jobs:
                out = pathlib.Path(tmp, f"{e}-{p.stem}.glb"); r = run(e, p, out)
                if e == "blender": r = r[0], *run(e, p, out, True)[1:3], r[3]
                runs.setdefault((e, p.stem), []).append(r)
        print(f"{'model':17}{'triangles':>16}{'whole ms':>20}{'x':>6}{'inside ms':>18}{'x':>6}")
        for p in files:
            r = rows[p.stem] = {"set": p.parent.name}
            for e in engines:
                sizes, closed, count = measure(pathlib.Path(tmp, f"{e}-{p.stem}.glb"))
                mid = [statistics.median(x) if x[0] is not None else None for x in zip(*runs[e, p.stem])]
                r[e] = {"whole_ms": round(mid[0], 2), "inside_ms": round(mid[1], 2), **({"build_ms": round(mid[2], 2)} if mid[2] else {}), "peak_mb": round(mid[3], 1), "triangles": count, "closed": closed, "sizes": sizes}
            s, b = r["sculptis"], r["blender"]
            r["same"] = s["closed"] and b["closed"] and all(math.isclose(x, y, rel_tol=1e-4) for x, y in zip(s["sizes"], b["sizes"]))
            print(f"{p.stem:17}{s['triangles']:8}{b['triangles']:8}{s['whole_ms']:10.1f}{b['whole_ms']:10.0f}{b['whole_ms'] / s['whole_ms']:6.0f}{s['inside_ms']:9.1f}{b['inside_ms']:9.1f}{b['inside_ms'] / s['inside_ms']:6.1f}" + ("" if r["same"] else f"  not the same shape, left out {s['sizes']} {b['sizes']} {s['closed']} {b['closed']}"))
    total = {}
    for which in ("large", "parts"):
        same = [r for r in rows.values() if r["same"] and r["set"] == which]
        mean = lambda e, k: statistics.geometric_mean(r[e][k] for r in same)
        total[which] = {"models": len(same), **{f"{e}_{k}": round(mean(e, k), 2) for e in engines for k in ("whole_ms", "inside_ms", "peak_mb")}, "blender_build_ms": round(mean("blender", "build_ms"), 2)}
        total[which].update({f"{k}_ratio": round(mean("blender", f"{k}_ms") / mean("sculptis", f"{k}_ms"), 1) for k in ("whole", "inside")})
        print(which, total[which])
    if o.json: pathlib.Path(o.json).write_text(json.dumps({"reps": o.reps, "blender": version, "sculptis": subprocess.run([engines["sculptis"], "--version"], capture_output=True, text=True).stdout.split("\n")[0], "left_out": [n for n, r in rows.items() if not r["same"]], "total": total, "models": rows}, indent=1) + "\n")


if __name__ == "__main__":
    if "build" in sys.argv[1:] and "--" in sys.argv: inside_blender(*sys.argv[-2:], "warm" in sys.argv)
    else: main()
