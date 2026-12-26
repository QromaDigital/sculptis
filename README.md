# Sculptis

A 3D modelling and rendering engine for AI agents and for scripts, written in [Blood](https://github.com/anomalyco/blood). A short text script goes in; a mesh, a picture or a drawing comes out. It is one Windows program with no other files needed, and it also runs in the browser.

![A walnut table with a blue vase, a copper bowl and a brass lamp, rendered by Sculptis](docs/table.png)

The whole scene is [13 lines of text](examples/table.pipe). A smaller example, a plate with rounded corners and four holes, checked as it is built:

```
units("mm")
plate = box(60, 40, 5, z0=0) | bevel(vertical, 4, segs=6) | cut(cyl(2.5, 20), at=[(x, y, 0) for x in (-24, 24) for y in (-14, 14)])
assert section_loops(plate, 2.5) == 5, "four holes"
```

Download `sculptis.exe` from the [latest release](https://github.com/QromaDigital/sculptis/releases/latest), or build it as shown below. The Windows program is about 1.5 MB and unpacks its code when it starts.

## Status

Sculptis is young and still being worked on. Version 0.1.7 is the latest release. The script language may still change between versions.

New in 0.1.7: nothing but the number. It is 0.1.6 again, because the npm package of 0.1.6 held an unfinished build of the Windows program.

New in 0.1.6:

- Less memory: 5 to 40% in the jobs we checked.
- STEP files go to disk as they are written.
- `--fast` draws pictures and films the way a game does, with shadows and glass but no path tracing.
- `--out scene.html` writes the model as one web page that opens anywhere: it turns, plays animations and saves the GLB.
- Path-traced films take 20 to 40% less time in our tests, because several frames are made at once where that helps. Single pictures are also faster, large models most.
- Less noise in path-traced pictures of fur, hair and patterns.
- GLB files are in metres, whatever unit the script uses, as the format asks. Before, a part in millimetres came out a thousand times too large in other programs. Load an older file with `scale(0.001)` where that matters.
- Cleaner meshes: even triangles on flat faces, and many cuts, bevels and offsets that left a part open now close.
- Lists can be sliced (`L[1:3]`), and in `a if c else b | op` the `| op` belongs to `b` alone.
- An agent can send the MCP server just its changes to a script (`edits`) instead of the script again.
- Bevels, and plates with hundreds of holes, take longer than before: about 15 to 30% in our tests. That is the cost of the cleaner meshes.
- Embossing, 2D shapes, loading assemblies, unwrapping and reducing meshes are 10 to 35% faster. Drawings are about 15% slower, and exports, MCP sessions and lint 5 to 10%.

New in 0.1.5: every run starts about 15 ms sooner than in 0.1.4.

New in 0.1.4:

- Faster cuts, mesh reduction, 2D shapes and clearance checks on large models, and faster exports. See [Speed](#speed).
- An MCP server that remembers earlier steps, so an agent does not rebuild the whole model on every turn.
- A benchmark suite that also checks that the output stays the same.

Found a problem? [Open an issue](https://github.com/QromaDigital/sculptis/issues) with the script that shows it.

## Size and performance

![Larger models in ms: Sculptis 76.9, Bob 97.0, Sculta 94.2; Small parts in ms: Sculptis 17.9, Bob 15.8, Sculta 20.3; Start-up in ms: Sculptis 13.7, Bob 11.3, Sculta 12.2; Program size in MB: Sculptis 1.47, Bob 1.42, Sculta 8.52; Memory, larger models in MB: Sculptis 23.1, Bob 15.6, Sculta 21.8; Memory, small parts in MB: Sculptis 8.20, Bob 4.99, Sculta 6.33](docs/compare.svg)

Version 0.1.6 against [Bob](https://github.com/Bndrwe/bob) 1.3.1 and [Sculta](https://github.com/wrong-nebula/sculta) 0.5.1, making the same models from the same scripts on 26 December 2026. Bob is a little quicker on small parts and uses the least memory.

### Same models

A model counts only if all three programs made the same shape: closed, with the volume, surface area and size within 0.01% of each other. This is measured from the saved files. Two of Bob's 32 benchmark parts are left out because Sculta smooths them differently, and round shapes stay within the number of sides Sculta allows. The number of triangles on flat faces can still differ a little.

### How it was measured

On a Ryzen 5 2600 with 16 GB of memory and Windows 11, in normal use. Times are the median of 12 runs, with the programs taking turns in random order; averages are geometric means. The small parts are Bob's own benchmark set. The larger models were written for this test, so treat them as six examples and not as a verdict.

Every number is in [`bench/`](bench), and `python bench/chart.py` draws the picture from them. To run it yourself on Windows:

```
python bench/compare.py sculptis=build/sculptis.exe bob=bob.exe sculta=sculta.exe
python bench/compare.py --set large --reps 12 sculptis=build/sculptis.exe bob=bob.exe sculta=sculta.exe
```

## Use

```
sculptis eval part.pipe --out part.glb --out part.step   build a script and save it
sculptis eval part.pipe --draft --render part.png        a picture at once, without shadows
sculptis eval part.pipe --fast --render part.png         drawn like a game, with shadows and glass
sculptis eval part.pipe --render part.png                a path-traced picture; --preview for a quicker one
sculptis eval part.pipe --scene --out part.html          a web page with a 3D view, to send to someone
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

![An aluminium flange with a bore and six bolt holes](docs/flange.png)

That is [`examples/flange.pipe`](examples/flange.pipe): `sculptis eval examples/flange.pipe --render flange.png --out flange.step`

By default, `--out` saves the last part. Add `--scene` to save all visible parts. GLB preserves vertex colours, materials on individual faces, tangents and decal anchors. See `sculptis spec more` for the script commands.

To build several scripts in one process, create the output folder first. Each job prints one JSON report. A failed job leaves later jobs free to run.

```
sculptis eval --scene --out-dir models --ext glb --ext 3mf plate.pipe bracket.pipe
sculptis eval --out-dir models --variant "width=20" --variant "width=30" bracket.pipe
```

The second command requires a top-level `width` assignment in `bracket.pipe` and writes `bracket_0.glb` and `bracket_1.glb`. Use `--set width=20` to override a value for a single run.

Writes GLB, glTF, STEP, 3MF, STL, OBJ, PLY, OFF, DXF, SVG, USDA, USDZ, Collada, AMF, X3D, VRML, MagicaVoxel, HTML, PNG, GIF and Y4M, and FBX and Blender files if Blender is installed (set `BLENDER_BIN`). Reads all of the mesh formats except STEP, HTML and Blender files. X3D and VRML coordinates are interpreted as metres and converted to millimetres on import.

`--dialect compact` takes a shorter language with one command a line; `sculptis spec compact` describes it.

## HTTP server

`POST /v1/eval` takes JSON: `{"code": "a = box(1,1,1)", "format": "glb"}`. There are also `/v1/process`, `/spec` and `/health`. Send `"format": "png"` with `"draft": true` or `"fast": true` for a quick picture. Scripts cannot read or write files on the server.

The server has no password and no encryption. It listens on this computer only unless `--bind` says otherwise; put a proxy in front of it before opening it to a network.

## In the browser

`web/` holds the engine as WebAssembly (about 920 KB compressed), a small module and a page to try it in:

```js
import { load } from './sculptis.mjs';
const sculptis = await load();
const { ok, bytes } = sculptis.eval({ code: 'a = box(1,1,1)', format: 'glb' });
```

Serve the folder over HTTP to open the page, for example `python -m http.server -d web`.

## In a Blood project

The modelling code in `src/` is a Blood package. Blood 0.0.21 can add it straight from this repository:

```
blood pkg add github:QromaDigital/sculptis --branch main --path src --name sculptis --caps=Scheduler --allow-ffi
```

Then call it, for example `sculptis.mesh.make_box(2.0, 3.0, 4.0).volume()`. Reading and writing files is part of the program and is not set up for other projects.

## Speed

Time to run each job from start to finish, in milliseconds: release 0.1.3, release 0.1.5 and the code for 0.1.6 before the update to match Bob 1.3.1. That update made the clearance job about a third slower, because of its bevels, and the two pictures 10 to 15% faster; the others stayed within about 5%.

| Job | 0.1.3 | 0.1.5 | Before that update | Faster than 0.1.3 |
|---|---:|---:|---:|---:|
| Emboss a badge on a dome of 81,920 triangles | 3966 | 59 | 42 | 94x |
| Load a 250-part GLB assembly | 6224 | 94 | 72 | 87x |
| 2D grille with 120 holes, offset and extruded | 3284 | 70 | 44 | 75x |
| Unwrap 1,600 bevelled tiles | 3163 | 128 | 115 | 27x |
| Six moving-part clearance checks | 1552 | 81 | 81 | 19x |
| Decimate 81,920 triangles to 5% | 999 | 405 | 351 | 2.8x |
| Export five formats and read four back | 568 | 248 | 269 | 2.1x |
| MCP session of 81 messages | 1171 | 581 | 618 | 1.9x |
| Hollow cup and smooth joins | 392 | 251 | 247 | 1.6x |
| Lint 64 brackets | 222 | 151 | 159 | 1.4x |
| Draft picture, 512 px | 64 | 49 | 52 | 1.2x |
| Three-view drawing of a perforated plate | 114 | 81 | 94 | 1.2x |
| Path-traced picture, 256 px, 16 samples | 315 | 289 | 290 | 1.1x |

Each figure is the median of 7 runs on a Ryzen 5 2600 with Windows 11, with the versions taking turns. The biggest gains are in jobs that were slow in 0.1.3, so other scripts may gain less. The grille and the decimated ball come out with slightly different triangles than in 0.1.3, with the same volume. The other results match, apart from tiny rounding differences in the smooth joins and the unwrapped tiles.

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
- `--draft` shows glass as solid and leaves out the floor. `--fast` leaves out motion blur, lens blur, snow and rain.
- The web page from `--out scene.html` shows plain materials and painted colours, not picture textures or patterns.
- The web build runs on one thread, so path-traced pictures are slow there; use `draft`.
- The engine is Blood; `tools/` holds a little C for start-up, memory, sockets and the browser.
- `tools/hot.txt` lists the functions that ordinary runs use, which are kept together; `python tools/hot.py SCRIPT...` renews it.
- `grep -rn "shortcut:" src tools` lists every known limit.

## Licence

MIT, see `LICENSE`. Credits and further notices are in `CREDITS.md`.
