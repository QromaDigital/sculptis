#!/bin/bash
# files.sh [PROGRAM]: writes a part in each format, reads it back and compares the volume; then the other commands.
cd "$(dirname "$0")"; p="$(realpath "${1:-../build/sculptis.exe}")"; here="$PWD"; d="$(mktemp -d)"; cd "$d"; bad=0
no(){ bad=$((bad+1)); echo "WRONG: $1"; }
has(){ case "$2" in *"$3"*) ;; *) no "$1: want $3, got ${2:0:300}";; esac; }
echo 'units("mm")
a=box(20,20,10)|cut(cyl(4,20))|mat("m",color=(1,0,0))' > a.pipe
for f in glb stl obj 3mf ply off dxf; do v=3501; [ $f = glb ] && v=0.000003501  # a GLB is in metres
  "$p" eval -q --out a.$f a.pipe >/dev/null || no "write $f"
  has "read $f" "$(echo "units(\"mm\")
b=load(\"a.$f\")" | "$p" eval --json - 2>&1)" '"watertight":true,"genus":1,"volume":'$v; done
"$p" draw --out a.svg --callouts --fit H7 a.pipe >/dev/null || no draw; has callout "$(cat a.svg)" 'Ø8 H7'
"$p" eval -q --out a.step a.pipe || no step; has step "$(cat a.step)" MANIFOLD_SOLID_BREP
for f in dxf svg; do "$p" convert a.3mf s.$f --section 0 >/dev/null || no "section $f"
  has "2D $f" "$("$p" convert s.$f t.stl --extrude 10 --json 2>&1)" '"genus":1,"volume":3501'; done
has scale "$("$p" convert a.stl b.stl --from-unit in --to-unit mm --json 2>&1)" '"bbox_max":[254,254,127]'
has script "$("$p" convert a.pipe c.ply --json 2>&1)" '"written":["c.ply"]'
printf 'solid x\n' > bad.ply; "$p" convert bad.ply x.stl >/dev/null 2>&1 && no "bad file accepted"
echo 'a=box(1,1,1)
b=box(1,1,1,at=(0.5,0,0))
c=box(9,0.01,0.01,at=(0,5,0))' > l.pipe
r="$("$p" lint l.pipe 2>&1)"; has lint "$r" 'PART_INTERSECTION a, b'; has lint "$r" 'EXTREME_ASPECT c'
for v in quad front iso; do "$p" render --out $v.png --size 128 --spp 1 --view $v a.pipe >/dev/null || no "view $v"; done
for m in section wire; do "$p" render --out $m.png --size 128 --spp 1 --mode $m a.pipe >/dev/null || no "mode $m"; done
echo 'a=cyl(1,2)|unwrap()' | "$p" eval -q --out u.obj --out u.glb - || no unwrap
python - <<'P' || no "unwrap: coordinates"
import json,struct
vt=[tuple(map(float,l.split()[1:3])) for l in open('u.obj') if l.startswith('vt ')]
assert vt and all(-1e-6<=c<=1+1e-6 for p in vt for c in p)
F=[[int(q.split('/')[1])-1 for q in l.split()[1:]] for l in open('u.obj') if l.startswith('f ')]
area=[sum(vt[f[i]][0]*vt[f[(i+1)%len(f)]][1]-vt[f[(i+1)%len(f)]][0]*vt[f[i]][1] for i in range(len(f))) for f in F]
assert min(area)>0 and .4<sum(area)/2<=1,(min(area),sum(area)/2)
b=open('u.glb','rb').read(); assert 'TEXCOORD_0' in b[20:20+struct.unpack('<I',b[12:16])[0]].decode()
P
# A picture of many loose pieces: what is as long as the part must not be copied for each piece (476 MB when it was).
echo 'a=join([box(3,3,3,at=(x*5,y*5,0))|bevel(all,0.4,segs=2) for x in range(20) for y in range(20)])|unwrap()' > many.pipe
python - "$p" <<'P' || no "memory of a picture of many pieces"
import ctypes, subprocess, sys
r = subprocess.Popen([sys.argv[1], "eval", "-q", "--draft", "--render", "many.png", "--size", "64x64", "many.pipe"]); assert r.wait(60) == 0
class Memory(ctypes.Structure): _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32)] + [(n, ctypes.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "page", "peak_page")]
m = Memory(cb=ctypes.sizeof(Memory)); assert ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(r._handle)), ctypes.byref(m), m.cb)
assert m.peak < 150e6, f"{m.peak / 1e6:.0f} MB"
P
echo 'a=box(1,1,1,at=(5,0,0))|group("desk/top",pivot="base")' | "$p" eval -q --out g.glb - ; has group "$(strings g.glb 2>/dev/null || cat g.glb | tr -d '\0')" '"desk"'
printf 'x,y,z\n0,1,2\n1,3,1\n2,2,2\n' > d.csv; echo '{"r":[1,2,3]}' > d.json; printf '# lib\ndef knob(r) = cyl(r, 1)\n' > lib.pipe
echo 'print(load_csv("d.csv"), load_json("d.json", key="r"))
# include("nothing.pipe")
include("lib.pipe")
a=knob(2)
b=heightfield("d.csv")' | "$p" eval --json - > o.txt 2>&1; has "read csv" "$(cat o.txt)" '[[0, 1, 2], [1, 3, 1], [2, 2, 2]]'; has "read json" "$(cat o.txt)" '[1, 2, 3]'; has include "$(cat o.txt)" '"volume":12.49'; has "heights" "$(cat o.txt)" '"volume":6.8'
has "missing table" "$(echo 'a=load_csv("none.csv")' | "$p" eval - 2>&1)" 'none.csv'
echo 'a=box(1,1,1)|mat("steel",double_sided=true)' | "$p" eval -q --out two.glb -; has "two sided" "$(cat two.glb | tr -d '\0')" '"doubleSided":true'
for t in more stdlib gbnf; do has "spec $t" "$("$p" spec $t)" "@$t"; done
echo 'units("mm")
a=box(20,20,20)|vcolor((1,0,0),faces=top)' > hue.pipe
for x in gltf usda usdz dae amf x3d wrl; do v=8000; [ $x = gltf ] && v=0.000008; "$p" eval -q --out "h.$x" hue.pipe >/dev/null 2>&1; has "read .$x" "$("$p" inspect "h.$x" 2>&1)" "vol=$v "; done
"$p" eval -q --out h.vox hue.pipe >/dev/null 2>&1; has "read .vox" "$("$p" inspect h.vox 2>&1)" 'WT=ok'
for x in glb 3mf; do "$p" eval -q --out "h.$x" hue.pipe >/dev/null 2>&1; "$p" convert "h.$x" h2.ply >/dev/null 2>&1; has "colours in .$x" "$(head -c 400 h2.ply | tr -d '\0')" red; done
# load() keeps the colours and the texture coordinates of a GLB, its own and one with bytes for colours and a broken number.
echo 'a=join(box(1)|vcolor((1,0,0),faces=top)|unwrap(),[box(1,at=(5,0,0))|mat("b",color=(0,1,0))])' | "$p" eval -q --out sheet.glb -
echo 'a=load("sheet.glb")' | "$p" eval -q --out sheet2.glb - || no "load a painted GLB"
python - "$p" <<'P' || no "load: colours and texture coordinates of a GLB"
import json, struct, subprocess, sys
def read(f):
    b = open(f, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); out = []
    def get(k):
        c = j["accessors"][k]; v = j["bufferViews"][c["bufferView"]]; o = 28 + n + v.get("byteOffset", 0) + c.get("byteOffset", 0)
        w = "<" + {"SCALAR": "", "VEC2": "2", "VEC3": "3", "VEC4": "4"}[c["type"]] + {5123: "H", 5125: "I", 5126: "f"}[c["componentType"]]
        return [struct.unpack_from(w, b, o + i * v.get("byteStride", struct.calcsize(w))) for i in range(c["count"])]
    for q in j["meshes"][0]["primitives"]:
        a = q["attributes"]; p, uv, c = get(a["POSITION"]), get(a["TEXCOORD_0"]), get(a["COLOR_0"])
        out += [([round(x, 4) for x in p[i]], [round(x, 4) for x in uv[i]], c[i], q["material"]) for i, in get(q["indices"])]
    return sorted(out)
assert len(read("sheet.glb")) == 72 and read("sheet.glb") == read("sheet2.glb")
data = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0) + struct.pack("<6f", 0, 0, 1, 0, float("nan"), 1) + bytes([255, 0, 0, 255, 0, 255, 0, 255, 0, 0, 255, 255])
views = [{"buffer": 0, "byteOffset": o, "byteLength": n} for o, n in ((0, 36), (36, 24), (60, 12))]
acc = [dict(bufferView=i, count=3, componentType=t, type=k, **m) for i, (t, k, m) in enumerate(((5126, "VEC3", {}), (5126, "VEC2", {}), (5121, "VEC4", {"normalized": True})))]
head = json.dumps({"asset": {"version": "2.0"}, "buffers": [{"byteLength": 72}], "bufferViews": views, "accessors": acc, "scenes": [{"nodes": [0]}], "scene": 0, "nodes": [{"mesh": 0}],
    "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1, "COLOR_0": 2}}]}]}).encode(); head += b" " * (-len(head) % 4)
open("other.glb", "wb").write(struct.pack("<4sIIII", b"glTF", 2, 28 + len(head) + 72, len(head), 0x4E4F534A) + head + struct.pack("<II", 72, 0x004E4942) + data)
subprocess.run([sys.argv[1], "convert", "other.glb", "other2.glb"], check=True, capture_output=True)
got = {tuple(p): (uv, c[:3]) for p, uv, c, _ in read("other2.glb")}
assert got == {(0, 0, 0): ([0, 0], (65535, 0, 0)), (1, 0, 0): ([1, 0], (0, 65535, 0)), (0, 1, 0): ([0, 0], (0, 0, 65535))} or got[(0, 1, 0)][0] == [0, 1] and got[(1, 0, 0)] == ([1, 0], (0, 65535, 0)), got
P
# A part with several materials is several open pieces in a GLB, and one closed part again when read. Pieces that are closed stay apart.
echo 'a=box(2)|cut(cyl(0.5,3))|mat("b",color=(1,0,0),faces=top)|mat("c",color=(0,1,0),faces=bottom)' | "$p" eval -q --out looks.glb -
r="$(echo 'load("looks.glb",parts=true)' | "$p" eval --scene --out looks2.glb - 2>&1)"; has "materials of a GLB: closed" "$r" 'parts=1'; has "materials of a GLB: closed" "$r" 'WT=ok g=1 vol=6.439'
for w in '"name":"b"' '"name":"c"'; do has "materials of a GLB: kept" "$(tr -d '\0' < looks2.glb)" "$w"; done
echo 'a=join(box(1)|vcolor((1,1,0),faces=top),[box(1,at=(3,0,0))|mat("b",color=(1,0,0))])' | "$p" eval -q --out apart.glb -
has "closed pieces of a GLB" "$(echo 'load("apart.glb",parts=true)' | "$p" eval --scene - 2>&1)" 'parts=2'
# The border between two materials stays where it is on a round part, however often it is saved.
echo 'a=sphere(1)|mat("b",color=(1,0,0),faces=top)' | "$p" eval -q --out ball.glb -
for k in 1 2; do echo 'a=load("ball.glb")' > ball.pipe; "$p" eval -q --out ball2.glb ball.pipe; mv ball2.glb ball.glb; done
python - <<'P' || no "materials of a round part"
import json, struct
b = open("ball.glb", "rb").read(); j = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]])
assert sorted(j["accessors"][q["indices"]]["count"] for q in j["meshes"][0]["primitives"]) == [672, 2208]
P
# Translated copies can share normals and indices. Painted copies need their own attributes.
echo 'a=box(2)
b=box(2,at=(4,0,0))
c=box(2,at=(8,0,0))|vcolor((1,0,0),faces=top)|decal_anchor("logo",size=(1,1))
d=box(2,at=(12,0,0))|tangents()' > copies.pipe
"$p" eval -q --scene --out copies.glb copies.pipe || no "export copies"
python - "$p" <<'P' || no "GLB attributes or batch paths"
import json, pathlib, struct, subprocess, sys
assert pathlib.Path("a.stl").read_bytes()[:80].rstrip(b"\x00") == b"sculptis binary stl"
data = pathlib.Path("copies.glb").read_bytes()
length = struct.unpack_from("<I", data, 12)[0]
doc = json.loads(data[20:20+length])
nodes = {n["name"]: n for n in doc["nodes"] if "mesh" in n}
prims = {k: doc["meshes"][n["mesh"]]["primitives"][0] for k,n in nodes.items()}
attrs = {k: v["attributes"] for k,v in prims.items()}
for name, attr in attrs.items():
    count = doc["accessors"][attr["POSITION"]]["count"]
    assert all(doc["accessors"][i]["count"] == count for i in attr.values())
    assert doc["accessors"][prims[name]["indices"]]["type"] == "SCALAR"
assert prims["a"]["indices"] == prims["b"]["indices"]
assert attrs["a"]["NORMAL"] == attrs["b"]["NORMAL"]
assert attrs["a"]["POSITION"] != attrs["b"]["POSITION"]
assert nodes["c"]["extras"]["sculptis"]["decal_anchors"][0]["name"] == "logo"
assert "TANGENT" in attrs["d"] and "TEXCOORD_0" in attrs["d"]
color = doc["accessors"][attrs["c"]["COLOR_0"]]
view = doc["bufferViews"][color["bufferView"]]
offset = 28 + length + view["byteOffset"]
colors = set(struct.iter_unpack("<4H", data[offset:offset+view["byteLength"]]))
assert colors == {(65535,0,0,65535), (65535,65535,65535,65535)}, colors
root = pathlib.Path.cwd()
(root / "out").mkdir()
subprocess.run([sys.argv[1], "eval", "--out-dir", root / "out", "--ext", "3mf", root / "a.pipe"],
               check=True, stdout=subprocess.PIPE, timeout=30)
assert (root / "out" / "a.3mf").read_bytes() == (root / "a.3mf").read_bytes()
P
echo 'load_scene("h.glb")' > ls.pipe; has load_scene "$("$p" eval --json ls.pipe 2>&1)" '"ok":true'
"$p" eval -q --draft --render h.png --size 64x64 hue.pipe >/dev/null 2>&1; has draft "$(head -c 4 h.png | tr -d '\0')" PNG
# An empty vt line keeps its number, also where lines end as on Windows.
v='v -1 -1 0\r\nv 1 -1 0\r\nv 1 1 0\r\nv -1 1 0\r\n'; c='vt 0 0\r\nvt 1 0\r\nvt 1 1\r\nvt 0 1\r\n'
printf "${v}${c}f 1/1 2/2 3/3 4/4\r\n" > 1.obj; printf "${v}vt\r\n${c}f 1/2 2/3 3/4 4/5\r\n" > 2.obj
for i in 1 2; do cp $i.obj uv.obj; "$p" convert uv.obj uv$i.glb >/dev/null 2>&1; done; cmp -s uv1.glb uv2.glb || no "an empty vt line"
# --fast draws a picture, near the traced one and the same with any number of threads.
echo 'a=box(1)|mat("red_plastic")
render(size=(160,120))' > f.pipe
"$p" eval -q --fast --render f1.png f.pipe || no fast; "$p" eval -q --render f3.png f.pipe
sed 's/render(/render(threads=1,/' f.pipe | "$p" eval -q --fast --render f2.png -; cmp -s f1.png f2.png || no "fast: threads change the picture"
has "fast" "$("$p" eval --fast --render f4.png f.pipe)" 'drawn (--fast)'; cmp -s f1.png f3.png && no "fast: the picture is traced"
# A part may come into a film later than its first frame.
echo 'render(size=(16,12),spp=4,fps=10,shutter=1,frames=2)
a = box(4,4,1) - box(8,8,8) if t < 0.05 else box(4,4,1)' > late.pipe
"$p" eval -q --render late.gif late.pipe >/dev/null 2>&1 || no "a part that comes into a film later"
# Frames made side by side are those made one after the other, and a frame that fails stops the film there.
echo 'a = sphere(1) - cyl(0.4, 4)' | "$p" eval -q - --out side.glb
echo 'm = load("side.glb")
s = sum([sin(i) for i in range(0, 40000)])
b = m + box(0.5 + 0.02 * frame, 0.5, 3 + 0 * s)
render(size=(64,48), spp=4, frames=12)' > side.pipe
sed 's/spp=4/spp=4, threads=1/' side.pipe > alone.pipe
"$p" eval -q --render side.y4m side.pipe >/dev/null 2>&1; "$p" eval -q --render alone.y4m alone.pipe >/dev/null 2>&1
[ -s side.y4m ] && cmp -s side.y4m alone.y4m || no "frames of a film made side by side"
(echo 'assert frame != 7, "seven"'; cat side.pipe) > stop.pipe
"$p" eval -q --render stop.y4m stop.pipe > stop.txt 2>&1 && no "a film with a frame that fails"
grep -q "frame 7: .*seven" stop.txt && cmp -s <(head -c "$(wc -c < stop.y4m)" side.y4m) stop.y4m || no "the frames before one that fails"
# A GLB has patterns as pictures, in films too, and how deep one sees into water; read back, a pattern keeps its mean colour.
echo 'crate = box(1,1,1) | rot(0,0,90*t) | mat("wood")
pool = box(2,2,0.5,at=(3,0,0)) | mat("water",color=(0.2,0.6,0.7),depth=0.5)' > look.pipe
"$p" eval -q --scene --out look.glb look.pipe || no "a GLB with patterns"
(echo 'render(frames=4, fps=4)'; cat look.pipe) | "$p" eval -q --scene --out turn.glb - || no "a film with patterns as GLB"
python - <<'P' || no "a GLB with patterns: what is in it"
import json, struct
for name in ("look.glb", "turn.glb"):
    b = open(name, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + n])
    wood, water = g["materials"]; look = wood["pbrMetallicRoughness"]
    assert look["baseColorTexture"]["index"] == 0 and look["baseColorFactor"][:3] == [1, 1, 1], look
    view = g["bufferViews"][g["images"][0]["bufferView"]]; at = 28 + n + view.get("byteOffset", 0)
    assert b[at:at + 4] == b"\x89PNG" and struct.unpack(">II", b[at + 16:at + 24]) == (1024, 1024), view
    deep = water["extensions"]["KHR_materials_volume"]
    assert deep["attenuationDistance"] == 0.5 and abs(deep["thicknessFactor"] - 1 / 3) < 1e-6, deep
    assert len(g.get("animations", [])) == (name == "turn.glb"), name
P
"$p" eval -q --render quad.png --view quad --draft --size 128x128 look.pipe && "$p" eval -q --render iso.png --view iso --draft --size 128x128 look.pipe && ! cmp -s quad.png iso.png || no "four views in one picture"
# A web page holds the model, and the picture made with it; a name cannot end its script.
echo 'units("mm")
a=box(20,20,20)|vcolor((1,0,0),faces=top)' | "$p" eval -q --out page.html --render page.png --fast --size 64x64 - || no "web page"
python - "$p" <<'P' || no "web page: what is in it"
import base64, hashlib, json, re, zlib
s = open("page.html", encoding="utf-8").read()
saved = json.loads(re.search(r'<script type="application/json" id="saved">(.*?)</script>', s, re.S)[1])
glb = zlib.decompress(base64.b64decode(saved["model"]), -15)
assert glb[:4] == b"glTF" and saved["parts"]["a"] == {"faces": 6, "watertight": True}, saved["parts"]
assert base64.b64decode(saved["picture"].split(",")[1]) == open("page.png", "rb").read()
assert saved["hints"]["unit"] == "mm" and saved["hints"]["metres"] == 0.001 and "http-equiv" in s
for tag in ("script", "style"):  # the page's policy allows just these two
    text = re.search(f"<{tag}>(.*?)</{tag}>", s, re.S)[1].encode()
    assert base64.b64encode(hashlib.sha256(text).digest()).decode() in s, tag
P
# Loose pieces that overlap become one solid; copies can have a group; and brushed metal its own centre.
echo 'a=join(box(1),[box(1,at=(0.5,0,0)),box(1,at=(0,0.5,0))])' | "$p" eval -q --out loose.stl -
has "load union" "$(echo 'a=load("loose.stl",union=true)' | "$p" eval --json - 2>&1)" '"watertight":true,"volume":2,'
echo 'a=box(4)|mat("a",color=(1,0,0))
b=box(4,at=(9,0,0))|mat("b",color=(0,0,1))' | "$p" eval -q --scene --out hues.vox -
echo 'a=load("hues.vox",union=true)' | "$p" eval -q --out hues.glb - || no "load union: a file with colours"
python - <<'P' || no "load union: colours"
import json, struct
b = open("hues.glb", "rb").read(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); found = {}
for q in j["meshes"][0]["primitives"]:
    def get(k, f, w): c = j["accessors"][q["attributes"][k]]; v = j["bufferViews"][c["bufferView"]]; o = 28 + n + v.get("byteOffset", 0) + c.get("byteOffset", 0); return [struct.unpack_from("<" + f, b, o + i * v.get("byteStride", w)) for i in range(c["count"])]
    p = get("POSITION", "3f", 12); mid = (min(x[0] for x in p) + max(x[0] for x in p)) / 2
    for x, c in zip(p, get("COLOR_0", "4H", 8)): found.setdefault(x[0] > mid, set()).add(tuple(k > 32767 for k in c[:3]))
assert found == {False: {(True, False, False)}, True: {(False, False, True)}}, found
P
echo 'p=box(1)
q=inst(p,at=[(2,0,0),(4,0,0)],group="row/left")' | "$p" eval -q --scene --out row.glb -
for o in '' ',origin=(3,0,0)'; do echo "a=cyl(1,0.2)|tangents(\"radial\"$o)" | "$p" eval -q --out "spin${#o}.glb" -; done
python - <<'P' || no "a group for copies, or the centre of tangents"
import json, struct
def glb(f): b = open(f, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; return json.loads(b[20:20 + n]), b[28 + n:]
g = glb("row.glb")[0]["nodes"]; at = {n["name"]: n for n in g}
assert [g[i]["name"] for i in at["left"]["children"]] == ["p_0", "p_1"] and [g[i]["name"] for i in at["row"]["children"]] == ["left"], g
for f, mid in (("spin0.glb", 0), ("spin15.glb", 3)):
    j, b = glb(f); a = j["meshes"][0]["primitives"][0]["attributes"]; assert "extras" not in j["nodes"][0], j["nodes"]
    def get(k, n): c = j["accessors"][a[k]]; v = j["bufferViews"][c["bufferView"]]; o = v.get("byteOffset", 0) + c.get("byteOffset", 0); w = v.get("byteStride", 4 * n); return [struct.unpack_from(f"<{n}f", b, o + i * w) for i in range(c["count"])]
    m = j["nodes"][0].get("translation", [0, 0, 0])
    for p, n, t in zip(get("POSITION", 3), get("NORMAL", 3), get("TANGENT", 4)):
        x, z = p[0] + m[0] - mid, p[2] + m[2]
        if abs(n[1]) > 0.99 and x * x + z * z > 0.01: assert abs(x * t[0] + z * t[2]) < 0.02 * (x * x + z * z) ** 0.5, (f, p, t)
P
# What a script may read.
mkdir in; cp loose.stl in/; echo 'a=load("in/loose.stl")' > in.pipe; echo 'a=load("in/../loose.stl")' > up.pipe
"$p" eval -q in.pipe --fs-root in || no "--fs-root: a file in it"
for s in "up.pipe --fs-root in" "in.pipe --no-fs" "in.pipe --fs-root nowhere"; do "$p" eval -q $s >/dev/null 2>&1 && no "$s"; done
echo 'a=box(1)' | "$p" eval -q --no-fs --out nofs.stl - || no "--no-fs: writing"
# --fs-root holds for what is written too: nothing outside, by whatever path, and nothing outside is changed.
for f in in/x.glb "$PWD/in/x.step" in/x.png; do "$p" eval -q in.pipe --fs-root in --size 32 --draft --out "$f" && [ -s "$f" ] || no "--fs-root: write $f"; done
mkdir in2; echo keep > kept.stl
for f in x.glb x.step in/../x.stl in2/x.stl x.png x.y4m x.html kept.stl "$PWD/x.obj"; do "$p" eval -q in.pipe --fs-root in --size 32 --draft --out "$f" >/dev/null 2>&1 && no "--fs-root: wrote $f"; done
ls x.* in2/* >/dev/null 2>&1 && no "--fs-root: files left outside"; [ "$(cat kept.stl)" = keep ] || no "--fs-root: changed a file outside"
"$p" eval -q in.pipe --fs-root in --size 32 --draft --render in/p.png --out in/p.html && grep -q 'data:image/png' in/p.html || no "--fs-root: a page with its picture"
# Options of the command line that stand for a statement or change the lint, a picture or an STL.
has chord-tol "$(echo 'a=cyl(1,2)' | "$p" eval --json --chord-tol 0.0001 - 2>&1)" '"volume":6.28'
echo 'a=box(1)
b=box(1,at=(1.05,0,0))
c=box(1,at=(9,0,0))' > near.pipe
r="$("$p" eval near.pipe --contact-tolerance 0.1 2>&1)"; has contact "$r" 'GRAZING_GAP a, b'; case "$r" in *DISJOINT*) no "contact: apart";; esac
has disjoint "$("$p" eval near.pipe --report-disjoint 2>&1)" 'DISJOINT a, c'
for v in "" "--view front"; do "$p" eval -q --draft --size 128x128 --mode scale $v --render "ruled${#v}.png" near.pipe || no "mode scale $v"; done; cmp -s ruled0.png ruled12.png && no "mode scale: one view"
"$p" eval -q --ascii --out text.stl a.pipe; has "text STL" "$(head -c 5 text.stl)" solid; has "read a text STL" "$("$p" inspect text.stl 2>&1)" 'g=1 vol=3501 '
# convert: parts stay apart, or become one; a picture; units in both.
"$p" eval -q --scene --out near.3mf near.pipe
has "convert keeps parts" "$("$p" convert near.3mf -o k.glb,k.stl 2>&1)" parts=3
has "convert --merge" "$("$p" convert near.3mf k.glb --merge 2>&1)" parts=1
for m in "" --merge; do has "convert from in to mm $m" "$("$p" convert loose.stl k.stl $m --from in --to mm --json 2>&1)" '"bbox_max":[25.4,25.4,12.7]'; done
"$p" convert loose.stl k.png --size 64 --draft >/dev/null 2>&1; has "convert to a picture" "$(head -c 4 k.png | tr -d '\0')" PNG
printf 'new a box 2 2 2\nsub a cyl 0.5 4\n' > s.txt; has compact "$("$p" eval --json --dialect compact s.txt 2>&1)" '"genus":1'
r="$(printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize"}' '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
 '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
 '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"eval","arguments":{"code":"w = 2\na = box(w,1,1)"}}}' \
 '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"eval","arguments":{"code":"b = nothing(1)"}}}' \
 '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"eval","arguments":{"code":"c = box(w,w,w)"}}}' \
 '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"tx","arguments":{"action":"undo"}}}' \
 '{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"export","arguments":{"path":"m.png","size":64}}}' \
 '{"jsonrpc":"2.0","id":8,"method":"tools/call","params":{"name":"export","arguments":{"path":"../m.stl"}}}' \
 '{"jsonrpc":"2.0","id":9,"method":"tools/call","params":{"name":"eval","arguments":{"code":"z = load(\"../x.stl\")"}}}' | "$p" mcp --local 2>&1)"
line(){ echo "$r" | grep "\"id\":$1,"; }
[ "$(echo "$r" | wc -l)" = 9 ] || no "mcp: $(echo "$r" | wc -l) answers"
echo "$r" | python -c "import sys,json;[json.loads(l) for l in sys.stdin]" || no "mcp: not JSON"
has mcp3 "$(line 3)" '\"volume\":2'; has mcp4 "$(line 4)" '"isError":true'; has mcp5 "$(line 5)" '\"volume\":8'; has mcp7 "$(line 7)" image/png
has mcp8 "$(line 8)" outside; has mcp9 "$(line 9)" outside
python - "$p" <<'P' || no "mcp: files that change, a named colour, or 3mf: bad numbers"
import json, os, subprocess, sys, zipfile
exe = sys.argv[1]
def stl(w): subprocess.run([exe, "eval", "-q", "--out", "turn.stl", "-"], input=f"a = box({w},1,1)\n".encode(), check=True, timeout=30)
def put(path, s):
    with open(path, "w") as f: f.write(s)
m = subprocess.Popen([exe, "mcp", "--local"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
def call(name, **a):
    m.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}}) + "\n").encode()); m.stdin.flush()
    return json.loads(json.loads(m.stdout.readline())["result"]["content"][0]["text"])["parts"]
try:
    stl(1); put("turn.pipe", "def knob(w) = box(w,1,1)\n")
    assert call("eval", code='q = box(1,1,1)\ninclude("turn.pipe")\nb = load("turn.stl")\nc = knob(2)')["b"]["volume"] == 1
    stl(5); put("turn.pipe", "def knob(w) = box(w,3,1)\n")
    now = call("inspect"); assert (now["b"]["volume"], now["c"]["volume"]) == (5, 6), now
    # Edits change the script that is there; one that does not fit changes nothing.
    call_ = lambda name, **a: (m.stdin.write((json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}}) + "\n").encode()), m.stdin.flush(), json.loads(m.stdout.readline())["result"])[2]
    now = call("eval", edits=[["c = knob(2)", "c = knob(4)"], ["q = box(1,1,1)", "q = box(1,1,2)"]])
    assert (now["q"]["volume"], now["b"]["volume"], now["c"]["volume"]) == (2, 5, 12), now
    now = call("eval", edits=["knob(4)", "knob(5)"], code="d = box(1,1,3)"); assert (now["c"]["volume"], now["d"]["volume"]) == (15, 3), now
    for bad, why in (([["zzz", "y"]], "not in the script"), ([["box", "cyl"]], "2 times"), ([["a"]], "not [old, new]"), ("a", "is a list"), ([["knob(5)", "knob("]], "error")):
        r = call_("eval", edits=bad); assert r["isError"] and why in r["content"][0]["text"], (bad, r)
    now = call("inspect"); assert (now["c"]["volume"], now["d"]["volume"]) == (15, 3), now
    call_("tx", action="undo"); now = call("inspect"); assert now["c"]["volume"] == 12 and "d" not in now, now
    r = call_("inspect", topic="gear, text3d")["content"][0]["text"]; assert "gear(teeth" in r and "text3d(" in r and "sheet(" not in r, r
    # inspect only reads: it writes no file, and part is a name, not code.
    for bad, why in ((dict(path="peek.stl"), "writes no files"), (dict(out=["peek.stl"]), "writes no files"), (dict(paths=["peek.png"]), "writes no files"), (dict(topic="language", path="peek.stl"), "writes no files"), (dict(part="c)\nextra = box(1,1,1"), "must be a name"), (dict(part="2c"), "must be a name")):
        r = call_("inspect", **bad); assert r["isError"] and why in r["content"][0]["text"], (bad, r)
    assert not os.path.exists("peek.stl") and not os.path.exists("peek.png")
    now = call("inspect", part="c"); assert now["c"]["volume"] == 12 and "extra" not in now, now
    r = call_("export", path="quick.png", size=64, fast=True); assert not r["isError"] and r["content"][1]["type"] == "image", r
finally: m.kill()
subprocess.run([exe, "eval", "-q", "--out", "named.gltf", "-"], input=b'a = box(1,1,1) | mat("m", color=(1,0,0))\n', check=True, timeout=30)
with open("named.gltf") as f: assert json.load(f)["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"] == [1, 0, 0, 1]
for n in ("", "4294967296", "9" * 30):
    vs = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in ((0,0,0), (1,0,0), (0,1,0), (0,0,1)))
    ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in ((0,2,1), (0,1,3), (1,2,3), (n,3,2)))
    with zipfile.ZipFile("bad.3mf", "w") as z: z.writestr("3D/3dmodel.model", f'<model unit="millimeter"><resources><object id="1" type="model"><mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
    r = subprocess.run([exe, "inspect", "--json", "bad.3mf"], capture_output=True, timeout=30)
    assert r.returncode == 1 and b"missing vertex" in r.stdout + r.stderr, (n, r)
r = subprocess.run([exe, "eval", "-q", "--out", "no/such/a.step", "-"], input=b"a = box(1,1,1)\n", capture_output=True, timeout=30)
assert r.returncode == 1 and b"no/such/a.step" in r.stderr, r
for n, code in ((900, 0), (3000, 1)):  # a chain that is too long is an error, not a crash
    r = subprocess.run([exe, "eval", "-q", "-"], input=("a = box(1,1,1)" + " | move(1,0,0)" * n).encode(), capture_output=True, timeout=30)
    assert r.returncode == code, (n, r)
P
python "$here/render.py" "$p" || no "MCP during a long picture, or glass"
echo "files: $bad wrong"; echo "$d"; exit $((bad>0))
