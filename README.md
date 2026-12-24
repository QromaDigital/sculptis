# Sculptis

A 3D modelling and rendering engine for AI agents and for scripts, written in [Blood](https://github.com/anomalyco/blood). A short text script goes in; a mesh, a picture or a drawing comes out. It is one Windows program with no other files needed, and it also runs in the browser.

```
units("mm")
plate = box(60, 40, 5, z0=0) | bevel(vertical, 4, segs=6) | cut(cyl(2.5, 20), at=[(x, y, 0) for x in (-24, 24) for y in (-14, 14)])
assert section_loops(plate, 2.5) == 5, "four holes"
```

Download `sculptis.exe` from the [latest release](https://github.com/GamerDubz/sculptis/releases/latest), or build it as shown below. It is 1.1 MB and needs nothing else. Its code is stored packed and unpacked at each start, which takes about 3 ms; some virus scanners distrust programs that do that.

## Use

```
sculptis eval part.pipe --out part.glb --out part.step   build a script and save it
sculptis eval part.pipe --draft --render part.png        a picture at once, without shadows
sculptis eval part.pipe --render part.png                a path-traced picture; --preview for a quicker one
sculptis draw part.pipe --out part.svg                   three-view drawing with sizes
sculptis lint part.pipe                                  thin walls, loose pieces, parts that overlap
sculptis convert a.stl b.glb                             change the format
sculptis inspect part.glb                                size, volume, closed or not
sculptis mcp --local                                     MCP server for AI agents, kept to the current folder
sculptis serve --bind 127.0.0.1:8080                     HTTP server
sculptis doctor                                          checks that everything works on this computer
sculptis ledger session.jsonl                            sums up a recorded session
sculptis spec                                            the language; also: spec more, stdlib, gbnf, compact
```

Writes GLB, glTF, STEP, 3MF, STL, OBJ, PLY, OFF, DXF, SVG, USDA, USDZ, Collada, AMF, X3D, VRML, MagicaVoxel, PNG, GIF and Y4M, and FBX and Blender files if Blender is installed (set `BLENDER_BIN`). Reads all of the mesh formats except STEP and Blender files.

`--dialect compact` takes a shorter language with one command a line; `sculptis spec compact` describes it.

## HTTP server

`POST /v1/eval` takes JSON: `{"code": "a = box(1,1,1)", "format": "glb"}`. There are also `/v1/process`, `/spec` and `/health`. Send `"format": "png"` with `"draft": true` for a quick picture. Scripts cannot read or write files on the server.

The server has no password and no encryption. It listens on this computer only unless `--bind` says otherwise; put a proxy in front of it before opening it to a network.

## In the browser

`web/` holds the engine as WebAssembly (about 800 KB compressed), a small module and a page to try it in:

```js
import { load } from './sculptis.mjs';
const sculptis = await load();
const { ok, bytes } = sculptis.eval({ code: 'a = box(1,1,1)', format: 'glb' });
```

Serve the folder over HTTP to open the page, for example `python -m http.server -d web`.

## Build and test

`bash build.sh` writes `build/sculptis.exe`, and `bash build-web.sh` writes `web/sculptis.wasm`. They need Blood 0.0.21, clang and lld 17 or later and Python; the Windows program also needs the Windows SDK and Visual C++ libraries on `LIB`.

```
bash tests/check.sh                          scripts with known sizes
bash tests/files.sh                          every format, the other commands and the MCP server
python tests/server.py build/sculptis.exe    the HTTP server
node tests/web.mjs                           the web build gives the same answers as the program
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
