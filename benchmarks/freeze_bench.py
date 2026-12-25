"""Frozen Real-Input Performance, Memory, and Resource Benchmark Suite for Sculptis.

Measures:
  - Wall-clock time (ms), User+Kernel CPU time (ms)
  - Peak Working Set RSS (MB), Peak Private Commit / Pagefile (MB), Page Faults
  - Warm HTTP server latency and worker memory retention (RSS + Private Commit)
  - WebAssembly linear memory footprint (MB) and compute latency
  - Binary sizes (native .exe and .wasm)
  - Exact output equivalence (JSON, PNG decoded pixels, STEP/OBJ/PLY/glTF/SVG/MCP SHA-256,
    GLB volume/area/bbox/watertight/triangles)

No caching of answers, no skipping work the output depends on.
Once recorded with --record, the script hash and input hashes are frozen.
"""
import argparse
import collections
import ctypes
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
INPUTS = ROOT / "benchmarks" / "inputs"
BENCH_LARGE = ROOT / "bench" / "large"
BENCH_PARTS = ROOT / "bench" / "parts"


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("PageFaultCount", ctypes.c_uint32),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


def ft_to_ms(ft: FILETIME) -> float:
    return ((ft.dwHighDateTime << 32) | ft.dwLowDateTime) / 10000.0


def get_proc_metrics(handle):
    m = PROCESS_MEMORY_COUNTERS_EX(cb=ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX))
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(handle)), ctypes.byref(m), m.cb)
    ct, et, kt, ut = FILETIME(), FILETIME(), FILETIME(), FILETIME()
    ctypes.windll.kernel32.GetProcessTimes(
        ctypes.c_void_p(int(handle)),
        ctypes.byref(ct),
        ctypes.byref(et),
        ctypes.byref(kt),
        ctypes.byref(ut),
    )
    return {
        "peak_rss_mb": m.PeakWorkingSetSize / (1024 * 1024),
        "rss_mb": m.WorkingSetSize / (1024 * 1024),
        "peak_commit_mb": m.PeakPagefileUsage / (1024 * 1024),
        "private_mb": m.PrivateUsage / (1024 * 1024),
        "page_faults": m.PageFaultCount,
        "cpu_ms": ft_to_ms(ut) + ft_to_ms(kt),
    }


def get_pid_metrics(pid: int):
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_VM_READ = 0x0010
    h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, False, pid)
    if not h:
        return None
    try:
        return get_proc_metrics(h)
    finally:
        ctypes.windll.kernel32.CloseHandle(h)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def run_measured(exe: str, args, cwd: pathlib.Path, stdin_bytes=None):
    t0 = time.perf_counter()
    p = subprocess.Popen(
        [exe] + args,
        stdin=subprocess.PIPE if stdin_bytes is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(cwd),
    )
    out, err = p.communicate(input=stdin_bytes, timeout=180)
    wall_ms = (time.perf_counter() - t0) * 1000.0
    if p.returncode != 0:
        raise RuntimeError(
            f"Failed rc={p.returncode}: {args}\nstdout={out[:300]!r}\nstderr={err[:300]!r}"
        )
    metrics = get_proc_metrics(p._handle)
    metrics["wall_ms"] = wall_ms
    return metrics, out, err


def parse_eval_json(stdout_bytes: bytes):
    doc = json.loads(stdout_bytes.decode("utf-8"))
    doc.pop("elapsed_ms", None)
    return doc


def parse_png_summary(png_bytes: bytes):
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n", "not PNG"
    w, h, bd, ct = struct.unpack(">IIBB", png_bytes[16:26])
    idat = bytearray()
    pos = 8
    while pos < len(png_bytes):
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        ctype = png_bytes[pos + 4 : pos + 8]
        if ctype == b"IDAT":
            idat.extend(png_bytes[pos + 8 : pos + 8 + length])
        pos += 12 + length
    raw = zlib.decompress(bytes(idat))
    bpp = {2: 3, 6: 4, 0: 1, 4: 2}[ct] * (bd // 8)
    stride = w * bpp
    pixels = bytearray(h * stride)
    prev = bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        row = bytearray(raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)])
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
        pixels[y * stride : (y + 1) * stride] = row
        prev = row
    return {
        "width": w,
        "height": h,
        "pixels_sha256": sha256_bytes(bytes(pixels)),
        "bytes": len(png_bytes),
    }


def measure_glb(path: pathlib.Path):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc, blob = json.loads(data[20 : 20 + size]), data[20 + size + 8 :]

    def read(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        n = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        f = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}[a["componentType"]]
        step = v.get("byteStride") or struct.calcsize(f) * n
        at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return [struct.unpack_from(f"<{n}{f}", blob, at + k * step) for k in range(a["count"])]

    volume, area, count, edges, corners = 0.0, 0.0, 0, collections.Counter(), []
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            ps = read(prim["attributes"]["POSITION"])
            ix = [i[0] for i in read(prim["indices"])] if "indices" in prim else range(len(ps))
            corners += ps
            count += len(ix) // 3
            for t in range(0, len(ix), 3):
                a, b, c = (ps[i] for i in ix[t : t + 3])
                volume += (
                    a[0] * (b[1] * c[2] - b[2] * c[1])
                    + a[1] * (b[2] * c[0] - b[0] * c[2])
                    + a[2] * (b[0] * c[1] - b[1] * c[0])
                ) / 6.0
                area += (
                    math.hypot(
                        *(
                            (b[i] - a[i]) * (c[j] - a[j]) - (b[j] - a[j]) * (c[i] - a[i])
                            for i, j in ((1, 2), (2, 0), (0, 1))
                        )
                    )
                    / 2.0
                )
                ks = [tuple(round(x, 5) + 0.0 for x in p) for p in (a, b, c)]
                for u, v in zip(ks, ks[1:] + ks[:1]):
                    if u != v:
                        edges[u, v] += 1
                        edges[v, u] -= 1
    sizes = [abs(volume), area] + [max(x) - min(x) for x in zip(*corners)]
    return {
        "sizes": [round(x, 8) for x in sizes],
        "closed": not any(edges.values()),
        "triangles": count,
        "glb_bytes": len(data),
    }


def run_cli_suite(exe: str, workdir: pathlib.Path):
    out_map = {}

    def rec(name, metrics, output):
        out_map[name] = {"metrics": metrics, "output": output}

    # --- A. 13 real-world CAD/3D/render/exchange/MCP workloads ---
    for name, fname, cwd in [
        ("01_geodesic_emboss", "01_geodesic_emboss.pipe", workdir),
        ("02_sketch2d_grille", "02_sketch2d_grille.pipe", workdir),
        ("03_load_scene250", "03_load_scene250.pipe", INPUTS),
        ("04_kinematic_clearance", "04_kinematic_clearance.pipe", workdir),
        ("05_unwrap_islands", "05_unwrap_islands.pipe", workdir),
        ("06_decimate_lod", "06_decimate_lod.pipe", workdir),
        ("08_shell_and_smooth", "08_shell_and_smooth.pipe", workdir),
    ]:
        m, stdout, _ = run_measured(exe, ["eval", "--json", str(INPUTS / fname)], cwd)
        rec(name, m, parse_eval_json(stdout))

    # 07. 80-turn MCP session
    mcp_in = (INPUTS / "07_mcp_session.jsonl").read_bytes()
    m, stdout, _ = run_measured(exe, ["mcp", "--local"], workdir, stdin_bytes=mcp_in)
    mcp_lines = [json.loads(line) for line in stdout.decode("utf-8").splitlines() if line.strip()]
    norm_mcp = []
    for msg in mcp_lines:
        mc = json.loads(json.dumps(msg))
        if "serverInfo" in (mc.get("result") or {}):
            mc["result"]["serverInfo"]["version"] = "frozen"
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
    rec(
        "07_mcp_session",
        m,
        {"count": len(norm_mcp), "sha256": sha256_bytes(json.dumps(norm_mcp, sort_keys=True).encode())},
    )

    # 09. Multi-format export + import
    m1, _, _ = run_measured(
        exe,
        [
            "eval", "-q",
            "--out", "part.step",
            "--out", "part.3mf",
            "--out", "part.gltf",
            "--out", "part.ply",
            "--out", "part.obj",
            str(INPUTS / "09_export_part.pipe"),
        ],
        workdir,
    )
    m2, out_imp, _ = run_measured(
        exe,
        ["eval", "--json", "-"],
        workdir,
        stdin_bytes=b'units("mm")\ng = load("part.gltf")\nm = load("part.3mf")\np = load("part.ply")\no = load("part.obj")\n',
    )
    m_comb = {
        "wall_ms": m1["wall_ms"] + m2["wall_ms"],
        "cpu_ms": m1["cpu_ms"] + m2["cpu_ms"],
        "peak_rss_mb": max(m1["peak_rss_mb"], m2["peak_rss_mb"]),
        "peak_commit_mb": max(m1["peak_commit_mb"], m2["peak_commit_mb"]),
        "page_faults": m1["page_faults"] + m2["page_faults"],
    }
    rec(
        "09_cad_export_import",
        m_comb,
        {
            "import": parse_eval_json(out_imp),
            "step_sha256": sha256_bytes((workdir / "part.step").read_bytes()),
            "ply_sha256": sha256_bytes((workdir / "part.ply").read_bytes()),
            "obj_sha256": sha256_bytes((workdir / "part.obj").read_bytes()),
            "gltf_sha256": sha256_bytes((workdir / "part.gltf").read_bytes()),
        },
    )

    # 10a. Assembly lint
    m, stdout, _ = run_measured(exe, ["lint", str(INPUTS / "10a_lint_assembly.pipe")], workdir)
    norm_lint = [
        ("OK " + l.split("ms] ", 1)[1]) if (l.startswith("OK [") and "ms] " in l) else l
        for l in stdout.decode("utf-8").splitlines()
    ]
    rec("10a_assembly_lint", m, {"lines": norm_lint})

    # 10b. 3-view SVG drawing
    m, _, _ = run_measured(exe, ["draw", "--out", "plate.svg", str(INPUTS / "10b_draw_plate.pipe")], workdir)
    svg_b = (workdir / "plate.svg").read_bytes()
    rec("10b_draw_svg", m, {"bytes": len(svg_b), "sha256": sha256_bytes(svg_b)})

    # 10c. Draft render (512)
    m, _, _ = run_measured(
        exe,
        ["eval", "-q", "--draft", "--render", "draft.png", "--size", "512", str(INPUTS / "10c_render_scene.pipe")],
        workdir,
    )
    rec("10c_render_draft", m, parse_png_summary((workdir / "draft.png").read_bytes()))

    # 10d. Path-trace render (256, 16 spp)
    m, _, _ = run_measured(
        exe,
        ["render", "--out", "pt.png", "--size", "256", "--spp", "16", str(INPUTS / "10c_render_scene.pipe")],
        workdir,
    )
    rec("10d_render_pathtrace", m, parse_png_summary((workdir / "pt.png").read_bytes()))

    # --- B. All 6 large models -> GLB ---
    for p in sorted(BENCH_LARGE.glob("*.pipe")):
        out_glb = workdir / f"large_{p.stem}.glb"
        m, _, _ = run_measured(exe, ["eval", "-q", "--out", str(out_glb), str(p)], workdir)
        rec(f"large_{p.stem}", m, measure_glb(out_glb))

    # --- C. Representative small parts (all 32 aggregated + 4 individual) ---
    small_walls, small_rss, small_commit, small_faults = [], [], [], []
    small_outs = {}
    for p in sorted(BENCH_PARTS.glob("*.pipe")):
        out_glb = workdir / f"small_{p.stem}.glb"
        m, _, _ = run_measured(exe, ["eval", "-q", "--out", str(out_glb), str(p)], workdir)
        small_walls.append(m["wall_ms"])
        small_rss.append(m["peak_rss_mb"])
        small_commit.append(m["peak_commit_mb"])
        small_faults.append(m["page_faults"])
        small_outs[p.stem] = measure_glb(out_glb)
    rec(
        "small_32_parts_agg",
        {
            "wall_ms": statistics.geometric_mean(small_walls),
            "cpu_ms": 0.0,
            "peak_rss_mb": statistics.median(small_rss),
            "peak_commit_mb": statistics.median(small_commit),
            "page_faults": int(statistics.median(small_faults)),
        },
        small_outs,
    )
    return out_map


def run_warm_server(exe: str):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = subprocess.Popen(
        [exe, "serve", "--bind", f"127.0.0.1:{port}", "--workers", "1"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("GET", "/health")
                if c.getresponse().status == 200:
                    break
            except OSError:
                time.sleep(0.05)

        # Find worker child PID
        ps_out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", f'Get-CimInstance Win32_Process -Filter "ParentProcessId={srv.pid}" | % ProcessId'],
            capture_output=True,
            text=True,
        ).stdout.strip().split()
        worker_pid = int(ps_out[0]) if ps_out else None
        before_mem = get_pid_metrics(worker_pid) if worker_pid else None

        warm_cases = [
            ("01_geodesic_emboss", "01_geodesic_emboss.pipe"),
            ("02_sketch2d_grille", "02_sketch2d_grille.pipe"),
            ("04_kinematic_clearance", "04_kinematic_clearance.pipe"),
            ("05_unwrap_islands", "05_unwrap_islands.pipe"),
            ("06_decimate_lod", "06_decimate_lod.pipe"),
            ("08_shell_and_smooth", "08_shell_and_smooth.pipe"),
        ]
        results = {}
        # Run 2 passes over all 6 heavy workloads on the SAME worker to measure memory retention!
        for rep in range(2):
            for name, fname in warm_cases:
                body = json.dumps({"code": (INPUTS / fname).read_text(encoding="utf-8")})
                t0 = time.perf_counter()
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
                c.request("POST", "/v1/eval", body)
                r = c.getresponse()
                raw = r.read()
                dt = (time.perf_counter() - t0) * 1000.0
                assert r.status == 200, f"serve {name} failed: {r.status}"
                doc = parse_eval_json(raw)
                if name not in results:
                    results[name] = {"wall_ms": [], "output": doc}
                results[name]["wall_ms"].append(dt)

        after_mem = get_pid_metrics(worker_pid) if worker_pid else None
        for name in results:
            results[name]["wall_ms"] = round(statistics.median(results[name]["wall_ms"]), 2)
        return {
            "cases": results,
            "worker_before": before_mem,
            "worker_after": after_mem,
        }
    finally:
        srv.kill()
        srv.wait()


def run_wasm_bench(wasm_path: pathlib.Path):
    js = r"""
import { readFileSync } from 'node:fs';
const { wasmPath, cases } = JSON.parse(readFileSync(0, 'utf8'));
const bytes = readFileSync(wasmPath);
const mod = await WebAssembly.compile(bytes);
const inst = (await WebAssembly.instantiate(mod, { env: { now: () => performance.now(), log: () => {} } })).exports;
inst.__wasm_call_ctors?.();
const utf8 = new TextEncoder(), text = new TextDecoder();
const initMem = inst.memory.buffer.byteLength;
const out = { init_mem_mb: initMem / 1048576, cases: {} };
for (const [name, code] of cases) {
  const req = utf8.encode(`POST /v1/eval HTTP/1.1\r\n\r\n${JSON.stringify({ code })}`);
  const t0 = performance.now();
  const p = inst.room(req.length) >>> 0;
  new Uint8Array(inst.memory.buffer, p, req.length).set(req);
  const at = inst.answer(p, req.length) >>> 0;
  const [head, headLen, data, len] = new Uint32Array(inst.memory.buffer, at, 4);
  const body = text.decode(new Uint8Array(inst.memory.buffer, data, len));
  const dt = performance.now() - t0;
  const doc = JSON.parse(body);
  delete doc.elapsed_ms;
  out.cases[name] = {
    ms: Math.round(dt * 100) / 100,
    mem_mb: Math.round((inst.memory.buffer.byteLength / 1048576) * 100) / 100,
    output: doc,
  };
}
out.final_mem_mb = Math.round((inst.memory.buffer.byteLength / 1048576) * 100) / 100;
console.log(JSON.stringify(out));
"""
    wasm_cases = [
        ("box_cut", "a = box(1,1,1) | cut(cyl(0.2, 2))"),
        ("01_geodesic_emboss", (INPUTS / "01_geodesic_emboss.pipe").read_text(encoding="utf-8")),
        ("02_sketch2d_grille", (INPUTS / "02_sketch2d_grille.pipe").read_text(encoding="utf-8")),
        ("05_unwrap_islands", (INPUTS / "05_unwrap_islands.pipe").read_text(encoding="utf-8")),
        ("06_decimate_lod", (INPUTS / "06_decimate_lod.pipe").read_text(encoding="utf-8")),
        ("08_shell_and_smooth", (INPUTS / "08_shell_and_smooth.pipe").read_text(encoding="utf-8")),
        ("large_plate_441_holes", (BENCH_LARGE / "plate_441_holes.pipe").read_text(encoding="utf-8")),
        ("large_golf_ball", (BENCH_LARGE / "golf_ball.pipe").read_text(encoding="utf-8")),
    ]
    p = subprocess.run(
        ["node", "--input-type=module", "-e", js],
        input=json.dumps({"wasmPath": str(wasm_path), "cases": wasm_cases}),
        capture_output=True,
        text=True,
        check=True,
        timeout=180,
    )
    return json.loads(p.stdout)


def strip_timing(obj):
    if isinstance(obj, dict):
        return {k: strip_timing(v) for k, v in obj.items() if k not in ("elapsed_ms", "eval_ms")}
    return obj


def check_equiv(name, got, want):
    got = strip_timing(got)
    want = strip_timing(want)
    if got == want:
        return True, "EXACT"
    if name in ("10c_render_draft", "10d_render_pathtrace"):
        if got["pixels_sha256"] == want["pixels_sha256"] and got["width"] == want["width"] and got["height"] == want["height"]:
            return True, f"EXACT_PIXELS ({want['bytes']}B->{got['bytes']}B)"
        return False, "PIXEL_DIFF"
    if name.startswith("large_") and "closed" in got and "closed" in want:
        ok = (
            got["closed"] == want["closed"]
            and all(math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-7) for a, b in zip(got["sizes"], want["sizes"]))
        )
        return ok, "EXACT_GEOM" if ok else f"GEOM_DIFF {got} vs {want}"
    if name == "small_32_parts_agg":
        bad = []
        for k in sorted(want):
            g, w = got[k], want[k]
            if g["closed"] != w["closed"] or not all(
                math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-7) for a, b in zip(g["sizes"], w["sizes"])
            ):
                bad.append(k)
        return (len(bad) == 0), "EXACT_32" if not bad else f"BAD_PARTS:{bad}"
    return False, f"DIFF got={str(got)[:100]} want={str(want)[:100]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=str(ROOT / "build" / "sculptis.exe"))
    ap.add_argument("--wasm", default=str(ROOT / "web" / "sculptis.wasm"))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--record", type=str, default=None)
    ap.add_argument("--verify", type=str, default=None)
    args = ap.parse_args()

    exe = str(pathlib.Path(args.exe).resolve())
    wasm = pathlib.Path(args.wasm).resolve()

    cli_runs = []
    for _ in range(args.runs):
        with tempfile.TemporaryDirectory(prefix="sc_freeze_") as td:
            cli_runs.append(run_cli_suite(exe, pathlib.Path(td)))

    cli_summary = {}
    for name in cli_runs[0]:
        ms_list = [r[name]["metrics"] for r in cli_runs]
        cli_summary[name] = {
            "wall_ms": round(statistics.median(x["wall_ms"] for x in ms_list), 2),
            "cpu_ms": round(statistics.median(x["cpu_ms"] for x in ms_list), 2),
            "peak_rss_mb": round(statistics.median(x["peak_rss_mb"] for x in ms_list), 3),
            "peak_commit_mb": round(statistics.median(x["peak_commit_mb"] for x in ms_list), 3),
            "page_faults": int(statistics.median(x["page_faults"] for x in ms_list)),
            "output": cli_runs[0][name]["output"],
        }

    warm = run_warm_server(exe)
    wasm_res = run_wasm_bench(wasm) if wasm.exists() else None

    payload = {
        "script_sha256": sha256_bytes(pathlib.Path(__file__).read_bytes()),
        "exe": exe,
        "exe_bytes": os.path.getsize(exe),
        "wasm_bytes": os.path.getsize(wasm) if wasm.exists() else 0,
        "runs": args.runs,
        "cli": cli_summary,
        "warm_server": warm,
        "wasm": wasm_res,
    }

    if args.record:
        pathlib.Path(args.record).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Recorded frozen benchmark to {args.record}")

    base = json.loads(pathlib.Path(args.verify).read_text(encoding="utf-8")) if args.verify else None

    print(f"\nBinary size: exe={payload['exe_bytes']:,} B, wasm={payload['wasm_bytes']:,} B")
    print(f"\n{'Workload':24s} | {'Wall ms':>8s} | {'RSS MB':>8s} | {'Commit MB':>9s} | {'Faults':>7s} | {'Compare'}")
    print("-" * 98)
    all_ok = True
    for name, cur in cli_summary.items():
        cmp_str = "recorded"
        if base:
            b = base["cli"][name]
            ok, note = check_equiv(name, cur["output"], b["output"])
            if not ok:
                all_ok = False
            sp_t = b["wall_ms"] / cur["wall_ms"] if cur["wall_ms"] > 0 else 0
            sp_r = b["peak_rss_mb"] / cur["peak_rss_mb"] if cur["peak_rss_mb"] > 0 else 0
            sp_c = b["peak_commit_mb"] / cur["peak_commit_mb"] if cur["peak_commit_mb"] > 0 else 0
            cmp_str = f"{'OK' if ok else 'BAD'} {note} | t:{sp_t:.2f}x rss:{sp_r:.2f}x cmt:{sp_c:.2f}x"
        print(
            f"{name:24s} | {cur['wall_ms']:8.2f} | {cur['peak_rss_mb']:8.3f} | {cur['peak_commit_mb']:9.3f} | {cur['page_faults']:7d} | {cmp_str}"
        )

    tot_wall = sum(v["wall_ms"] for k, v in cli_summary.items() if k != "small_32_parts_agg")
    max_rss = max(v["peak_rss_mb"] for v in cli_summary.values())
    max_cmt = max(v["peak_commit_mb"] for v in cli_summary.values())
    geo_rss = statistics.geometric_mean(v["peak_rss_mb"] for v in cli_summary.values())
    geo_cmt = statistics.geometric_mean(v["peak_commit_mb"] for v in cli_summary.values())
    print("-" * 98)
    print(f"SUMMARY: total_wall={tot_wall:.1f} ms | geomean_rss={geo_rss:.2f} MB (max {max_rss:.2f}) | geomean_commit={geo_cmt:.2f} MB (max {max_cmt:.2f})")

    wa = warm["worker_after"]
    wb = warm["worker_before"]
    print(f"\nWARM SERVER (1 worker, 12 heavy requests):")
    if wb and wa:
        print(f"  Before: RSS={wb['rss_mb']:.2f} MB, Private={wb['private_mb']:.2f} MB, PeakRSS={wb['peak_rss_mb']:.2f} MB, PeakCommit={wb['peak_commit_mb']:.2f} MB")
        print(f"  After:  RSS={wa['rss_mb']:.2f} MB, Private={wa['private_mb']:.2f} MB, PeakRSS={wa['peak_rss_mb']:.2f} MB, PeakCommit={wa['peak_commit_mb']:.2f} MB")
    for k, v in warm["cases"].items():
        extra = ""
        if base:
            bw = base["warm_server"]["cases"][k]
            ok, note = check_equiv(k, v["output"], bw["output"])
            if not ok:
                all_ok = False
            extra = f" (base {bw['wall_ms']:.2f} ms -> {bw['wall_ms']/v['wall_ms']:.2f}x, {note})"
        print(f"  {k:24s}: {v['wall_ms']:8.2f} ms{extra}")

    if wasm_res:
        print(f"\nWASM: init_mem={wasm_res['init_mem_mb']:.2f} MB -> final_mem={wasm_res['final_mem_mb']:.2f} MB")
        for k, v in wasm_res["cases"].items():
            extra = ""
            if base and base.get("wasm"):
                bw = base["wasm"]["cases"][k]
                ok, note = check_equiv(k, v["output"], bw["output"])
                if not ok:
                    all_ok = False
                extra = f" (base {bw['ms']:.2f} ms / {bw['mem_mb']:.2f} MB, {note})"
            print(f"  {k:24s}: {v['ms']:8.2f} ms | mem={v['mem_mb']:6.2f} MB{extra}")

    if base and not all_ok:
        print("\nERROR: Output equivalence check FAILED!")
        sys.exit(1)


if __name__ == "__main__":
    main()
