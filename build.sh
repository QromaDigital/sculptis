#!/bin/bash
# build.sh [OUT]: builds the program (default build/sculptis.exe). QUICK=1 for a faster build that names the spot of a failed check.
# Needs blood 0.0.21, clang and lld 17 or later, python, and the Windows SDK and Visual C++ libraries on LIB.
set -e; cd "$(dirname "$0")"; root="$(pwd -W 2>/dev/null || pwd)"; out="$root/${1:-build/sculptis.exe}"; ir="$root/build/ir"; plain="$ir/plain.exe"; mkdir -p "$ir"
rm -rf "$ir"/*.ll "$ir/obj"; mkdir "$ir/obj"
(cd app && blood build app.main --emit ir -o "$ir") || exit 1
export MSYS2_ARG_CONV_EXCL='/'; from="$ir"; lto=-flto; opt=1; cc="clang --target=x86_64-pc-windows-msvc -march=x86-64-v3"
if [ -n "$QUICK" ]; then lto=; opt=1; else rm -rf "$ir/slim"; python tools/slim.py "$ir" "$ir/slim"; from="$ir/slim"; fi
ls "$from"/*.ll | xargs -P "$(nproc)" -I{} sh -c "$cc -O$opt $lto"' -Wno-override-module -c "$1" -o "$2/$(basename "$1").obj"' _ {} "$ir/obj"
$cc -O2 -fno-builtin -fno-stack-protector -ffunction-sections -c tools/start.c -o "$ir/start.o"
# The unpacker may not use constants, which are packed as well.
clang --target=x86_64-pc-windows-msvc -O3 -march=x86-64-v3 -mgeneral-regs-only -fno-jump-tables -fno-builtin -fno-stack-protector -c tools/unpack.c -o "$ir/unpack.o"
if grep -q '\.rdata' "$ir/unpack.o"; then echo "unpack.c uses constants"; exit 1; fi
python tools/order.py "$ir"
# -O1 before linking and 2 while linking: as fast as 3 and far smaller, and code that repeats packs better than code split up to not repeat.
lld-link /NOLOGO "/OUT:$plain" "/MAP:$ir/map.txt" /ENTRY:boot /INCLUDE:_tls_used /INCLUDE:tables_page /MERGE:.CRT=.rdata /MERGE:.where=.boot /SUBSYSTEM:CONSOLE /OPT:REF /OPT:ICF /STACK:33554432,32768 /MANIFEST:NO /DEBUG:NONE /LTCG /OPT:LLDLTO=2 /mllvm:-inlinehint-threshold=100 /mllvm:-tail-dup-placement=false /mllvm:-align-loops=1 "/ORDER:@$ir/order.txt" /IGNORE:4037 \
  "$ir/start.o" "$ir/unpack.o" "$ir"/obj/*.obj "$ir"/*.res kernel32.lib synchronization.lib libvcruntime.lib bcrypt.lib
[ -n "$1" ] || rm -f build/guard/built.json
python tools/pack.py "$plain" "$out" "$ir/map.txt"
ls -la "$out"
if [ -z "$QUICK$1" ]; then python bench/guard.py --built; python bench/guard.py --size; fi
