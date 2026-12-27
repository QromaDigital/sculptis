"""guard.py: stops a change that makes Sculptis bigger, slower or hungrier. The limits are in bench/limits.json.

  python bench/guard.py            all checks on build/sculptis.exe, about a minute
  python bench/guard.py --size     only the sizes, at once (build.sh and build-web.sh run this)
  python bench/guard.py --accept   take the current build as the one to beat, after a slowdown that was agreed on
  python bench/guard.py --built    note which source build/sculptis.exe came from (build.sh runs this)

Speed and memory are compared with build/guard/best.exe, both programs taking turns on this computer. A build replaces it
only when it is clearly better, so many small slowdowns cannot add up unseen. The hook .githooks/pre-push runs
all checks before a push that changes the program.
"""
import argparse, gzip, hashlib, json, math, os, pathlib, shutil, statistics, subprocess, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "bench"), str(ROOT / "benchmarks")]
LIMITS = json.loads((ROOT / "bench/limits.json").read_text())
EXE, WEB = ROOT / "build/sculptis.exe", ROOT / "web/sculptis.wasm"
KEEP = ROOT / "build/guard"; BEST, BUILT = KEEP / "best.exe", KEEP / "built.json"
GROUPS = {"parts": "small parts", "large": "large parts", "task": "tasks"}
SOURCE = ["src", "app", "tools", "build.sh", "workspace.blood"]  # what the program is made from


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source():
    names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *SOURCE], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    h = hashlib.sha256()
    for n in sorted(set(filter(None, names))):
        if (ROOT / n).is_file():
            h.update(n.encode() + b"\0" + digest(ROOT / n).encode())
    return h.hexdigest()


def sizes():
    bad = []
    for what, path, size, key in (("program", EXE, lambda b: len(b), "program_bytes"), ("web build, zipped", WEB, lambda b: len(gzip.compress(b, 9)), "web_gzip_bytes")):
        if path.exists():
            n, most = size(path.read_bytes()), LIMITS[key]
            print(f"  {what}: {n:,} of {most:,} bytes")
            if n > most: bad.append(f"the {what} is {n - most:,} bytes over its limit")
    return bad


class Runs:
    """Times and peak memory of both programs on every small part, large part and task."""

    def __init__(self, tmp):
        self.ms, self.mem, self.tmp, self.turn = {}, {}, tmp, 0
        self.parts = {f"{s}: {p.stem}": p for s in ("parts", "large") for p in sorted((ROOT / "bench" / s).glob("*.pipe"))}

    def add(self, name, k, ms, mem=None):
        self.ms.setdefault(name, ([], []))[k].append(ms)
        if mem: self.mem.setdefault(name, ([], []))[k].append(mem)

    def round(self, programs, only=None):
        from bench import run_benchmark_once
        from compare import run
        self.turn += 1
        order = (0, 1) if self.turn % 2 else (1, 0)
        for name, p in self.parts.items():
            if only is None or name in only:
                for k in order:
                    code, ms, mem = run(programs[k], p, self.tmp / "o.glb")
                    if code: sys.exit(f"guard: {programs[k]} fails on {name}")
                    self.add(name, k, ms, mem)
        if only is None or any(n.startswith("task") for n in only):
            for k in order:
                for n, r in run_benchmark_once(programs[k], self.tmp).items():
                    self.add(f"task: {n}", k, r["wall_ms"])

    def ratio(self, name):
        """New against best, by the quickest third of the runs: what else the computer does only ever adds time."""
        a, b = (statistics.fmean(sorted(v)[:max(2, len(v) // 3)]) for v in self.ms[name])
        return b / a

    def groups(self):
        """{group: (time, memory)}, new against best."""
        mean = lambda v: math.exp(statistics.fmean(map(math.log, v))) if v else 1.0
        return {g: (mean([self.ratio(n) for n in self.ms if n.startswith(g)]),
                    mean([statistics.median(b) / statistics.median(a) for n, (a, b) in self.mem.items() if n.startswith(g)])) for g in GROUPS}


def timed(programs, tmp, seconds, only=None):
    r = Runs(tmp); end = time.time() + seconds
    while time.time() < end or r.turn < 4: r.round(programs, only)
    return r


def speed():
    """What is worse than in the best build, and whether this one is clearly better."""
    programs, bad = [str(BEST), str(EXE)], []
    whole, one, more = (1 + LIMITS[k] / 100 for k in ("slower_percent", "one_task_slower_percent", "more_memory_percent"))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp); Runs(tmp).round(programs)  # once uncounted, to warm the file cache
        r = timed(programs, tmp, 35); g = r.groups()
        slow = {n for n in r.ms if r.ratio(n) > one}; slower = {k for k in g if g[k][0] > whole}
        for k, (t, m) in g.items():
            print(f"  {GROUPS[k]}: time {(t - 1) * 100:+.1f}%" + (f", memory {(m - 1) * 100:+.1f}%" if k != "task" else ""))
            if m > more: bad.append(f"{GROUPS[k]} need {(m - 1) * 100:.1f}% more memory")
        if slow or slower:  # it can be chance, so it counts only if it is slower the second time too
            print("  timing the slower ones again")
            r2 = timed(programs, tmp, 25, slow | {n for n in r.ms if n.split(":")[0] in slower})
            for k in slower:
                t = min(g[k][0], r2.groups()[k][0])
                if t > whole: bad.append(f"{GROUPS[k]} are {(t - 1) * 100:.1f}% slower overall")
            bad += [f"{n} is {(t - 1) * 100:.0f}% slower" for n in sorted(slow) if (t := min(r.ratio(n), r2.ratio(n))) > one]
    every = [x for v in g.values() for x in v]
    return bad, max(every) < 1.005 and min(every) < 0.99


def keep():
    KEEP.mkdir(parents=True, exist_ok=True); shutil.copyfile(EXE, BEST)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for f in ("size", "accept", "built"): ap.add_argument(f"--{f}", action="store_true")
    o = ap.parse_args()
    if o.built:
        KEEP.mkdir(parents=True, exist_ok=True); BUILT.write_text(json.dumps({"program": digest(EXE), "source": source()})); return
    if o.accept:
        keep(); print("guard: this build is now the one to beat"); return
    print("guard: sizes"); bad = sizes(); better = False
    if not o.size and not bad:
        if not EXE.exists() or not BUILT.exists() or json.loads(BUILT.read_text()) != {"program": digest(EXE), "source": source()}:
            bad.append("build/sculptis.exe is not the real build of this source: run bash build.sh")
        elif not BEST.exists():
            print("guard: no earlier build here to compare the speed with; this one is now the one to beat"); keep()
        elif digest(BEST) != digest(EXE):
            print("guard: speed and memory against the best build, about a minute"); worse, better = speed(); bad += worse
    if bad: sys.exit("guard: STOPPED\n" + "\n".join(f"  - {b}" for b in bad))
    if better: keep()
    print("guard: fine")


if __name__ == "__main__":
    main()
