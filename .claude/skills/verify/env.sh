# Sourced by verify.sh, or by hand before build.sh: puts Blood on PATH and the newest Windows SDK and Visual C++ on INCLUDE and LIB.
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
export PATH="$repo/build/tc/bin:$PATH"
newest(){ ls -d "$@" 2>/dev/null | sort -V | tail -1; }
vc="$(newest /c/Program\ Files*/Microsoft\ Visual\ Studio/*/*/VC/Tools/MSVC/*)"
inc="$(newest /c/Program\ Files\ \(x86\)/Windows\ Kits/10/Include/10.*)"; lib="$(newest /c/Program\ Files\ \(x86\)/Windows\ Kits/10/Lib/10.*)"
w(){ cygpath -w "$1"; }
missing=
[ -n "$vc" ] || missing="$missing Visual-C++-build-tools"
[ -n "$inc" ] && [ -n "$lib" ] || missing="$missing Windows-SDK"
for c in blood clang lld-link wasm-ld python node; do command -v $c >/dev/null || missing="$missing $c"; done
if [ -n "$missing" ]; then echo "env: missing:$missing (blood belongs in build/tc/bin)" >&2; return 1 2>/dev/null || exit 1; fi
export INCLUDE="$(w "$vc/include");$(w "$inc/um");$(w "$inc/shared");$(w "$inc/ucrt")"
export LIB="$(w "$vc/lib/x64");$(w "$lib/um/x64");$(w "$lib/ucrt/x64")"
