"""compare.py [--reps N] [--set parts|large] [--json OUT] NAME=PROGRAM ... : times several engines on the same scripts.

Each run starts the program, builds one part of bench/parts (or bench/large) and saves a GLB. The engines take turns in
random order, so whatever else the computer is doing falls on all of them. Windows only (peak memory).
Every GLB is then read back and its volume and closedness worked out here, not taken from the engine.
"""
import argparse, collections, ctypes, json, math, os, pathlib, random, statistics, struct, subprocess, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent


class Memory(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32)] + [(n, ctypes.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "page", "peak_page")]


def run(program, script, out):
    start = time.perf_counter()
    p = subprocess.Popen([program, "eval", "--out", str(out), str(script)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    code = p.wait()
    ms = (time.perf_counter() - start) * 1000
    m = Memory(cb=ctypes.sizeof(Memory))
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(p._handle)), ctypes.byref(m), m.cb)
    return code, ms, m.peak / 1e6


def measure(path):
    """Volume and closedness of a GLB, with corners in the same place taken as one."""
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc, blob = json.loads(data[20:20 + size]), data[20 + size + 8:]

    def read(i):
        a = doc["accessors"][i]; v = doc["bufferViews"][a["bufferView"]]
        n = {"SCALAR": 1, "VEC3": 3}[a["type"]]; f = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}[a["componentType"]]
        step = v.get("byteStride") or struct.calcsize(f) * n; at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return [struct.unpack_from(f"<{n}{f}", blob, at + k * step) for k in range(a["count"])]

    volume, edges = 0.0, collections.Counter()
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            ps = read(prim["attributes"]["POSITION"])
            ix = [i[0] for i in read(prim["indices"])] if "indices" in prim else range(len(ps))
            for t in range(0, len(ix), 3):
                a, b, c = (ps[i] for i in ix[t:t + 3])
                volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
                ks = [tuple(round(x, 5) + 0.0 for x in p) for p in (a, b, c)]
                for u, v in zip(ks, ks[1:] + ks[:1]):
                    if u != v:
                        edges[u, v] += 1; edges[v, u] -= 1
    return abs(volume), not any(edges.values())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("engines", nargs="+"); ap.add_argument("--reps", type=int, default=15); ap.add_argument("--json"); ap.add_argument("--set", default="parts")
    o = ap.parse_args()
    engines = {k: os.path.abspath(v) for k, v in (e.split("=", 1) for e in o.engines)}
    parts = sorted((HERE / o.set).glob("*.pipe"))
    ms, mem, rows = collections.defaultdict(list), collections.defaultdict(list), {}
    with tempfile.TemporaryDirectory() as tmp:
        jobs = [(e, p) for p in parts for e in engines]
        for e, p in jobs:
            run(engines[e], p, pathlib.Path(tmp, f"{e}-{p.stem}.glb"))  # once untimed, to warm the file cache
        failed = set()
        for _ in range(o.reps):
            random.shuffle(jobs)
            for e, p in jobs:
                code, t, m = run(engines[e], p, pathlib.Path(tmp, f"{e}-{p.stem}.glb"))
                ms[e, p.stem].append(t); mem[e].append(m)
                if code: failed.add((e, p.stem))
        first = next(iter(engines))
        print(f"{'part':20}" + "".join(f"{e:>28}" for e in engines) + "     (ms, volume, closed)")
        for p in parts:
            line = f"{p.stem:20}"; rows[p.stem] = {}
            for e in engines:
                f = pathlib.Path(tmp, f"{e}-{p.stem}.glb"); t = statistics.median(ms[e, p.stem])
                vol, closed = measure(f) if f.exists() and (e, p.stem) not in failed else (math.nan, False)
                rows[p.stem][e] = {"ms": round(t, 3), "volume": vol, "closed": closed, "glb": f.stat().st_size if f.exists() else 0}
                line += f"{t:10.2f} {vol:11.5g} {'yes' if closed else 'NO':>5}"
            print(line)
    total = {}
    for e in engines:
        g = statistics.geometric_mean([r[e]["ms"] for r in rows.values()])
        wins = sum(r[first]["ms"] < r[e]["ms"] for r in rows.values())
        total[e] = {"ms": round(g, 2), "peak_mb": round(statistics.median(mem[e]), 2), "program_bytes": os.path.getsize(engines[e]),
                    "closed": sum(r[e]["closed"] for r in rows.values()), "first_is_faster_on": wins}
        print(e, total[e])
    if o.json:
        pathlib.Path(o.json).write_text(json.dumps({"reps": o.reps, "total": total, "parts": rows}, indent=1) + "\n")


main()
