---
name: verify
description: Build Sculptis (Windows program and web build) and run the native and portable test suites and the size and speed guard, in the right order with the compiler settings loaded. Use before a commit, push or release that touches src, app, tools, tests or web, and whenever asked to build, test or check this repository.
---

# Verify Sculptis

Run from the repository root in Git Bash, in the background, since it takes minutes:

```
bash .claude/skills/verify/verify.sh
```

Nothing else heavy may run meanwhile: the guard measures speed. It ends with `READY` or `NOT READY: <steps>`. Full logs are in `build/verify/`.

While still working, use the quick build and only the main tests:

```
. .claude/skills/verify/env.sh && QUICK=1 bash build.sh && bash tests/check.sh
```

A `QUICK` build never counts as verified.

## When something fails

- **env**: names the missing tool. Without Blood nothing can be built: say so, do not claim that a change works.
- **build**: read the first error in the log, not the last.
- **check, files, server, web**: fix the cause. Change an expected value only if the new one is right and intended.
- **web only**: usually the two builds differ. Both must come from the same source.
- **guard**: make the change cheaper. Never raise `bench/limits.json`, run `--accept` or push with `--no-verify` unless the user agrees to the cost.

Run the whole script again after a fix. If `web/sculptis.wasm` changed, commit it with the source it came from.
