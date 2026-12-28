# The MCP server

How an agent works with Sculptis: what the tools are, what it sends first, and how long each answer takes. To connect it, see the [README](../README.md#mcp-server-for-ai-agents).

## Four tools

| Tool | What it does | Main arguments |
|---|---|---|
| `eval` | Adds code to the scene. If the code fails, nothing changes. `edits` swaps exact pieces of text, so a change does not need the whole script again. | `code`, `edits`, `out` |
| `inspect` | Reads and never changes: size, volume, closedness and warnings of each part, or the language itself. | `topic`, `part`, `lint` |
| `tx` | Goes back: `checkpoint`, `rollback`, `undo`, `reset`. | `action`, `tag` |
| `export` | Writes files. A `.png` also comes back as a picture the agent can see. | `path`, `paths`, `part`, `scene`, `size`, `view`, `fast` |

There is no tool for each shape or operation: those are in the language, which the agent reads with `inspect`. That keeps the list of tools under 2 KB, which counts because many clients put it in every conversation.

There is also no separate render tool. A picture is one more file type, so `export` with a `.png` path makes it. A fifth tool would take the same arguments and add nothing.

On the portable Node server, `export` also accepts `{"part":"rock","path":"rock.glb","lods":4,"ratio":0.5}`.
This writes four progressively simpler closed GLBs and reports triangle counts and volume for each.
It does not edit the persistent script. This option is not supported by the packed native server.
See the [LOD workflow](../README.md#game-ready-detail-levels-portable-host).

## What an agent sends first

1. The client sends `initialize`, then `tools/list`. The agent does not see this.
2. `inspect` with `{"topic": "language"}`. The answer, about 3.5 KB, is the whole basic language. The description of `eval` tells the agent to start here.
3. `eval` with the first shapes. The answer has the size, volume and closedness of every part.
4. `export` with `{"path": "look.png", "size": 256, "fast": true, "scene": true}`. The agent gets the picture back.
5. `eval` with `{"edits": [["old text", "new text"]]}` for what is wrong, then `export` again, until it is right.
6. `inspect` with `{"lint": true}`, then `export` with the files the user asked for.

So the agent is not working blind: it can look after every change. It has to ask for the picture, though. `eval` alone answers in numbers. An agent whose model cannot read pictures has only those numbers and the checks in the script (`assert`).

## How long it takes

A session with version 0.1.13 on a Ryzen 5 2600, from sending each message to having the whole answer. `python bench/loop.py PROGRAM` repeats it.

| Step | Tool | Time |
|---|---|---:|
| Read the language | `inspect` | 5 ms |
| Build a plate with four holes | `eval` | 1 ms |
| Look at it, 256 px, `fast` | `export` | 55 ms |
| Change its height with `edits` | `eval` | 1 ms |
| Check it, with `lint` | `inspect` | 3 ms |
| Save a STEP file | `export` | 3 ms |
| Table scene, 256 px, `fast` | `export` | 52 ms |
| Table scene, 256 px, path-traced | `export` | 0.3 s |
| Table scene, 512 px, path-traced | `export` | 1.2 s |
| Table scene, 1024 px, path-traced | `export` | 4.5 s |
| Table scene, 1920x1080, 256 samples, path-traced | `export` | 51 s |

The path-traced pictures use 32 samples except the last.

## Long renders

A tool answers when it is done, and calls are done one after another. While a path-traced picture is being made, the server also:

- **tells how far it is**, if the client sent a `progressToken` with the call: `notifications/progress`, about once a second, with `progress` out of `total`. Both count samples, not percent. The total is an estimate a little on the high side, so the last message is below it;
- **answers `ping`**;
- **stops when told to**, with `notifications/cancelled`, usually within a fraction of a second. A cancelled call gets no answer, as MCP asks, writes no picture and leaves the scene as it was.

Everything else waits its turn. There is no progress while a script runs, while a picture is denoised and saved, or for `fast` pictures. The portable Node.js version (`bin/wasm.mjs`) has a server of its own, which still does one thing at a time and sends none.

Clients built on the official TypeScript SDK give up after 60 seconds. Progress alone does not change that: give `callTool` the options `onprogress`, which sends the token, and `resetTimeoutOnProgress: true`, which starts the 60 seconds anew with every message.

If you cannot change the client:

- use fewer samples, such as `render(spp=64)`: the time goes up in step with samples and pixels, and the noise is cleaned afterwards;
- raise the client's time limit for tools;
- or save the script and run `sculptis eval scene.pipe --render final.png` in a shell.
