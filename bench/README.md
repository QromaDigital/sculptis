# Benchmarks

What was measured, how to repeat it, and what the numbers do not show. All on one computer: Ryzen 5 2600 (6 cores), 16 GB, Windows 11. The raw results are the `results-*.json` files here.

In short:

- **Larger models: a clear win.** About 2.1x as fast as Bob and 1.9x as fast as Sculta, on average.
- **Small parts: close to a tie with Bob.** 13.4 against 14.7 ms, most of it starting the program. Sculta takes 19.4 ms.
- **Program size and memory: also close to Bob.** 1.21 against 1.26 MB. Sculta is 8.5 MB.
- **Blender: 66x on larger models and 206x on small ones if each job starts the program.** With Blender kept open it is about 6x and 12x.
- **Path tracing: measured, but not compared with another renderer.** The figures below are Sculptis alone.

## Against Bob and Sculta

`compare.py`, version 0.1.8 against Bob 1.3.1 and Sculta 0.5.1, median of 25 runs. Each run starts the program, builds one part and saves a GLB.

| Larger model | Parts | Triangles | Sculptis | Bob | Sculta |
|---|---:|---:|---:|---:|---:|
| [dense_spheres](large/dense_spheres.pipe) | 1 | 21,860 | 50.1 ms | 339.3 ms | 75.1 ms |
| [gear_60_teeth](large/gear_60_teeth.pipe) | 1 | 3,082 | 35.0 ms | 45.6 ms | 65.2 ms |
| [golf_ball](large/golf_ball.pipe) | 1 | 38,826 | 110.6 ms | 493.5 ms | 244.6 ms |
| [plate_441_holes](large/plate_441_holes.pipe) | 1 | 58,224 | 170.1 ms | 274.8 ms | 423.6 ms |
| [subdivided](large/subdivided.pipe) | 1 | 3,072 | 13.9 ms | 15.1 ms | 17.7 ms |
| [vents_135](large/vents_135.pipe) | 1 | 2,840 | 20.4 ms | 25.6 ms | 55.8 ms |
| **Average** (geometric) | | | **45.91 ms** | **96.53 ms** | **89.09 ms** |

"Larger" means one solid of 2,840 to 58,224 triangles, not an assembly of many parts. The lead over Bob is uneven: 6.8x and 4.5x where dense round shapes are cut, 1.08x to 1.6x on the other four. The six models were written for this test by the makers of Sculptis.

The small parts are Bob's own set: 32 parts of 28 to 2,558 triangles. 30 are compared; `subdiv_blob` and `subdiv_mug` come out in another shape in Sculta. Triangles and time for each are in [`results-parts.json`](results-parts.json).

```
python bench/compare.py --reps 25 sculptis=build/sculptis.exe bob=bob.exe sculta=sculta.exe
python bench/compare.py --set large --reps 25 sculptis=build/sculptis.exe bob=bob.exe sculta=sculta.exe
```

## Against Blender

`blender.py`, version 0.1.13 against Blender 4.5.18 LTS, median of 5 runs. *Whole* starts the program, builds the model, saves a GLB and quits. *Open* leaves out starting and quitting, for a Blender that is kept running and has its exporter loaded.

| Model | Triangles | Sculptis, whole | Blender, whole | | Sculptis, open | Blender, open | |
|---|---:|---:|---:|---:|---:|---:|---:|
| dense_spheres | 21,860 | 53 ms | 3,501 ms | 66x | 34 ms | 357 ms | 10x |
| gear_60_teeth | 3,082 | 41 ms | 3,148 ms | 76x | 24 ms | 102 ms | 4x |
| golf_ball | 38,826 | 119 ms | 3,534 ms | 30x | 99 ms | 486 ms | 5x |
| plate_441_holes | 58,224 | 182 ms | 4,505 ms | 25x | 159 ms | 1,219 ms | 8x |
| subdivided | 3,072 | 18 ms | 3,122 ms | 176x | 3 ms | 13 ms | 4x |
| vents_135 | 2,840 | 23 ms | 3,071 ms | 132x | 9 ms | 53 ms | 6x |
| hollow_cube | 96 | 14 ms | 3,060 ms | 222x | 1 ms | 17 ms | 17x |
| l_bracket | 414 | 15 ms | 2,989 ms | 200x | 2 ms | 24 ms | 12x |
| crossed_cyls | 184 | 14 ms | 3,070 ms | 224x | 1 ms | 17 ms | 17x |
| flange_plate | 736 | 15 ms | 3,156 ms | 209x | 2 ms | 35 ms | 18x |
| washer | 512 | 14 ms | 3,087 ms | 215x | 2 ms | 16 ms | 8x |
| pegboard | 964 | 16 ms | 3,085 ms | 190x | 3 ms | 25 ms | 8x |
| spool | 704 | 15 ms | 3,195 ms | 220x | 3 ms | 26 ms | 9x |
| torus_link | 2,048 | 18 ms | 3,031 ms | 172x | 3 ms | 29 ms | 10x |
| **Average, six larger** | | **52 ms** | **3,449 ms** | **66x** | **27 ms** | **156 ms** | **6x** |
| **Average, eight small** | | **15 ms** | **3,084 ms** | **206x** | **2 ms** | **23 ms** | **12x** |

Peak memory was 13 against 200 MB on the larger models.

- Most of the gap in *whole* is Blender's start of about 3 seconds. Which column counts depends on the job: one command per model, or one long session.
- Blender does what is fastest for it: `bmesh` shapes, all cutters of a step in one boolean, and the Manifold solver.
- Every model counted is closed in both, with volume, surface area and size within 0.01%. The number of triangles can differ.
- Sculptis's own clock counts whole milliseconds, so the *open* figures for the small parts are rough.
- Blender ran as its official Python module (`bpy`), not as `blender.exe`, whose start may take a different time.
- This is modelling only. It says nothing about Cycles, and Blender does far more than Sculptis.

```
python bench/blender.py sculptis=build/sculptis.exe blender="C:/Program Files/Blender Foundation/Blender 4.5/blender.exe"
```

## Path tracing: glass, see-through and glowing things

`pathtrace.py`, version 0.1.13, 320x240 at 32 samples a pixel, 12 threads, median of 7 runs. The first seven scenes are the same 64 balls (61,440 triangles) in other materials. *Noise* is the distance to a picture with 512 samples, in levels of 0 to 255; *cleaned* is the same after denoising, which is on by default.

| Scene | Time | Against plain | Noise | Cleaned |
|---|---:|---:|---:|---:|
| plain | 582 ms | 1.0x | 3.9 | 3.2 |
| glass | 1,550 ms | 2.7x | 4.1 | 3.5 |
| see-through | 785 ms | 1.3x | 3.5 | 1.9 |
| 1 glowing ball | 700 ms | 1.2x | 5.5 | 2.8 |
| 16 glowing balls | 778 ms | 1.3x | 9.7 | 4.2 |
| 64 glowing balls | 768 ms | 1.3x | 3.3 | 1.4 |
| 16 glowing, 48 glass | 1,524 ms | 2.6x | 7.8 | 3.7 |
| 4 panes | 1,078 ms | 1.9x | 11.7 | 10.4 |
| 16 panes, bounces=12 | 1,511 ms | 2.6x | 57.7 | 56.9 |
| 16 panes, bounces=64 | 3,173 ms | 5.5x | 5.5 | 1.8 |

- **Glowing things are cheap.** With 64 glowing balls, every one of 61,440 triangles is a light, and a picture takes 1.3x as long as with none. A few bright ones among dark things leave more noise, not more time.
- **Glass costs about 2.7x**, mostly because paths may bounce 12 times instead of 6. `alpha=` is cheaper, 1.3x, but does not bend light.
- **Stacked glass needs more bounces.** Each pane takes two. With a limit of 12, what is behind more than 6 panes turns flat grey, and 4 panes already come out too dark in the shadow. Up to 0.1.13 that was the default, as in the table; since then the limit goes up by itself where a picture needs it, at the cost of 1 to 4% more work in the scenes with glass here. With 64, 16 panes come out right and take 5.5x as long as the plain balls.

```
python bench/pathtrace.py build/sculptis.exe
```

There is no comparison with Cycles or another renderer yet, so we make no claim about that.

## The other files

`loop.py` times an agent's session with the MCP server; its results are in [docs/mcp.md](../docs/mcp.md). `chart.py` draws the picture in the README. `guard.py` stops changes that make the program bigger or slower.

## Portable large-mesh benchmark

```sh
node bench/portable.mjs 4 7
node bench/portable.mjs 16 5
```

This measures checked-in WebAssembly geometry reporting and GLB export in a single Node process.
The first argument is the number of 81,920-triangle closed spheres (1–16), the second the number of
timed runs (1–100). One warm-up per format is excluded. The first example has 327,680 triangles;
the second has 1,310,720. Results are JSON with machine and runtime details, startup, output size,
median and tail latency, and cumulative process peak RSS in KiB (includes Node and the engine).
These are not native executable timings or the native guard. Run on an otherwise idle machine
and compare the same settings, version, and hardware. For the enhanced WebGL viewer, its browser
console function `sculptisPerformance()` reports the latest 120 active frame intervals, including
display scheduling, not isolated GPU execution time.
