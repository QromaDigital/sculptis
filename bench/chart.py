"""chart.py: draws docs/compare.svg, the picture in the README, from results-parts.json and results-large.json."""
import json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
small, large = (json.loads((HERE / f"results-{n}.json").read_text()) for n in ("parts", "large"))
S, L = small["total"], large["total"]
NAMES = {"sculptis": "Sculptis", "bob": "Bob", "sculta": "Sculta"}
SAME = len(small["parts"]) - len(small["left_out"]), len(large["parts"]) - len(large["left_out"])
MB = {e: S[e]["program_bytes"] / 1e6 for e in NAMES}
GROUPS = [
    ("Larger models", "ms", {e: L[e]["ms"] for e in NAMES}),
    ("Small parts", "ms", {e: S[e]["ms"] for e in NAMES}),
    ("Start-up", "ms", {e: S[e]["start_ms"] for e in NAMES}),
    ("Program size", "MB", MB),
    ("Memory, larger models", "MB", {e: L[e]["peak_mb"] for e in NAMES}),
    ("Memory, small parts", "MB", {e: S[e]["peak_mb"] for e in NAMES}),
]


def number(x):
    return f"{x:.0f}" if x >= 100 else f"{x:.1f}" if x >= 10 else f"{x:.2f}"


def quickest(name):
    return sum(min(NAMES, key=lambda e: r[e]["ms"]) == name for n, r in large["parts"].items() if n not in large["left_out"])


closed = S["sculptis"]["closed"] + L["sculptis"]["closed"], len(small["parts"]) + len(large["parts"])
TILES = [
    (f"{MB['sculptis']:.2f} MB", "one file,", "nothing to install"),
    (f"{L['bob']['ms'] / L['sculptis']['ms']:.1f}x", "as fast as Bob", "on larger models"),
    (f"{L['sculta']['ms'] / L['sculptis']['ms']:.1f}x", "as fast as Sculta", "on larger models"),
    (f"{closed[0]} / {closed[1]}", "models come out", "as closed solids"),
]
W, PAD, COL, GAP = 960, 40, 264, 44
out = []
text = lambda x, y, s, c, more="": out.append(f'<text x="{x:.1f}" y="{y:.1f}" class="{c}"{more}>{s}</text>')
for i, (big, a, b) in enumerate(TILES):
    x = PAD + i * 224
    text(x, 76, big, "big"); text(x, 102, a, "soft"); text(x, 121, b, "soft")
out.append(f'<path d="M{PAD} 148H{W - PAD}" class="rule"/>')
for i, (title, unit, values) in enumerate(GROUPS):
    x, y = PAD + i % 3 * (COL + GAP), 184 + i // 3 * 142
    text(x, y, f'{title} <tspan class="soft">{unit}</tspan>', "title")
    room = COL - 62 - 50; most = max(values.values())
    for k, (e, v) in enumerate(values.items()):
        t = y + 16 + k * 30; w = max(v / most * room, 5); mine = " mine" if e == "sculptis" else ""
        text(x, t + 14, NAMES[e], "name" + mine)
        out.append(f'<path d="M{x + 62} {t}h{w - 4:.1f}a4 4 0 0 1 4 4v10a4 4 0 0 1 -4 4h{4 - w:.1f}z" class="bar{mine}"/>')
        text(x + 62 + w + 7, t + 14, number(v), "value" + mine)
H = 184 + 2 * 142 + 38
text(PAD, H - 40, f"Shorter bars are better. Each run starts the program, builds a model and saves a GLB: {SAME[0]} small parts and {SAME[1]} larger models.", "foot")
text(PAD, H - 21, "Averages are geometric means of median times. Sculptis (the version after 0.1.5), Bob 1.3.1 and Sculta 0.5.1 on Windows 11, Ryzen 5 2600.", "foot")
alt = "; ".join(f"{t} in {u}: " + ", ".join(f"{NAMES[e]} {number(v)}" for e, v in vs.items()) for t, u, vs in GROUPS)
(HERE.parent / "docs" / "compare.svg").write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{alt}">
<style>
text {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; fill: #191919 }}
.big {{ font-size: 38px; font-weight: 650 }} .title {{ font-size: 15px; font-weight: 600 }}
.soft {{ font-size: 14px; font-weight: 400; fill: #666 }} .foot {{ font-size: 12.5px; fill: #666 }}
.name, .value {{ font-size: 13.5px; fill: #666 }} .name.mine, .value.mine {{ fill: #191919; font-weight: 650 }}
.card {{ fill: #fff; stroke: #e7e7e7 }} .rule {{ stroke: #e7e7e7 }} .bar {{ fill: #c2c2c2 }} .bar.mine {{ fill: #257de0 }}
@media (prefers-color-scheme: dark) {{
text, .name.mine, .value.mine {{ fill: #efefef }} .soft, .foot, .name, .value {{ fill: #9c9c9c }}
.card {{ fill: #191919; stroke: #303030 }} .rule {{ stroke: #303030 }} .bar {{ fill: #575757 }} .bar.mine {{ fill: #338ced }}
}}
</style>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="10" class="card"/>
''' + "\n".join(out) + "\n</svg>\n", encoding="utf-8", newline="\n")
print(alt)
