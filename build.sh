#!/bin/bash
# build.sh [OUT]: builds the program (default build/sculptis.exe). QUICK=1 for a faster build that names the spot of a failed check.
# Needs blood 0.0.21, clang and lld 17 or later, python, and the Windows SDK and Visual C++ libraries on LIB.
set -e; cd "$(dirname "$0")"; root="$(pwd -W 2>/dev/null || pwd)"; out="$root/${1:-build/sculptis.exe}"; ir="$root/build/ir"; mkdir -p "$ir"
rm -rf "$ir"/*.ll "$ir/obj"; mkdir "$ir/obj"
(cd src && blood build sculptis.main --emit ir -o "$ir") || exit 1
export MSYS2_ARG_CONV_EXCL='/'; from="$ir"; lto=-flto; opt=3; cc="clang --target=x86_64-pc-windows-msvc -march=x86-64-v3"
if [ -n "$QUICK" ]; then lto=; opt=1; else rm -rf "$ir/slim"; python tools/slim.py "$ir" "$ir/slim"; from="$ir/slim"; fi
ls "$from"/*.ll | xargs -P "$(nproc)" -I{} sh -c "$cc -O$opt $lto"' -Wno-override-module -c "$1" -o "$2/$(basename "$1").obj"' _ {} "$ir/obj"
$cc -O2 -fno-builtin -fno-stack-protector -c tools/start.c -o "$ir/start.o"
clang --target=x86_64-pc-windows-msvc -O3 -march=x86-64-v3 -fno-builtin -fno-stack-protector -fno-vectorize -fno-slp-vectorize -c tools/unpack.c -o "$ir/unpack.o"
lld-link /NOLOGO "/OUT:$out" "/MAP:$ir/map.txt" /ENTRY:boot /INCLUDE:_tls_used /SUBSYSTEM:CONSOLE /OPT:REF /OPT:ICF /STACK:16777216 /MANIFEST:NO /DEBUG:NONE /LTCG /OPT:LLDLTO=3 \
  "$ir/start.o" "$ir/unpack.o" "$ir"/obj/*.obj "$ir"/*.res kernel32.lib synchronization.lib libvcruntime.lib bcrypt.lib
python tools/pack.py "$out" "${out%.exe}-small.exe"
ls -la "$out"
