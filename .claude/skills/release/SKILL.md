---
name: release
description: Publish a new Sculptis version to GitHub and npm.
argument-hint: "[version, such as 0.2.0; default: next patch]"
disable-model-invocation: true
---

# Release Sculptis

Version asked for: `$ARGUMENTS`. If empty, take the next patch version after the one in `package.json`.

The user started this, so carry on to the end without asking again. Stop only when a step fails. An npm version can never be reused, so nothing is published before step 4 passes.

1. **Look first.** `git fetch --tags`, be on `main` and not behind `origin/main`. The tag `vX.Y.Z` and that npm version (`npm view sculptis versions`) must not exist. Read `git log vLAST..HEAD` and `git status`. Leave uncommitted changes that are not part of this release alone and name them. If they touch `src`, `app`, `tools`, `build.sh`, `workspace.blood` or `web`, stop: they would end up in the program.
2. **Set the version** in all four places: `python .claude/skills/release/version.py X.Y.Z`.
3. **Write what is new** in README.md, as `New in X.Y.Z:` above the previous one. Use plain words, say what it means for someone using Sculptis, and claim only what the commits or measurements show. Then `python .claude/skills/release/version.py` must pass.
4. **Verify the real program** with the `verify` skill, after the version change, as the version is part of the program. It must end with `READY`, and `build/sculptis.exe --version` must say X.Y.Z.
5. **Commit and push** to `main`: only the release's own files, with `web/sculptis.wasm`, as `Release X.Y.Z: <the main news in a few words>`. The pre-push guard runs again; never skip it.
6. **Create the release** from that exact commit, with the program that was just verified. Write the notes to `build/notes.md` in the shape of the last release (`gh release view vLAST`): the download line, `New since LAST:` with the README's points, then the licence and credits links for the new tag.
   ```
   gh release create vX.Y.Z build/sculptis.exe --target "$(git rev-parse HEAD)" --title "Sculptis X.Y.Z" --notes-file build/notes.md
   ```
   This starts `.github/workflows/npm.yml`, which publishes to npm.
7. **Check what users get.** Watch the run (`gh run list --workflow npm.yml -L 1`, then `gh run watch ID --exit-status`). `npm view sculptis version` must say X.Y.Z. npm can take some minutes to show a version after the run succeeds, so wait for it in the background. Then download both, each into its own new folder in the scratchpad: `gh release download vX.Y.Z --pattern sculptis.exe` and `npm pack sculptis@X.Y.Z` (unpack with `tar xzf`). The sha256 of both programs must equal that of `build/sculptis.exe`. This matters: npm's 0.1.6 held an unfinished build.

If npm fails after the GitHub release exists, fix the cause and run the workflow again (`gh run rerun ID`). Do not delete the release or its tag without asking.

End with the release link, the npm version, and anything that was left out.
