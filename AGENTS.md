# Sculptis for agents

Sculptis turns a short text script into a 3D model, a picture or a drawing. The first part is for agents that make models with it. The second is for agents that change this repository.

## Making models

Get `sculptis.exe` from the [latest release](https://github.com/QromaDigital/sculptis/releases/latest) (Windows, a processor with AVX2). Then:

1. Run `sculptis spec` once. It prints the whole language on one screen. More: `sculptis spec materials`, `scene`, `anim`, `rig`, `shapes`, `cli`, `more`.
2. Write a script to a `.pipe` file. Put facts that must hold in it as `assert`, such as `assert section_loops(plate, 2.5) == 5, "four holes"`.
3. Run `sculptis eval part.pipe` and read the report:
   - `WT=ok`: the part is closed. Anything else needs fixing before you save it.
   - `g`: holes through the part, shown if there are any. Compare it with what was asked for.
   - `vol` and `bbox`: check the size, in the script's units.
   - Warnings name the part they are about.
4. Look at it: `sculptis eval part.pipe -q --draft --render look.png` is quickest. `--fast` draws shadows and glass too; `--preview` is a small path-traced one. `--view quad` puts front, right and top with rulers, and a view at an angle, in one picture.
5. Save it: `sculptis eval part.pipe -q --out part.glb --out part.step`. Only the last part is saved; add `--scene` for all of them. `--out part.html` is a web page to show the user.

A failed script or `assert` exits with 1 and names the line.

What often goes wrong:

- Units are metres unless the script says `units("mm")`. Z is up. Angles are in degrees, but `sin` and `cos` take radians.
- Shapes are centred on the origin: `cyl(1, 2)` goes from z -1 to 1. Use `z0=0` to stand it on the ground.
- A cutter must pass right through, or it leaves a skin.
- Solids that only touch along an edge are not closed. Let them overlap.
- Streaks around small holes in a picture come from the default edge rounding. Add `round=0` to `mat(...)`.

As an MCP server, `sculptis mcp --local` (or `npx -y sculptis@latest mcp --local` if you have Node.js) has four tools: `eval`, `inspect`, `tx` and `export`. Start with `inspect` and `topic=language`. `--local` keeps files to the current folder.

[`examples/`](examples) has two complete scripts.

## Changing this repository

The engine is written in [Blood](https://github.com/anomalyco/blood). `tools/` holds a little C and Python for start-up, packing and the browser.

| Where | What |
|---|---|
| `src/lang.blood`, `src/compact.blood` | the script language and its compact form |
| `src/shapes.blood`, `src/sketch.blood`, `src/flat.blood` | shapes and 2D outlines |
| `src/csg.blood`, `src/ops.blood`, `src/blend.blood` | cuts and joins, bevels, smooth blends |
| `src/mesh.blood`, `src/decimate.blood`, `src/unwrap.blood` | meshes, reducing them, texture coordinates |
| `src/render.blood`, `src/draw.blood`, `src/draft.blood` | path-traced pictures, drawn ones (`--fast`) and quick drafts |
| `src/export.blood`, `src/files.blood`, `src/formats.blood`, `src/forms.blood` | reading and writing files |
| `src/sheet.blood`, `tools/viewer.html` | the web page of `--out f.html`; after a change to the viewer run `python tools/viewer.py` |
| `src/cli.blood`, `src/mcp.blood`, `src/web.blood` | command line, MCP and HTTP |
| `app/` | where the program and the browser build start |
| `tests/cases.sh` | scripts with known answers; add a case here for every fix |
| `tests/render.py` | progress, `ping` and cancelling during a long MCP picture, and stacked glass; `tests/files.sh` runs it |
| `bench/` | timing against other engines |
| `benchmarks/` | timing against an earlier version, and whether the results stayed the same |

### Build and test

Building needs Blood 0.0.21, clang and lld 17 or later, Python, and the Windows SDK and Visual C++ libraries on `LIB`. Run these in Git Bash from the repository's root:

```
QUICK=1 bash build.sh                        a faster build while you work; a failed check names its spot
bash build.sh                                the real program, build/sculptis.exe
bash build-web.sh                            web/sculptis.wasm
bash tests/check.sh                          scripts with known sizes
bash tests/files.sh                          every format, the other commands and MCP
python tests/server.py build/sculptis.exe    the HTTP server
node tests/web.mjs                           the web build answers like the program
python bench/guard.py                        not bigger, slower or hungrier than the best build so far
git config core.hooksPath .githooks          once per clone: runs that check before each push
```

All four tests must pass on the real build, not only on a `QUICK` one. `tests/web.mjs` compares the two builds, so rebuild both after a change to the engine. The portable Node host and optional browser viewer also have dependency-free tests: `node tests/host.mjs`, `node tests/discovery.mjs`, `node tests/skill.mjs`, `node tests/viewer.mjs`, `node tests/glb.mjs`, `node tests/lods.mjs` and `python tests/python_sdk.py`. They use the checked-in WASM and do not replace the real-build checks.

### Rules

- Without Blood you cannot build. Say so, and do not claim that a change works.
- Exported parts must stay closed, and their volumes must not change unless that is the point of the change.
- A change to the language also changes the text of `sculptis spec`. Keep it short: agents read all of it. It is packed: `python tools/texts.py 6 > spec.txt` takes it out, `python tools/texts.py 6 spec.txt` puts it back.
- Mark a known limit with a `shortcut:` comment that says what is missing. `grep -rn "shortcut:" src tools` lists them.
- `web/sculptis.wasm` is built. Do not edit it by hand, and commit it together with the source it came from.
- `build/` is not committed.
- Time a speed change with `python bench/compare.py old=OLD.exe new=build/sculptis.exe`, before and after, with nothing else running. It leaves out models whose shape changed.
- Keep it small and fast. Use what is already here before adding code, add nothing that is not needed now, and leave no unused code behind. Do not copy large values in loops that run often.
- If `bench/guard.py` stops a change, make the change cheaper. Do not raise `bench/limits.json`, run `--accept` or push with `--no-verify` unless the user agrees to the cost.
- Keep `CREDITS.md`. Sculptis builds on other projects, and Bob's licence notice must stay.
