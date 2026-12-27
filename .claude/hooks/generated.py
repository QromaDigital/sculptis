"""Hook for Edit and Write. Before: stops changes by hand to files that a script makes. After: rebuilds the viewer when its page changed."""
import json, os, subprocess, sys
MADE = {"src/viewer.blood": "Change tools/viewer.html; src/viewer.blood is then rebuilt by itself (python tools/viewer.py).",
        "web/sculptis.wasm": "Change the source and run bash build-web.sh.",
        "tools/hot.txt": "It is written by python tools/hot.py, after a build, with the scripts to measure as arguments.",
        "docs/compare.svg": "It is drawn by python bench/chart.py."}
root = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
call = json.load(sys.stdin)
path = os.path.realpath(os.path.join(call.get("cwd") or root, call["tool_input"].get("file_path", "")))
inside = os.path.normcase(path).startswith(os.path.normcase(root) + os.sep)
name = os.path.relpath(path, root).replace("\\", "/").lower() if inside else ""
if call["hook_event_name"] == "PreToolUse":
    if name in MADE:
        print(f"{name} is made by a script, so a change by hand would be lost. {MADE[name]}", file=sys.stderr); sys.exit(2)
elif name == "tools/viewer.html":
    r = subprocess.run([sys.executable, os.path.join(root, "tools", "viewer.py")], capture_output=True, text=True)
    if r.returncode:
        print("tools/viewer.py failed, so src/viewer.blood is still the old page:\n" + r.stderr[-2000:], file=sys.stderr); sys.exit(2)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": f"src/viewer.blood was rebuilt from the page ({r.stdout.strip()}). The program needs a build to use it."}}))
