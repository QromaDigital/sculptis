#!/bin/bash
# Gives the Sculptis MCP server the current build. It runs a copy, as Windows locks a program that runs and build.sh could not replace it.
cd "$(dirname "$0")" || exit 1
rm -f old-*.exe 2>/dev/null
[ -f sculptis.exe ] && mv sculptis.exe "old-$$.exe"   # a running program can be renamed, not overwritten
cp ../../build/sculptis.exe sculptis.exe && echo "MCP copy: $(./sculptis.exe --version | head -1) (a running server keeps the old one until it restarts)"
