"""loop.py [--reps N] [--json OUT] PROGRAM : plays an agent's session with the MCP server and times each answer.

The steps are those of docs/mcp.md: read the language, build, look, edit, check, save, then pictures from draft to final.
Each time is from sending the message to having the whole answer, picture included. Run it with nothing else going on.
"""
import argparse, json, os, pathlib, statistics, subprocess, tempfile, time

TABLE = (pathlib.Path(__file__).resolve().parent.parent / "examples/table.pipe").read_text(encoding="utf-8")
PLATE = 'units("mm")\nplate = box(60, 40, 5, z0=0) | cut(cyl(2.5, 20), at=[(x, y, 0) for x in (-24, 24) for y in (-14, 14)])'
STEPS = [
    ("read the language", "inspect", {"topic": "language"}),
    ("build a plate with four holes", "eval", {"code": PLATE}),
    ("look at it, 256 px, fast", "export", {"path": "a.png", "size": 256, "fast": True}),
    ("change its height", "eval", {"edits": [["60, 40, 5", "60, 40, 8"]]}),
    ("check it", "inspect", {"part": "plate", "lint": True}),
    ("save a STEP file", "export", {"path": "plate.step"}),
    ("start over", "tx", {"action": "reset"}),
    ("build the table scene", "eval", {"code": TABLE}),
    ("table, 256 px, fast", "export", {"path": "t.png", "size": 256, "fast": True, "scene": True}),
    *((f"table, {n} px, path-traced, 32 samples", "export", {"path": "t.png", "size": n, "scene": True}) for n in (256, 512, 1024)),
    ("ask for 1920x1080 and 256 samples", "eval", {"code": "render(size=(1920, 1080), spp=256)"}),
    ("table, that final picture", "export", {"path": "t.png", "scene": True}),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("program"); ap.add_argument("--reps", type=int, default=3); ap.add_argument("--json")
    o = ap.parse_args(); times = {}
    for _ in range(o.reps):
        with tempfile.TemporaryDirectory() as tmp:
            p = subprocess.Popen([os.path.abspath(o.program), "mcp", "--local"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", cwd=tmp)

            def ask(method, params):
                p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n"); p.stdin.flush()
                return json.loads(p.stdout.readline())["result"]

            ask("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "loop", "version": "1"}})
            tools = [t["name"] for t in ask("tools/list", {})["tools"]]
            for what, tool, args in STEPS:
                start = time.perf_counter(); r = ask("tools/call", {"name": tool, "arguments": args})
                times.setdefault((what, tool), []).append((time.perf_counter() - start) * 1000)
                kinds = [c["type"] for c in r["content"]]
                if r["isError"] or ("image" in kinds) != str(args.get("path", "")).endswith(".png"): raise SystemExit(f"{what}: {r['content'][0]}")
            p.stdin.close(); p.wait()
    print("tools:", *tools); rows = [{"step": w, "tool": t, "ms": round(statistics.median(v), 1)} for (w, t), v in times.items()]
    for r in rows: print(f"{r['ms']:10.1f} ms  {r['tool']:8} {r['step']}")
    if o.json: pathlib.Path(o.json).write_text(json.dumps({"reps": o.reps, "tools": tools, "steps": rows}, indent=1) + "\n")


if __name__ == "__main__":
    main()
