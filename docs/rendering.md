# Materials and rendering: what it does and does not do

## Materials

A material is one call, `mat(...)`. There is no node graph. It has:

- **Presets**, 23 of them, such as `walnut`, `marble`, `brass`, `glass`, `leather` and `skin`. A colour word tints them: `red_plastic`.
- **Values** for a material of your own: colour, metallic, roughness, transmission, refraction, clearcoat, sheen, glow, alpha, light under the surface, brushed metal, wear and dirt.
- **Patterns** made by formula: checker, noise, marble, wood, gradient, brick, voronoi, wave, stripes, alpine, windows and ripple, with two colours, a scale and bumps.
- **Pictures** for colour, roughness, bumps and, for OBJ files with texture coordinates, normals.

Different faces of a part can have different materials: `mat("gold", faces=top)`.

What you cannot do, and can in Blender: feed one pattern into another, mix two materials by a mask, use a pattern to drive any value you like, or write a shader. A look that needs that has to be painted into pictures elsewhere and loaded, or finished in Blender from the GLB.

Saved in a GLB, patterns such as wood, brick and marble become pictures, so other programs show them. Bumps stay behind, and so do patterns that glow or cover only some faces.

`sculptis spec materials` has every option.

## Pictures

All rendering is on the processor, on all its cores. There is no GPU code: no OptiX, no Vulkan or DirectX ray tracing, no WebGPU. In the browser and in the Node.js version it runs on one thread, so path-traced pictures are slow there.

| | What it is | Shadows | Glass |
|---|---|---|---|
| default | path tracing with denoising | yes | yes |
| `--fast` | drawn like a game | yes | yes |
| `--draft` | drawn, quickest | no | looks solid |

GPU path tracing could be built, but nobody is working on it. It would be a second renderer that has to match the first. Agents mostly look at small pictures, and a 256-pixel one takes 50 to 300 ms already.

Two things to know:

- **Several layers of glass** need no setting. Light may bounce 12 times in a scene with glass, and what is seen through more glass than that allows gets enough for the way there and back, up to 64. So 16 panes come out as with `render(bounces=64)`, and take as long as they need. For more panes, ask for more. `bounces=N` is a hard limit: with `bounces=12`, all behind more than 6 panes turns flat grey.
- **Large final pictures** take time: 1920x1080 with 256 samples took 51 seconds on a six-core Ryzen 5 2600.

Measured times for glass, see-through and glowing materials are in [bench/README.md](../bench/README.md#path-tracing-glass-see-through-and-glowing-things).
