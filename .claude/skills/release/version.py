"""version.py            shows the version in every place that holds it; exits with 1 if they differ
version.py 0.2.0      writes that version to all of them"""
import pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parents[3]
PLACES = {".codex-plugin/plugin.json": r'("version": ")([^"]+)(")', ".claude-plugin/plugin.json": r'("version": ")([^"]+)(")',
          "package.json": r'("version": ")([^"]+)(")', "src/cli.blood": r'(pub const VERSION: str = ")([^"]+)(")',
          "src/package.blood": r'(\bversion: ")([^"]+)(")', "README.md": r'(Version )(\d+\.\d+\.\d+)( is the latest release)'}
new = sys.argv[1] if len(sys.argv) > 1 else None
if new and not re.fullmatch(r"\d+\.\d+\.\d+", new): sys.exit(f"not a version: {new}")
texts = {f: (ROOT / f).read_bytes().decode() for f in PLACES}
for f, p in PLACES.items():
    if len(re.findall(p, texts[f])) != 1: sys.exit(f"{f}: expected the version exactly once; nothing was changed")
if new:
    for f, p in PLACES.items():
        texts[f] = re.sub(p, lambda m: m[1] + new + m[3], texts[f]); (ROOT / f).write_bytes(texts[f].encode())
found = {f: re.search(p, texts[f])[2] for f, p in PLACES.items()}
for f, v in found.items(): print(f"{v}  {f}")
v = found["package.json"]
if len(set(found.values())) > 1: sys.exit("the versions differ")
if f"New in {v}:" not in texts["README.md"]: sys.exit(f'README.md has no "New in {v}:" yet')
