#!/bin/bash
# check.sh [PROGRAM]: runs scripts whose sizes are known and compares; prints what differs.
cd "$(dirname "$0")"; p="${1:-../build/sculptis.exe}"; bad=0; n=0
t(){ n=$((n+1)); got=$(printf '%b\n' "$1" | "$p" eval --json - 2>&1 | tr -d '\r\n'); case "$got" in *"$2"*) ;; *) bad=$((bad+1)); echo "WRONG: $1"; echo "  want: $2"; echo "  got:  ${got:0:400}";; esac; }
. ./cases.sh
echo "$((n-bad)) of $n right"; exit $((bad>0))
