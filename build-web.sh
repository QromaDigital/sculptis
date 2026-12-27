#!/bin/bash
# build-web.sh: builds web/sculptis.wasm for browsers and Node. Needs what build.sh needs, and wasm-ld.
set -e; cd "$(dirname "$0")"; root="$(pwd -W 2>/dev/null || pwd)"; ir="$root/build/irw"; rm -rf "$ir"; mkdir -p "$ir/obj"
(cd app && blood build app.page.answer --emit ir --target wasm32-unknown-unknown -o "$ir")
python tools/slim.py "$ir" "$ir/slim"
cc="clang --target=wasm32-unknown-unknown -mcpu=generic -msimd128 -mbulk-memory -mnontrapping-fptoint -msign-ext -flto"
ls "$ir"/slim/*.ll | xargs -P "$(nproc)" -I{} sh -c "$cc -O3"' -Wno-override-module -c "$1" -o "$2/$(basename "$1").o"' _ {} "$ir/obj"
$cc -O2 -ffreestanding -fno-builtin -c tools/page.c -o "$ir/page.o"
wasm-ld --no-entry --gc-sections --strip-all --compress-relocations --lto-O3 -O3 -z stack-size=16777216 --stack-first --max-memory=4294967296 "$ir/page.o" "$ir"/obj/*.o -o web/sculptis.wasm
ls -la web/sculptis.wasm
python bench/guard.py --size
