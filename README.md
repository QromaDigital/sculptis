![Sculptis. 3D modelling from code.](docs/sculptis-banner.svg)

# Sculptis

[![BloodPkg](https://bloodpkg.org/badge/qromadigital/sculptis.svg)](https://bloodpkg.org/pkg/qromadigital/sculptis/)

A 3D modelling and rendering engine for AI agents and for scripts, written in [Blood](https://github.com/anomalyco/blood). A short text script goes in; a mesh, a picture or a drawing comes out. It is one Windows program with no other files needed. The same engine runs in the browser and, through WebAssembly, on other systems with Node.js.

![A walnut table with a blue vase, a copper bowl and a brass lamp, rendered by Sculptis](docs/table.png)

The whole scene is [13 lines of text](examples/table.pipe). A smaller example, a plate with rounded corners and four holes, checked as it is built:

```
units("mm")
plate = box(60, 40, 5, z0=0) | bevel(vertical, 4, segs=6) | cut(cyl(2.5, 20), at=[(x, y, 0) for x in (-24, 24) for y in (-14, 14)])
assert section_loops(plate, 2.5) == 5, "four holes"
```

Download `sculptis.exe` from the [latest release](https://github.com/QromaDigital/sculptis/releases/latest), or build it as shown below. The Windows program is about 1.2 MB and unpacks its code when it starts.

## Status

Sculptis is young and still being worked on. Version 0.1.15 is the latest release. The script language may still change between versions.

New in 0.1.15:

- On Windows, the MCP tool `inspect` only reads, as documented. Before, it wrote a file if the call named one, and its `part` could carry extra script code. If you let agents call `inspect` without asking you, update.
- `--lods 4` writes a part as several files, each with fewer triangles, for games. It needs the portable version (`--wasm`); its MCP tool `export` takes `lods` too.
- The browser viewer adjusts its picture size while the model moves, to keep the movement smooth.

New in 0.1.14:

- Sculptis from npm also runs on Linux and macOS, with the four MCP tools. It uses the WebAssembly engine there, on one processor core and without some features of the Windows program.
- `sculptis view part.pipe` opens a live view of a script or GLB in the browser (npm version).
- On Windows, long path-traced pictures over MCP report progress, answer `ping` and can be cancelled.
- Stacked glass no longer turns grey behind more than six panes.
- `load()` reads a GLB part with several materials as one closed part, and saved GLB files keep the border between two materials or colours on round parts in the right place.
- There is a skill for agents, and plugins for Claude Code and Codex.

New in 0.1.13: `load()` and `convert` keep the colours painted on faces and the texture coordinates of GLB and glTF files, also when parts are joined. Pictures used as textures are still left out.

New in 0.1.12:

- `map_surface()` bends a 3D part, such as a knurl, vents or raised text, onto a round or curved surface.
- `fillet2d()` takes a radius of its own for each corner, `load(..., union=true)` joins the loose pieces of a file into one solid, `inst(..., group=)` groups the copies it makes, and `tangents(origin=)` sets the centre of a spun-metal shine.
- `--fs-root DIR` keeps a script's files, read and written, inside one folder. `--no-fs` lets it read none.
- `--chord-tol` sets how smooth round parts are, `--contact-tolerance` how near parts nearly touch, `--report-disjoint` also lists parts that are apart, and `--mode scale` puts rulers on a picture.
- `convert` writes pictures, joins all parts with `--merge`, and writes STL as text with `--ascii`.
- With all of that, the program is slightly smaller than 0.1.11 and as fast.

New in 0.1.11: this page says how to connect the [MCP server](#mcp-server-for-ai-agents) to Claude and other agents. The program is the same as before.

New in 0.1.10: nothing but the number for users. The repository now has the build, test and release steps we use with Claude Code, in `.claude/`.

New in 0.1.9:

- Patterns such as wood, brick and marble are saved in GLB files and web pages as pictures. Before, other programs showed one flat colour. Bumps stay behind, and so do patterns that glow or cover only some faces.
- Water and coloured glass with `depth=` keep their depth in GLB files, for viewers that support `KHR_materials_volume`.
- `hull(points)` wraps a solid around points, for rocks, crystals and low-poly shapes.
- A warning when a bevel or a rounding is wider than the part has room for, and when a `loft` section crosses itself.
- `--view quad` now has rulers on the front, right and top views, next to a view at an angle.

New in 0.1.8:

- Faster than 0.1.7 on small parts, on larger models and in all 13 jobs under [Speed](#speed).
- A smaller program, 1.2 MB instead of 1.5 MB, that needs about 40% less memory.
- Every benchmark part now builds faster than in Bob 1.3.1 and Sculta 0.5.1. See [Size and performance](#size-and-performance).
- In the browser, models take about 16% less time and pictures about 4% less in our tests.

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

![Larger models in ms: Sculptis 45.9, Bob 96.5, Sculta 89.1; Small parts in ms: Sculptis 13.4, Bob 14.7, Sculta 19.4; Start-up in ms: Sculptis 9.63, Bob 10.6, Sculta 11.7; Program size in MB: Sculptis 1.21, Bob 1.26, Sculta 8.52; Memory, larger models in MB: Sculptis 13.1, Bob 15.5, Sculta 21.7; Memory, small parts in MB: Sculptis 4.90, Bob 4.98, Sculta 6.33](docs/compare.svg)

Version 0.1.8 against [Bob](https://github.com/Bndrwe/bob) 1.3.1 and [Sculta](https://github.com/wrong-nebula/sculta) 0.5.1, making the same models from the same scripts on 27 December 2026. Sculptis was the quickest on every part they all made the same. On small parts its lead over Bob is about 9% in time and 2% in memory.

### Same models

A model counts only if all three programs made the same shape: closed, with the volume, surface area and size within 0.01% of each other. This is measured from the saved files. Two of Bob's 32 benchmark parts are left out because Sculta smooths them differently, and round shapes stay within the number of sides Sculta allows. The number of triangles on flat faces can still differ a little.

### How it was measured

On a Ryzen 5 2600 with 16 GB of memory and Windows 11, in normal use. Times are the median of 25 runs, with the programs taking turns in random order; averages are geometric means. The small parts are Bob's own benchmark set. The larger models were written for this test, so treat them as six examples and not as a verdict.

Every number is in [`bench/`](bench/README.md), with the triangles of each model, and `python bench/chart.py` draws the picture from them. To run it yourself on Windows:

```
python bench/compare.py --reps 25 sculptis=build/sculptis.exe bob=bob.exe sculta=sculta.exe
python bench/compare.py --set large --reps 25 sculptis=build/sculptis.exe bob=bob.exe sculta=sculta.exe
```

### Against Blender

Building the same 14 models and saving a GLB, Sculptis 0.1.13 was 66 times as fast as Blender 4.5 on six larger models and 206 times on eight small ones. Most of that is Blender's start of about 3 seconds. With Blender kept open, it was about 6 and 12 times. This is modelling only, and Blender can do far more. [How it was measured](bench/README.md#against-blender)

## Use

```
sculptis eval part.pipe --out part.glb --out part.step   build a script and save it
sculptis eval part.pipe --draft --render part.png        a picture at once, without shadows
sculptis eval part.pipe --fast --render part.png         drawn like a game, with shadows and glass
sculptis eval part.pipe --view quad --render part.png    front, right and top with rulers, and a view at an angle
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

### Portable command line

On Linux and macOS, or to try the portable host on Windows, use Node.js 18 or later:

```
node bin/sculptis.mjs --wasm eval examples/flange.pipe --out flange.glb
node bin/sculptis.mjs --wasm mcp --local
```

From npm, 0.1.14 and later run it as `npx -y sculptis@latest`. Windows x64 still defaults to the native program; `--wasm` selects the portable host. The portable host supports modelling, drawings, renders, common mesh exports, conversions, inspection and the four MCP tools. It replays the current script instead of caching its geometry prefix as the native server does. File assets must be supplied explicitly with `--asset FILE` (or `assets` in MCP). Native-only features such as film rendering, the quad view and full craftsmanship lint are not available; run `sculptis --wasm --help` for the supported options.

#### Game-ready detail levels (portable host)

Generate several progressively lighter versions of one closed, named part using the engine's existing decimator:

```
node bin/sculptis.mjs --wasm eval --part rock --lods 4 --ratio 0.5 --json --out rock.glb rock.pipe
```

This writes `rock.lod0.glb` through `rock.lod3.glb` and reports each level's actual triangle count, volume and warnings. Each is reduced from the original rather than from the last approximation. The host rejects levels that cease to be lighter or alter the number of connected components, genus or closedness. Decimation can still change shape and volume, so check the report and inspect the lowest levels before shipping. Use a pipe script and a single named part; this is not an animation or morph-target LOD exporter. The portable MCP `export` tool accepts the same options (`part`, `path`, `lods`, `ratio`) without changing its persistent scene.

Portable outputs are staged beside their destination before replacement. A failed evaluation or staging writes no new destination files; during the final replacement each file is atomic, not the whole batch. This does not change the native executable's export behaviour.

#### Python automation

The standard-library-only Python client in `python/sculptis.py` runs the portable CLI from a checkout. Set `PYTHONPATH` to the checkout's `python/` directory, or add it to your Python import path:

```python
from sculptis import Sculptis

s = Sculptis()
report = s.eval("rock=icosphere(1,subdiv=4)", part="rock",
                outputs=["rock.glb"], lods=4)
print(report["lods"])
print(s.inspect("rock.lod0.glb")["parts"])
s.convert("rock.lod0.glb", "rock.stl")
```

A caller can also pass a command list, e.g. `Sculptis(["node", "/path/to/bin/sculptis.mjs"])`. It raises a subprocess exception on a failed job. No Python bindings or external 3D packages are needed. A separate process is used per call; this is not a persistent MCP session.

## MCP server for AI agents

With the MCP server, an agent such as Claude can build, check and save models by itself. The npm command needs [Node.js](https://nodejs.org). On Windows x64 it uses the native program. On other systems it uses the same engine as WebAssembly, from the first version after 0.1.13. In Claude Code, run this in your project's folder:

```
claude mcp add sculptis "--" npx -y sculptis@latest mcp --local
```

For other agents, add this to their MCP settings:

```json
{
  "mcpServers": {
    "sculptis": { "command": "npx", "args": ["-y", "sculptis@latest", "mcp", "--local"] }
  }
}
```

To use a `sculptis.exe` you downloaded or built, put its full path in place of `npx -y sculptis@latest`. `--local` keeps files to the folder the agent starts it in.

The server has four tools: `eval` builds and edits, `inspect` reports and explains the language, `tx` goes back, and `export` writes files and shows the agent its pictures. [docs/mcp.md](docs/mcp.md) says what an agent sends first, how long each step takes and what to do about long renders.

### Skills and plugins

The [Sculptis skill](skills/sculptis/SKILL.md) includes tested CAD, product render and animation recipes, with a draft-and-review loop for comparing reference views and asserting geometry before export. It is bundled with the four MCP tools in the Codex and Claude Code marketplaces. In Codex, run `codex plugin marketplace add QromaDigital/sculptis` then `codex plugin add sculptis@sculptis`. In Claude Code, run `claude plugin marketplace add QromaDigital/sculptis` then `claude plugin install sculptis@sculptis`. The plugin uses the released npm package; on Linux and macOS that is 0.1.14 or later.

The portable MCP server also accepts structured queries through **inspect** (no extra tools):

```json
{"query":"operations","search":"map_surface"}
{"query":"scene","part":"plate","fields":["volume","bbox_min","bbox_max"]}
```

The operation catalogue is derived from the shipped language documentation, not a second interpreter registry. It lists signatures, documented parameter constraints and defaults. Scene properties come from the engine's own geometry report.

## HTTP server

`POST /v1/eval` takes JSON: `{"code": "a = box(1,1,1)", "format": "glb"}`. There are also `/v1/process`, `/spec` and `/health`. Send `"format": "png"` with `"draft": true` or `"fast": true` for a quick picture. Scripts cannot read or write files on the server.

The server has no password and no encryption. It listens on this computer only unless `--bind` says otherwise; put a proxy in front of it before opening it to a network.

## In the browser

`web/` holds the engine as WebAssembly (about 990 KB compressed), a small module and a page to try it in:

```js
import { load } from './sculptis.mjs';
const sculptis = await load();
const { ok, bytes } = sculptis.eval({ code: 'a = box(1,1,1)', format: 'glb' });
```

Serve the folder over HTTP to open the page, for example `python -m http.server -d web`. The editor's optional 3D inspection and live modes update the existing viewer as you work, keeping the last good model if a script fails.

Open a live view of a script or a self-contained GLB from the command line:

```
node bin/sculptis.mjs view examples/flange.pipe
node bin/sculptis.mjs view model.glb
node bin/sculptis.mjs --wasm eval examples/flange.pipe --interactive --out flange.html
```

The local viewer adds two-point measurements, section planes, exploded display of static assemblies and a tour through parts. It automatically tunes rendering resolution between 50% and 100% during motion using measured frame intervals, and restores full resolution at rest, with specular anti-aliasing. The full geometry is retained; this does not generate viewer mesh proxies. In the browser console, `sculptisPerformance()` reports the most recent 120 active frame intervals (p50, p95, p99 in milliseconds) and motion scale. Direct GLB viewing retains the original embedded PNG/JPEG base colour and normal maps (TEXCOORD_0), and saves the original GLB without remeshing. This is a viewing path, not texture preservation in the Blood `load()` or `convert` commands. Compressed meshes, sparse accessors and external textures are not supported. The live server listens only on loopback; the enhanced exported HTML is self-contained. These additions do not alter the packed native binary or the WebAssembly engine.

## In a Blood project

The modelling code in `src/` is a Blood package. Blood 0.0.21 can add it straight from this repository:

```
blood pkg add github:QromaDigital/sculptis --branch main --path src --name sculptis --caps=Scheduler --allow-ffi
```

Then call it, for example `sculptis.mesh.make_box(2.0, 3.0, 4.0).volume()`. Reading and writing files is part of the program and is not set up for other projects.

## Speed

Time to run each job from start to finish, in milliseconds.

| Job | 0.1.3 | 0.1.7 | 0.1.8 | Faster than 0.1.3 |
|---|---:|---:|---:|---:|
| Emboss a badge on a dome of 81,920 triangles | 3976 | 40 | 34 | 116x |
| Load a 250-part GLB assembly | 6284 | 67 | 63 | 99x |
| 2D grille with 120 holes, offset and extruded | 3231 | 40 | 35 | 93x |
| Unwrap 1,600 bevelled tiles | 3126 | 111 | 107 | 29x |
| Six moving-part clearance checks | 1562 | 104 | 91 | 17x |
| Decimate 81,920 triangles to 5% | 976 | 327 | 314 | 3.1x |
| Export five formats and read four back | 505 | 217 | 211 | 2.4x |
| MCP session of 81 messages | 1156 | 604 | 523 | 2.2x |
| Hollow cup and smooth joins | 371 | 249 | 225 | 1.7x |
| Lint 64 brackets | 226 | 159 | 148 | 1.5x |
| Draft picture, 512 px | 59 | 49 | 45 | 1.3x |
| Three-view drawing of a perforated plate | 109 | 90 | 88 | 1.2x |
| Path-traced picture, 256 px, 16 samples | 308 | 259 | 254 | 1.2x |

Each figure is the median of 12 runs, or 3 for 0.1.3, on a Ryzen 5 2600 with Windows 11, with the versions taking turns. All 13 jobs give the same results in 0.1.8 as in 0.1.7. The biggest gains are in jobs that were slow in 0.1.3, so other scripts may gain less.

For a repeatable portable large-mesh benchmark, run `node bench/portable.mjs 4 7` (327,680 triangles, seven timed runs). It reports startup, p50/p95/p99 time, output bytes and process peak RSS. See [bench/README.md](bench/README.md#portable-large-mesh-benchmark).

## Build and test

`bash build.sh` writes `build/sculptis.exe`, and `bash build-web.sh` writes `web/sculptis.wasm`. They need Blood 0.0.21, clang and lld 17 or later and Python; the Windows program also needs the Windows SDK and Visual C++ libraries on `LIB`.

```
bash tests/check.sh                          scripts with known sizes
bash tests/files.sh                          every format, the other commands and the MCP server
python tests/server.py build/sculptis.exe    the HTTP server
node tests/web.mjs                           the web build gives the same answers as the program
node tests/host.mjs                          portable CLI and MCP
node tests/discovery.mjs                     documented operations and geometry queries
node tests/skill.mjs                         agent recipes and review views
node tests/viewer.mjs                        inspection controls and live viewer
node tests/glb.mjs                           direct GLB image preservation
node tests/lods.mjs                          LOD exports and safe output staging
python tests/python_sdk.py                   Python client through the real CLI
python benchmarks/bench.py --verify benchmarks/baseline.json    the timings, against saved ones from 0.1.3
```

## Good to know

- Rendering uses the processor only, not the graphics card. Materials are presets, values, patterns and pictures, without a node graph. [Materials and rendering](docs/rendering.md) has the limits.
- Stacked glass needs no setting: the bounce limit rises on its own, up to 64. In 0.1.13 and older, more than 6 panes turn grey without `render(bounces=64)`. Glowing things cost little. [Measured times](bench/README.md#path-tracing-glass-see-through-and-glowing-things)
- A path-traced picture over MCP reports progress, answers `ping` and can be cancelled ([how](docs/mcp.md#long-renders)); 0.1.13 and older just block. A 1920x1080 picture with 256 samples took 51 seconds.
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
