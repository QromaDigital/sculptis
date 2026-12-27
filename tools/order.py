"""order.py DIR: writes DIR/order.txt: the functions in the order of tools/hot.txt, then the others by module, drawing first."""
import glob, re, sys
short = lambda n: re.sub(r'([0-9a-f]{6})[0-9a-f]{14,}', r'\1', n)
bare = lambda n: re.sub(r'[_$][0-9a-f]{6,}.*', '', n)
names = {n for f in glob.glob(sys.argv[1] + '/*.ll') for n in re.findall(r'^define [^@\n]*@"?([^"(\s]+)', open(f, encoding='utf8').read(), re.M)}
by_short = {}
by_bare = {}
for n in sorted(names):
    by_short.setdefault(short(n), []).append(n)
    by_bare.setdefault(bare(n), []).append(n)

def expand(syms):
    out = []
    for s in syms:
        out.append(s)  # exact symbol (covers start.o, libvcruntime, LTO thunks, exact Blood names)
        if s in names: continue
        sh = short(s)
        if sh in by_short: out.extend(by_short[sh])
        elif bare(s) in by_bare and '$' in s: out.extend(by_bare[bare(s)])
    return out

crt_boot = [
    'start', 'main', '__chkstk',
    'memcmp', 'memcpy', 'memmove', 'memset', 'memcpy_repmovs', 'memset_repstos',
    'memcpy_avx_ermsb_Intel', 'memcpy_avx_ermsb_amd',
    'memcpy_sse2_ermsb_Intel', 'memcpy_sse2_ermsb_amd',
    'memcpy_repmovs_Intel', 'memcpy_CopyDown_Intel',
    'memcpy_repmovs_amd', 'memcpy_CopyDown_amd',
]
ordered = crt_boot + expand([n for n in open('tools/hot.txt').read().split() if n[0] != '#'])
seen = set()
final = []
for n in ordered:
    if n not in seen:
        seen.add(n)
        final.append(n)

def mod_key(n):
    m = re.search(r'(sculptis\.\w+|\$std\.\w+)', n)
    mod = m.group(1) if m else 'zzz'
    prio = 0 if mod == 'sculptis.render' else 1
    return (prio, mod, n)
for n in sorted((n for n in names if n not in seen), key=mod_key):
    seen.add(n)
    final.append(n)

# The one variable of a thread that does not start as zero goes first, so that the others take no room in the file.
final.append('__blood_rt_tls')
open(sys.argv[1] + '/order.txt', 'w').write('\n'.join(final) + '\n')
