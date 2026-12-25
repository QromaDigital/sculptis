# Sculptis

A 3D modelling and rendering engine for AI agents and for scripts, written in [Blood](https://github.com/anomalyco/blood). A short text script goes in; a mesh, a picture or a drawing comes out. It is one Windows program with no other files needed, and it also runs in the browser.

```
units("mm")
plate = box(60, 40, 5, z0=0) | bevel(vertical, 4, segs=6) | cut(cyl(2.5, 20), at=[(x, y, 0) for x in (-24, 24) for y in (-14, 14)])
assert section_loops(plate, 2.5) == 5, "four holes"
```

Download `sculptis.exe` from the [latest release](https://github.com/GamerDubz/sculptis/releases/latest), or build it as shown below. The Windows program is about 1.1 MB. It unpacks frequently used code at startup and the rest on demand.

## Use

```
sculptis eval part.pipe --out part.glb --out part.step   build a script and save it
sculptis eval part.pipe --draft --render part.png        a picture at once, without shadows
sculptis eval part.pipe --render part.png                a path-traced picture; --preview for a quicker one
sculptis draw part.pipe --out part.svg                   three-view drawing with sizes
sculptis lint part.pipe                                  thin walls, loose pieces, parts that overlap
sculptis convert a.stl b.glb                             change the format
sculptis inspect --json part.glb                         dimensions, volume and mesh checks per part
sculptis mcp --local                                     MCP server for AI agents, kept to the current folder
sculptis serve --bind 127.0.0.1:8080                     HTTP server
sculptis doctor                                          checks that everything works on this computer
sculptis ledger session.jsonl                            sums up a recorded session
sculptis spec                                            the language; also: spec more, stdlib, gbnf, compact
```

By default, `--out` saves the last part. Add `--scene` to save all visible parts. GLB preserves vertex colours, materials on individual faces, tangents and decal anchors. See `sculptis spec more` for the script commands.

To build several scripts in one process, create the output folder first. Each job prints one JSON report. A failed job leaves later jobs free to run.

```
sculptis eval --scene --out-dir models --ext glb --ext 3mf plate.pipe bracket.pipe
sculptis eval --out-dir models --variant "width=20" --variant "width=30" bracket.pipe
```

The second command requires a top-level `width` assignment in `bracket.pipe` and writes `bracket_0.glb` and `bracket_1.glb`. Use `--set width=20` to override a value for a single run.

Writes GLB, glTF, STEP, 3MF, STL, OBJ, PLY, OFF, DXF, SVG, USDA, USDZ, Collada, AMF, X3D, VRML, MagicaVoxel, PNG, GIF and Y4M, and FBX and Blender files if Blender is installed (set `BLENDER_BIN`). Reads all of the mesh formats except STEP and Blender files. X3D and VRML coordinates are interpreted as metres and converted to millimetres on import.

`--dialect compact` takes a shorter language with one command a line; `sculptis spec compact` describes it.

## HTTP server

`POST /v1/eval` takes JSON: `{"code": "a = box(1,1,1)", "format": "glb"}`. There are also `/v1/process`, `/spec` and `/health`. Send `"format": "png"` with `"draft": true` for a quick picture. Scripts cannot read or write files on the server.

The server has no password and no encryption. It listens on this computer only unless `--bind` says otherwise; put a proxy in front of it before opening it to a network.

## In the browser

`web/` holds the engine as WebAssembly (about 930 KB compressed), a small module and a page to try it in:

```js
import { load } from './sculptis.mjs';
const sculptis = await load();
const { ok, bytes } = sculptis.eval({ code: 'a = box(1,1,1)', format: 'glb' });
```

Serve the folder over HTTP to open the page, for example `python -m http.server -d web`.

## In a Blood project

The modelling code in `src/` is a Blood package. Blood 0.0.21 can add it straight from this repository:

```
blood pkg add github:GamerDubz/sculptis --branch main --path src --name sculptis --caps=Scheduler --allow-ffi
```

Then call it, for example `sculptis.mesh.make_box(2.0, 3.0, 4.0).volume()`. Reading and writing files is part of the program and is not set up for other projects.

## Speed

Time to run each job from start to finish, in milliseconds. This compares release 0.1.3 with 0.1.4.

| Job | 0.1.3 | 0.1.4 | Faster |
|---|---:|---:|---:|
| Load a 250-part GLB assembly | 7634 | 128 | 60x |
| 2D grille with 120 holes, offset and extruded | 4573 | 98 | 47x |
| Emboss a badge on a dome of 81,920 triangles | 4305 | 94 | 46x |
| Unwrap 1,600 bevelled tiles | 3628 | 180 | 20x |
| Six moving-part clearance checks | 1826 | 115 | 16x |
| Export five formats and read four back | 714 | 285 | 2.5x |
| Decimate 81,920 triangles to 5% | 1280 | 615 | 2.1x |
| MCP session of 81 messages | 1360 | 721 | 1.9x |
| Lint 64 brackets | 261 | 194 | 1.3x |
| Hollow cup and smooth joins | 440 | 332 | 1.3x |
| Three-view drawing of a perforated plate | 138 | 118 | 1.2x |
| Path-traced picture, 256 px, 16 samples | 377 | 350 | 1.1x |
| Draft picture, 512 px | 75 | 71 | 1.1x |

Each figure is the median of 7 runs on a Ryzen 5 2600 with Windows 11, with the two versions taking turns. The biggest gains are in jobs that were slow in 0.1.3, so other scripts may gain less. The grille and the decimated ball come out with slightly different triangles than in 0.1.3, with the same volume. The other results match, apart from tiny rounding differences in the smooth joins and the unwrapped tiles.

## Build and test

`bash build.sh` writes `build/sculptis.exe`, and `bash build-web.sh` writes `web/sculptis.wasm`. They need Blood 0.0.21, clang and lld 17 or later and Python; the Windows program also needs the Windows SDK and Visual C++ libraries on `LIB`.

```
bash tests/check.sh                          scripts with known sizes
bash tests/files.sh                          every format, the other commands and the MCP server
python tests/server.py build/sculptis.exe    the HTTP server
node tests/web.mjs                           the web build gives the same answers as the program
python benchmarks/bench.py --verify benchmarks/baseline.json    the timings, against saved ones from 0.1.3
```

## Good to know

- The program needs a processor with AVX2 (most since 2013).
- STEP files hold round walls as flat facets.
- Reading a GLB gives one part, without its textures or animation; `load_scene` keeps the parts apart.
- `--draft` shows glass as solid and leaves out the floor.
- The web build runs on one thread, so path-traced pictures are slow there; use `draft`.
- The engine is Blood; `tools/` holds a little C for start-up, memory, sockets and the browser.
- `tools/hot.txt` lists the functions that ordinary runs use, which are unpacked first; `python tools/hot.py SCRIPT...` renews it.
- `grep -rn "shortcut:" src tools` lists every known limit.

## Licence

MIT, see `LICENSE`. Credits and further notices are in `CREDITS.md`.
