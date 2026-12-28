---
name: sculptis
description: Build, render, animate, check and export 3D models and CAD parts with Sculptis. Use for dimensioned solids, printable meshes, product scenes, assemblies, technical drawings and reference-based visual refinement.
---

# Sculptis

Use the bundled MCP server in the project folder (or run `npx -y sculptis@latest mcp --local` with Node.js). Read `inspect(topic="language")` first; ask for a specific language topic or operation when needed. Without MCP, use `sculptis spec` and `sculptis eval` from the CLI.

- `eval` adds code to the current script; send `edits: [[old, new]]` to replace exact text instead of appending a second script. A failed eval leaves the previous scene intact.
- `inspect` reports geometry. Use `lint: true` where supported and inspect named parts.
- `tx` checkpoints, rolls back, undoes or resets the scene. Checkpoint before a major edit.
- `export` saves one or more outputs; `scene: true` includes all visible parts. Otherwise only the last part is saved unless you name one.

Scripts default to metres, Z up, and degrees (trigonometry takes radians). Use `units("mm")` for CAD. Shapes are centred; `z0=0` places the base on the ground. Cutters must pass through; solids must overlap rather than merely meet at an edge.

## Model and verify

1. Record the user's dimensions, tolerances, part count and reference views before modelling. Parameterize the main dimensions; use small scripts, procedural repeats and built-in shapes.
2. Start with a blockout. Render a small draft and check the silhouette/proportions before adding details or high segment counts.
3. Compare front, right, top and isometric views against the target. With MCP, export PNGs at `size: 256, fast: true` using these `view` values. With the CLI use `sculptis eval model.pipe --draft --view quad --render review.png` where supported. Otherwise append `render(view="front")` (or right, top, iso) temporarily and render each view. Inspect the images; if you cannot see them, say so. Note specific differences in dimensions, silhouette, features, material or lighting; make the smallest script edit that fixes the differences, and render the affected views again. Stop when the agreed tolerances and visual goals hold, or report remaining differences. Do not claim pixel-identical results from one angle.
4. Assert required dimensions, clearances and section counts in the script. Check every intended solid is watertight, has the expected components, volume and bounding box, and no unexpected warnings. Re-run these checks after edits, not just at the end.
5. Export the requested files only after the checks. GLB is in metres; STEP uses faceted planar geometry, not analytic curves; choose STL/3MF for printing, SVG for a three-view drawing, HTML for interactive sharing. Use `inspect --json` on readable exported meshes if the CLI supports it. Save the script with the model and describe any limitations rather than silently changing tolerances.

For game assets, the portable `export` tool accepts `part: "rock", path: "rock.glb", lods: 4, ratio: 0.5` for progressively lighter copies of one closed mesh. Inspect actual triangle counts, volumes and warnings before shipping. On Windows use the portable CLI (`--wasm`) for this workflow, not the native MCP server.

## Small recipes

CAD: rounded plate with four holes; check size and topology before exporting STEP/3MF.

```pipe
units("mm")
plate = box(60,40,5,z0=0) | bevel(vertical,4,segs=6) | cut(cyl(2.5,20),at=[(x,y,0) for x in (-24,24) for y in (-14,14)])
assert section_loops(plate,2.5) == 5, "four holes"
assert size_x(plate) == 60 and size_y(plate) == 40 and size_z(plate) == 5, "60x40x5 mm"
```

Product render: adjust materials, lights and camera only after the shape is right. Export PNG with fast mode off for a final photoreal render. Use lower resolution for quick previews. Stacked glass needs no setting; set `render(bounces=64)` only if it turns grey (0.1.13 and older). Path-traced MCP renders report progress to clients that ask for it, but some clients still give up after 60 seconds: keep MCP renders to about 1024 px and 64 samples, and use the CLI for larger ones.

```pipe
body = cyl(0.04,0.12,z0=0) | mat("ceramic",color=(0.12,0.25,0.3))
light("area",at=(-1,-2,2),look=(0,0,0.06),power=50,size=0.5)
camera((0.35,-0.5,0.3),(0,0,0.06),fov=35)
```

Animation: read the anim topic; begin with a few frames, then increase to the desired duration and frame rate. Check the first, intermediate and last poses before the final export. GLB captures transform animation, not arbitrary topology changes.

```pipe
render(frames=4,fps=4)
part = box(0.06,0.04,0.03,z0=0) | rot(0,0,90*t) | mat("brass")
```
