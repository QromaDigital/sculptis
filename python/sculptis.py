"""Dependency-free Python client of the portable Sculptis CLI."""
import json
import os
from pathlib import Path
import subprocess


class Sculptis:
    def __init__(self, command=None, *, timeout=120):
        # Use this checkout's entry point when available; otherwise use the installed CLI.
        entry = Path(__file__).resolve().parents[1] / "bin/sculptis.mjs"
        self.command = list(command) if command is not None else (
            ["node", str(entry)] if entry.is_file() else ["sculptis"])
        self.timeout = timeout

    def _run(self, args, *, code=None):
        result = subprocess.run(
            [*self.command, "--wasm", *map(os.fspath, args)],
            input=code, text=True, encoding="utf-8", capture_output=True,
            timeout=self.timeout, check=True)
        return json.loads(result.stdout)

    def eval(self, code, *, outputs=(), assets=(), part=None, scene=False, lods=None, ratio=None):
        args = ["eval", "--json"]
        for flag, values in (("--out", outputs), ("--asset", assets)):
            for value in values:
                args.extend([flag, value])
        if part is not None:
            args.extend(["--part", part])
        if scene:
            args.append("--scene")
        if lods is not None:
            args.extend(["--lods", str(lods)])
        if ratio is not None:
            args.extend(["--ratio", str(ratio)])
        return self._run([*args, "-"], code=code)

    def inspect(self, source):
        return self._run(["inspect", "--json", source])

    def convert(self, source, *outputs):
        return self._run(["convert", "--json", source, *outputs])
