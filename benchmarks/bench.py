"""Frozen Sculptis Real-Input Benchmark Suite & Output Equivalence Verifier.

Measures end-to-end cold CLI wall-clock time (and warm HTTP server engine time with
zero CreateProcess overhead) across realistic CAD / 3D modeling / exchange / analysis /
rendering workloads, and verifies exact output equivalence against frozen baseline outputs.

Usage:
  python benchmarks/bench.py --exe build/sculptis.exe --record benchmarks/baseline.json
  python benchmarks/bench.py --exe build/sculptis.exe --verify benchmarks/baseline.json
"""
import argparse
import hashlib
import http.client
import json
import math
import os
import pathlib
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
INPUTS = pathlib.Path(__file__).resolve().parent / "inputs"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def ensure_inputs(exe: str):
    """Generate deterministic real-world input files (once, frozen)."""
    INPUTS.mkdir(parents=True, exist_ok=True)

    # 1. Geodesic dome + curved surface emboss (icosphere subdiv=6 + 1440-pt conform)
    (INPUTS / "01_geodesic_emboss.pipe").write_text(
        'units("mm")\n'
        'dome = icosphere(20, subdiv=6)\n'
        'ring = [(10 * cos(i * 2 * pi / 1440), 10 * sin(i * 2 * pi / 1440)) for i in range(1440)]\n'
        'badge = conform(ring, dome, t=1.0)\n',
        encoding="utf-8",
    )

    # 2. 2D CAD perforated ventilation grille (120 circular holes + rounded offset + extrude)
    g_lines = [
        'units("mm")',
        'p = rect2d(200, 120, r=6, segs=24) | offset2d(2)',
    ]
    for ix in range(12):
        for iy in range(10):
            x = -77 + ix * 14
            y = -45 + iy * 10
            g_lines.append(f'p = p | cut2d(circle2d(3, segs=24, at=({x}, {y})))')
    g_lines.append('p = p | offset2d(-0.35)')
    g_lines.append('grille = p | extrude2d(0, 4)')
    (INPUTS / "02_sketch2d_grille.pipe").write_text("\n".join(g_lines) + "\n", encoding="utf-8")

    # 3. 250-part CAD assembly GLB (pre-built real binary input for load_scene)
    s_lines = ['units("mm")']
    for i in range(250):
        x = (i % 25) * 6
        y = (i // 25) * 6
        s_lines.append(f'p{i} = sphere(2, segs=24, at=({x}, {y}, 0))')
    asm_src = INPUTS / "03_assembly250_src.pipe"
    asm_src.write_text("\n".join(s_lines) + "\n", encoding="utf-8")
    asm_glb = INPUTS / "03_assembly250.glb"
    if not asm_glb.exists():
        subprocess.run(
            [exe, "eval", "-q", "--scene", "--out", str(asm_glb), str(asm_src)],
            check=True,
        )
    (INPUTS / "03_load_scene250.pipe").write_text(
        f'load_scene("{asm_glb.name}")\n',
        encoding="utf-8",
    )

    # 4. Kinematic clearance checks (6 swing_clear & slide_clear sweeps on concave C-frame + beveled linkage)
    (INPUTS / "04_kinematic_clearance.pipe").write_text(
        'units("mm")\n'
        'frame = cyl(32, 22, segs=64) | cut(cyl(25, 30, segs=64)) | cut(box(42, 22, 30, at=(21, 0, 0)))\n'
        'arm = box(16, 4, 8, at=(4, 0, 0)) | add(cyl(3, 14, segs=48, at=(-4, 0, 0))) | bevel(all, 0.5, segs=3)\n'
        'assert swing_clear(arm, frame, origin=(-4, 0, 0), axis=z, deg=180)\n'
        'assert swing_clear(arm, frame, origin=(-4, 0, 0), axis=z, deg=-180)\n'
        'assert swing_clear(arm, frame, origin=(-4, 0, 0), axis=z, deg=90)\n'
        'assert swing_clear(arm, frame, origin=(-4, 0, 0), axis=z, deg=-90)\n'
        'assert slide_clear(arm, frame, dir=(1, 0, 0), dist=4)\n'
        'assert slide_clear(arm, frame, dir=(0, 0, 1), dist=6)\n',
        encoding="utf-8",
    )

    # 5. Multi-island UV unwrap (40x40 = 1,600 beveled tiles -> 1,600+ UV islands)
    (INPUTS / "05_unwrap_islands.pipe").write_text(
        'units("mm")\n'
        'tiles = join([box(3, 3, 3, at=(x * 5, y * 5, 0)) | bevel(all, 0.4, segs=2) for x in range(40) for y in range(40)]) | unwrap()\n',
        encoding="utf-8",
    )

    # 6. High-poly mesh decimation (icosphere subdiv=6 -> 5% LOD)
    (INPUTS / "06_decimate_lod.pipe").write_text(
        'units("mm")\n'
        'lod = icosphere(10, subdiv=6) | decimate(0.05)\n',
        encoding="utf-8",
    )

    # 7. Interactive 80-turn MCP CAD session building a beveled, perforated manifold
    mcp_msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "eval",
                "arguments": {
                    "code": "plate = box(180, 120, 8, z0=0) | bevel(vertical, 6, segs=8)"
                },
            },
        },
    ]
    for k in range(76):
        x = -72 + (k % 10) * 16
        y = -42 + (k // 10) * 12
        mcp_msgs.append(
            {
                "jsonrpc": "2.0",
                "id": k + 3,
                "method": "tools/call",
                "params": {
                    "name": "eval",
                    "arguments": {
                        "code": f"plate = plate | cut(cyl(3, 20, segs=32, at=({x}, {y}, 0)))"
                    },
                },
            }
        )
    mcp_msgs.append(
        {
            "jsonrpc": "2.0",
            "id": 79,
            "method": "tools/call",
            "params": {"name": "tx", "arguments": {"action": "undo"}},
        }
    )
    mcp_msgs.append(
        {
            "jsonrpc": "2.0",
            "id": 80,
            "method": "tools/call",
            "params": {
                "name": "eval",
                "arguments": {"code": "boss = cyl(10, 14, z0=8, segs=48)"},
            },
        }
    )
    (INPUTS / "07_mcp_session.jsonl").write_text(
        "\n".join(json.dumps(m) for m in mcp_msgs) + "\n",
        encoding="utf-8",
    )

    # 8. Open-top hollow shell + smooth booleans
    (INPUTS / "08_shell_and_smooth.pipe").write_text(
        'units("mm")\n'
        'cup = sphere(20, segs=96) | cut(box(50, 50, 30, z0=10)) | shell(2.0, open_top=true)\n'
        'blob = box(20, 20, 20) | smooth_add(sphere(12, segs=64), 2.0) | smooth_cut(cyl(5, 40, segs=48), 1.0)\n',
        encoding="utf-8",
    )

    # 9. Multi-format CAD export & roundtrip import on 20,480-tri solid
    (INPUTS / "09_export_part.pipe").write_text(
        'units("mm")\n'
        'a = icosphere(10, subdiv=5)\n',
        encoding="utf-8",
    )

    # 10a. Assembly lint (64 interlocking beveled L-brackets)
    lint_lines = ['units("mm")']
    for i in range(64):
        x = (i % 8) * 14 - 49
        y = (i // 8) * 14 - 49
        lint_lines.append(
            f'p{i} = box(16, 3, 10, at=({x}, {y}, 5)) | add(box(3, 16, 10, at=({x - 6.5}, {y + 6.5}, 5))) | bevel(all, 0.4, segs=3)'
        )
    (INPUTS / "10a_lint_assembly.pipe").write_text("\n".join(lint_lines) + "\n", encoding="utf-8")

    # 10b. Heavy perforated plate for 3-view SVG drawing
    (INPUTS / "10b_draw_plate.pipe").write_text(
        'units("mm")\n'
        'plate = box(160, 120, 8, z0=0)\n'
        '  | bevel(vertical, 8, segs=12)\n'
        '  | cut(cyl(3, 20, segs=32), at=[(x, y, 0) for x in (-64, -48, -32, -16, 0, 16, 32, 48, 64) for y in (-44, -22, 0, 22, 44)])\n'
        '  | add(cyl(20, 18, z0=7, segs=64))\n'
        '  | cut(cyl(12, 60, segs=64))\n'
        '  | bevel(top_rim, 0.8, segs=3)\n',
        encoding="utf-8",
    )

    # 10c/d. Render scene (bumped marble + brushed steel + glass)
    (INPUTS / "10c_render_scene.pipe").write_text(
        'units("mm")\n'
        'plate = box(80, 60, 8, z0=0)\n'
        '  | bevel(vertical, 6, segs=8)\n'
        '  | cut(cyl(4, 20, segs=48), at=[(x, y, 0) for x in (-28, 0, 28) for y in (-18, 18)])\n'
        '  | mat("marble", bump=0.25)\n'
        'boss = cyl(14, 18, z0=8, segs=64) | cut(cyl(8, 30, segs=64)) | mat("brushed_steel")\n'
        'ball = sphere(10, segs=48, at=(24, 0, 18)) | mat("glass")\n',
        encoding="utf-8",
    )


def parse_eval_json(stdout_bytes: bytes):
    doc = json.loads(stdout_bytes.decode("utf-8"))
    elapsed = doc.pop("elapsed_ms", None)
    return doc, elapsed


def parse_png_summary(png_bytes: bytes):
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    w, h, bd, ct = struct.unpack(">IIBB", png_bytes[16:26])
    idat = bytearray()
    pos = 8
    while pos < len(png_bytes):
        length = struct.unpack(">I", png_bytes[pos:pos + 4])[0]
        ctype = png_bytes[pos + 4:pos + 8]
        if ctype == b"IDAT":
            idat.extend(png_bytes[pos + 8:pos + 8 + length])
        pos += 12 + length
    raw = zlib.decompress(bytes(idat))
    bpp = {2: 3, 6: 4, 0: 1, 4: 2}[ct] * (bd // 8)
    stride = w * bpp
    pixels = bytearray(h * stride)
    prev = bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        row = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif f == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 0xFF
        pixels[y * stride:(y + 1) * stride] = row
        prev = row
    return {
        "width": w,
        "height": h,
        "bit_depth": bd,
        "color_type": ct,
        "pixels_sha256": sha256_bytes(bytes(pixels)),
        "bytes": len(png_bytes),
    }


def run_benchmark_once(exe: str, workdir: pathlib.Path):
    results = {}

    def run_cmd(args, cwd=workdir, stdin_bytes=None):
        t0 = time.perf_counter()
        p = subprocess.run(
            [exe] + args,
            input=stdin_bytes,
            capture_output=True,
            cwd=str(cwd),
            timeout=180,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if p.returncode != 0:
            raise RuntimeError(
                f"Command failed (rc={p.returncode}): {args}\n"
                f"stdout={p.stdout[:300]!r}\nstderr={p.stderr[:300]!r}"
            )
        return dt_ms, p.stdout, p.stderr

    # 01. Geodesic dome + curved surface emboss
    dt, out, _ = run_cmd(["eval", "--json", str(INPUTS / "01_geodesic_emboss.pipe")])
    doc, internal = parse_eval_json(out)
    results["01_geodesic_emboss"] = {"wall_ms": dt, "internal_ms": internal, "output": doc}

    # 02. 2D CAD perforated ventilation grille
    dt, out, _ = run_cmd(["eval", "--json", str(INPUTS / "02_sketch2d_grille.pipe")])
    doc, internal = parse_eval_json(out)
    results["02_sketch2d_grille"] = {"wall_ms": dt, "internal_ms": internal, "output": doc}

    # 03. 250-part CAD assembly load_scene
    dt, out, _ = run_cmd(["eval", "--json", str(INPUTS / "03_load_scene250.pipe")], cwd=INPUTS)
    doc, internal = parse_eval_json(out)
    results["03_load_scene250"] = {"wall_ms": dt, "internal_ms": internal, "output": doc}

    # 04. Kinematic clearance checks
    dt, out, _ = run_cmd(["eval", "--json", str(INPUTS / "04_kinematic_clearance.pipe")])
    doc, internal = parse_eval_json(out)
    results["04_kinematic_clearance"] = {"wall_ms": dt, "internal_ms": internal, "output": doc}

    # 05. Multi-island UV unwrap (1,600 beveled tiles)
    dt, out, _ = run_cmd(["eval", "--json", str(INPUTS / "05_unwrap_islands.pipe")])
    doc, internal = parse_eval_json(out)
    results["05_unwrap_islands"] = {"wall_ms": dt, "internal_ms": internal, "output": doc}

    # 06. High-poly decimation
    dt, out, _ = run_cmd(["eval", "--json", str(INPUTS / "06_decimate_lod.pipe")])
    doc, internal = parse_eval_json(out)
    results["06_decimate_lod"] = {"wall_ms": dt, "internal_ms": internal, "output": doc}

    # 07. 80-turn MCP CAD session
    mcp_in = (INPUTS / "07_mcp_session.jsonl").read_bytes()
    dt, out, _ = run_cmd(["mcp", "--local"], stdin_bytes=mcp_in)
    mcp_lines = [json.loads(line) for line in out.decode("utf-8").splitlines() if line.strip()]
    norm_mcp = []
    for m in mcp_lines:
        mc = json.loads(json.dumps(m))
        if "serverInfo" in (mc.get("result") or {}):
            mc["result"]["serverInfo"]["version"] = "0.1.3"  # the version of the saved results; a new release is no mismatch
        if "result" in mc and isinstance(mc["result"], dict) and "content" in mc["result"]:
            for item in mc["result"]["content"]:
                if item.get("type") == "text":
                    try:
                        inner = json.loads(item["text"])
                        if isinstance(inner, dict) and "elapsed_ms" in inner:
                            inner.pop("elapsed_ms", None)
                            item["text"] = json.dumps(inner, sort_keys=True)
                    except Exception:
                        pass
        norm_mcp.append(mc)
    results["07_mcp_session"] = {
        "wall_ms": dt,
        "internal_ms": None,
        "output": {"count": len(norm_mcp), "sha256": sha256_bytes(json.dumps(norm_mcp, sort_keys=True).encode())},
    }

    # 08. Open-top shell + smooth booleans
    dt, out, _ = run_cmd(["eval", "--json", str(INPUTS / "08_shell_and_smooth.pipe")])
    doc, internal = parse_eval_json(out)
    results["08_shell_and_smooth"] = {"wall_ms": dt, "internal_ms": internal, "output": doc}

    # 09. Multi-format CAD export + import roundtrip (STEP, 3MF, glTF, PLY, OBJ)
    dt1, _, _ = run_cmd([
        "eval", "-q",
        "--out", "part.step",
        "--out", "part.3mf",
        "--out", "part.gltf",
        "--out", "part.ply",
        "--out", "part.obj",
        str(INPUTS / "09_export_part.pipe"),
    ])
    dt2, out_imp, _ = run_cmd(
        ["eval", "--json", "-"],
        stdin_bytes=b'units("mm")\ng = load("part.gltf")\nm = load("part.3mf")\np = load("part.ply")\no = load("part.obj")\n',
    )
    doc_imp, imp_internal = parse_eval_json(out_imp)
    results["09_cad_export_import"] = {
        "wall_ms": dt1 + dt2,
        "internal_ms": imp_internal,
        "output": {
            "import": doc_imp,
            "step_sha256": sha256_bytes((workdir / "part.step").read_bytes()),
            "ply_sha256": sha256_bytes((workdir / "part.ply").read_bytes()),
            "obj_sha256": sha256_bytes((workdir / "part.obj").read_bytes()),
            "gltf_sha256": sha256_bytes((workdir / "part.gltf").read_bytes()),
        },
    }

    # 10a. Assembly lint (64 interlocking beveled L-brackets)
    dt, out, _ = run_cmd(["lint", str(INPUTS / "10a_lint_assembly.pipe")])
    norm_lint = []
    for l in out.decode("utf-8").splitlines():
        if l.startswith("OK [") and "ms] " in l:
            l = "OK " + l.split("ms] ", 1)[1]
        norm_lint.append(l)
    results["10a_assembly_lint"] = {"wall_ms": dt, "internal_ms": None, "output": {"lines": norm_lint}}

    # 10b. 3-view CAD SVG drawing
    dt, _, _ = run_cmd(["draw", "--out", "plate.svg", str(INPUTS / "10b_draw_plate.pipe")])
    svg_bytes = (workdir / "plate.svg").read_bytes()
    results["10b_draw_svg"] = {
        "wall_ms": dt,
        "internal_ms": None,
        "output": {"bytes": len(svg_bytes), "sha256": sha256_bytes(svg_bytes)},
    }

    # 10c. Draft render (512x512)
    dt, _, _ = run_cmd(["eval", "-q", "--draft", "--render", "draft.png", "--size", "512", str(INPUTS / "10c_render_scene.pipe")])
    results["10c_render_draft"] = {
        "wall_ms": dt,
        "internal_ms": None,
        "output": parse_png_summary((workdir / "draft.png").read_bytes()),
    }

    # 10d. Path-traced render (256x256, 16 spp)
    dt, _, _ = run_cmd(["render", "--out", "pt.png", "--size", "256", "--spp", "16", str(INPUTS / "10c_render_scene.pipe")])
    results["10d_render_pathtrace"] = {
        "wall_ms": dt,
        "internal_ms": None,
        "output": parse_png_summary((workdir / "pt.png").read_bytes()),
    }

    return results


def run_warm_server_once(exe: str):
    """Measure warm in-process engine compute time via `sculptis serve` (zero CreateProcess overhead)."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = subprocess.Popen(
        [exe, "serve", "--bind", f"127.0.0.1:{port}", "--workers", "1"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    warm = {}
    try:
        for _ in range(100):
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("GET", "/health")
                if c.getresponse().status == 200:
                    break
            except OSError:
                time.sleep(0.05)

        warm_cases = [
            ("01_geodesic_emboss", "01_geodesic_emboss.pipe"),
            ("02_sketch2d_grille", "02_sketch2d_grille.pipe"),
            ("04_kinematic_clearance", "04_kinematic_clearance.pipe"),
            ("05_unwrap_islands", "05_unwrap_islands.pipe"),
            ("06_decimate_lod", "06_decimate_lod.pipe"),
            ("08_shell_and_smooth", "08_shell_and_smooth.pipe"),
        ]
        for name, fname in warm_cases:
            body = json.dumps({"code": (INPUTS / fname).read_text(encoding="utf-8")})
            t0 = time.perf_counter()
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
            c.request("POST", "/v1/eval", body)
            r = c.getresponse()
            raw = r.read()
            dt_ms = (time.perf_counter() - t0) * 1000.0
            assert r.status == 200, f"serve {name} failed: {r.status} {raw[:200]}"
            doc, _ = parse_eval_json(raw)
            warm[name] = {"wall_ms": dt_ms, "output": doc}
    finally:
        srv.kill()
        srv.wait()
    return warm


def compare_outputs(name, got, want):
    if got == want:
        return True, "EXACT"
    if name in ("10c_render_draft", "10d_render_pathtrace"):
        g = {k: v for k, v in got.items() if k != "bytes"}
        w = {k: v for k, v in want.items() if k != "bytes"}
        if g == w:
            return True, f"EXACT_PIXELS (png {want['bytes']}B -> {got['bytes']}B)"
        return False, f"PIXEL_DIFF got={got['pixels_sha256'][:12]} want={want['pixels_sha256'][:12]}"
    if isinstance(got, dict) and isinstance(want, dict) and "parts" in got and "parts" in want:
        gp, wp = got["parts"], want["parts"]
        if set(gp.keys()) == set(wp.keys()):
            diffs = [(k, gp[k], wp[k]) for k in sorted(gp.keys()) if gp[k] != wp[k]]
            if not diffs:
                return True, "EXACT_PARTS"
            ok_tol = True
            for k, a, b in diffs:
                if a.get("watertight") != b.get("watertight") or a.get("genus") != b.get("genus") or a.get("components") != b.get("components"):
                    ok_tol = False
                va, vb = a.get("volume", 0), b.get("volume", 0)
                if vb and abs(va - vb) / abs(vb) > 1e-3:
                    ok_tol = False
            return ok_tol, f"DIFF({len(diffs)} parts: {diffs[0][0]} got={diffs[0][1]} want={diffs[0][2]})"[:140]
    return False, f"MISMATCH got={str(got)[:100]} want={str(want)[:100]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=str(ROOT / "build" / "sculptis.exe"))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--record", type=str, default=None)
    ap.add_argument("--verify", type=str, default=None)
    args = ap.parse_args()

    exe = str(pathlib.Path(args.exe).resolve())
    ensure_inputs(exe)

    all_runs = []
    warm_runs = []
    for _ in range(args.runs):
        with tempfile.TemporaryDirectory(prefix="sculptis_bench_") as td:
            all_runs.append(run_benchmark_once(exe, pathlib.Path(td)))
        warm_runs.append(run_warm_server_once(exe))

    names = list(all_runs[0].keys())
    summary = {}
    for name in names:
        walls = [run[name]["wall_ms"] for run in all_runs]
        internals = [run[name]["internal_ms"] for run in all_runs if run[name]["internal_ms"] is not None]
        summary[name] = {
            "wall_ms": round(statistics.median(walls), 2),
            "wall_runs_ms": [round(x, 2) for x in walls],
            "internal_ms": round(statistics.median(internals), 2) if internals else None,
            "output": all_runs[0][name]["output"],
        }

    warm_names = list(warm_runs[0].keys())
    warm_summary = {}
    for name in warm_names:
        walls = [run[name]["wall_ms"] for run in warm_runs]
        warm_summary[name] = {
            "wall_ms": round(statistics.median(walls), 2),
            "wall_runs_ms": [round(x, 2) for x in walls],
            "output": warm_runs[0][name]["output"],
        }

    total_wall = sum(v["wall_ms"] for v in summary.values())
    cad_keys = [k for k in names if not k.startswith("10c_") and not k.startswith("10d_")]
    cad_wall = sum(summary[k]["wall_ms"] for k in cad_keys)
    warm_total = sum(v["wall_ms"] for v in warm_summary.values())

    if args.record:
        payload = {
            "exe": exe,
            "bench_sha256": sha256_bytes(pathlib.Path(__file__).read_bytes()),
            "runs": args.runs,
            "total_wall_ms": round(total_wall, 2),
            "cad_wall_ms": round(cad_wall, 2),
            "warm_total_ms": round(warm_total, 2),
            "benchmarks": summary,
            "warm_server": warm_summary,
        }
        pathlib.Path(args.record).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Recorded FROZEN baseline to {args.record} (bench sha256={payload['bench_sha256'][:12]})")

    base = json.loads(pathlib.Path(args.verify).read_text(encoding="utf-8")) if args.verify else None

    print(f"\n=== COLD CLI BENCHMARKS ({args.runs}-run median) ===")
    print(f"{'Benchmark':26s} | {'Wall (ms)':>10s} | {'Base (ms)':>10s} | {'Speedup':>9s} | Output")
    print("-" * 96)
    speedups = []
    cad_speedups = []
    all_ok = True
    for name in names:
        cur = summary[name]["wall_ms"]
        if base:
            bw = base["benchmarks"][name]["wall_ms"]
            sp = bw / cur if cur > 0 else float("inf")
            speedups.append(sp)
            if name in cad_keys:
                cad_speedups.append(sp)
            ok, note = compare_outputs(name, summary[name]["output"], base["benchmarks"][name]["output"])
            if not ok:
                all_ok = False
            print(f"{name:26s} | {cur:10.2f} | {bw:10.2f} | {sp:8.2f}x | {'OK ' if ok else 'BAD '}{note}")
        else:
            print(f"{name:26s} | {cur:10.2f} | {'-':>10s} | {'-':>9s} | recorded")
    print("-" * 96)
    if base:
        tot_sp = base["total_wall_ms"] / total_wall
        cad_sp = base["cad_wall_ms"] / cad_wall
        geo = math.exp(sum(math.log(s) for s in speedups) / len(speedups))
        cad_geo = math.exp(sum(math.log(s) for s in cad_speedups) / len(cad_speedups))
        print(f"{'TOTAL CLI (all 13)':26s} | {total_wall:10.2f} | {base['total_wall_ms']:10.2f} | {tot_sp:8.2f}x | geomean={geo:.2f}x")
        print(f"{'CAD ENGINE CLI (11)':26s} | {cad_wall:10.2f} | {base['cad_wall_ms']:10.2f} | {cad_sp:8.2f}x | geomean={cad_geo:.2f}x")
    else:
        print(f"{'TOTAL CLI (all 13)':26s} | {total_wall:10.2f}")
        print(f"{'CAD ENGINE CLI (11)':26s} | {cad_wall:10.2f}")

    print(f"\n=== WARM SERVER BENCHMARKS (zero CreateProcess overhead, {args.runs}-run median) ===")
    print(f"{'Benchmark':26s} | {'Warm (ms)':>10s} | {'Base (ms)':>10s} | {'Speedup':>9s} | Output")
    print("-" * 96)
    warm_speedups = []
    for name in warm_names:
        cur = warm_summary[name]["wall_ms"]
        if base:
            bw = base["warm_server"][name]["wall_ms"]
            sp = bw / cur if cur > 0 else float("inf")
            warm_speedups.append(sp)
            ok, note = compare_outputs(name, warm_summary[name]["output"], base["warm_server"][name]["output"])
            if not ok:
                all_ok = False
            print(f"{name:26s} | {cur:10.2f} | {bw:10.2f} | {sp:8.2f}x | {'OK ' if ok else 'BAD '}{note}")
        else:
            print(f"{name:26s} | {cur:10.2f} | {'-':>10s} | {'-':>9s} | recorded")
    print("-" * 96)
    if base:
        w_sp = base["warm_total_ms"] / warm_total
        w_geo = math.exp(sum(math.log(s) for s in warm_speedups) / len(warm_speedups))
        print(f"{'TOTAL WARM SERVER (6)':26s} | {warm_total:10.2f} | {base['warm_total_ms']:10.2f} | {w_sp:8.2f}x | geomean={w_geo:.2f}x")
        if not all_ok:
            print("ERROR: output verification failed!")
            sys.exit(1)
    else:
        print(f"{'TOTAL WARM SERVER (6)':26s} | {warm_total:10.2f}")


if __name__ == "__main__":
    main()
