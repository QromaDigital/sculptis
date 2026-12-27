"""pack.py IN OUT MAP: the program with its code compressed in parts, by what is used together (tools/hot.txt, see hot.py):
- #BOOT, what --version needs, and #HOT, what most runs need, in the quick form of lz_fast.c; unpacked at the start
- each #PART, and the rest in pieces, in the small form of lz.c; unpacked when any of it is first run
- the last few pages (calls into Windows, memcpy) and the constants, in the quick form; unpacked at the start"""
import collections, os, re, struct, subprocess, sys
BOOT_PAGES = 7
HOT_PARTS = 8
PIECE = 32  # pages in a piece of the rest
p = bytearray(open(sys.argv[1], 'rb').read())
get = lambda f, o: struct.unpack_from('<' + f, p, o)
pe, = get('I', 60); count, = get('H', pe + 6); opt = pe + 24; table = opt + get('H', pe + 20)[0]
salign, falign = get('II', opt + 32); up = lambda x, a: (x + a - 1) // a * a
secs = [[p[o:o + 8].rstrip(b'\0').decode(), *get('IIII', o + 8), p[o + 24:o + 40]] for o in range(table, table + 40 * count, 40)]
data = {s[0]: bytes(p[s[4]:s[4] + s[3]]) for s in secs}
named = {s[0]: s for s in secs}
text = named['.text']; size = text[1]; code = bytearray(data['.text'][:size]); lo, hi = text[2], text[2] + size
# Nothing in the code may need moving when the program loads elsewhere: Windows would do that before it is unpacked.
rva, n = get('II', opt + 112 + 5 * 8); rel = data['.reloc'][:n]; o = 0
while o < n:
    page, step = struct.unpack_from('<II', rel, o)
    for e in struct.unpack_from(f'<{(step - 8) // 2}H', rel, o + 8): assert not (e >> 12 and lo <= page + (e & 4095) < hi), 'code needs moving'
    o += step
section, at = {}, 0
for line in open('tools/hot.txt').read().split():
    if line[0] == '#': at += line == '#HOT' or line == '#PART'
    else: section[line] = at
start = get('Q', opt + 24)[0] + lo; PAGE = 4096
found = sorted((int(m[2], 16) - start, m[1], m[3]) for m in re.finditer(r'^ 0001:[0-9a-f]{8} +(\S+) +([0-9a-f]{16}) +(\S+)', open(sys.argv[3], errors='replace').read(), re.M))
total_pages = up(size, PAGE) // PAGE
places = [(a // PAGE, max(a, b - 1) // PAGE + 1, name, obj) for (a, name, obj), b in zip(found, [f[0] for f in found[1:]] + [size])]
# The tail holds what every run needs from the end: the stack check, memcmp and memcpy, and the calls into Windows.
tail = min([total_pages - 1] + [a for a, _, name, obj in places if a >= total_pages - 6 and (name == '__chkstk' or 'libvcruntime:mem' in obj)])
# Where each section starts, to the nearest page, but what every run needs is whole, and so is the last part: past it comes a large piece. Functions with the same code are one, which counts for the first section.
of = collections.defaultdict(list)
for a, name, obj in found: of[a].append(section.get(name, at + 1))
starts = {}
for a in sorted(of):
    k = min(of[a])
    if k > max(starts, default=1) and a // PAGE < tail: starts[k] = max((a + (PAGE - 1 if k in (2, at + 1) else PAGE // 2)) // PAGE, *starts.values(), BOOT_PAGES)
starts[at + 2] = tail
edges = [starts[k] for k in sorted(starts)]
def split(a, b, n, small):
    step = max(1, (b - a + n - 1) // n)
    return [(k * PAGE, min((k + step) * PAGE, b * PAGE, size), small) for k in range(a, b, step)]
cuts = split(0, BOOT_PAGES, 1, False) + split(BOOT_PAGES, edges[0], HOT_PARTS, False); n_hot = len(cuts)
for a, b in zip(edges, edges[1:-1]): cuts += split(a, b, 1, True)
cuts += split(edges[-2], tail, max(1, (tail - edges[-2]) // PIECE), True) + split(tail, total_pages, 1, False)
print(f'pages: {BOOT_PAGES} start, {edges[0] - BOOT_PAGES} hot, {[b - a for a, b in zip(edges, edges[1:])]} in parts, {total_pages - tail} tail')
# Calls, and in what is packed for size also jumps and the places of constants, are stored by where they go: see aim_calls and
# aim_all in unpack.c, which take the same steps. The choice looks only at bytes that are not changed or are put back by then.
plain = bytes(code)
for a, b, small in cuts:
    i = a + 4
    while i + 5 <= b:
        x = plain[i]; lim = 0
        if x & 0xfe == 0xe8: lim = size
        elif small and x & 0xf0 == 0x80 and plain[i - 1] == 0x0f: lim = size
        elif small and x & 0xc7 == 5 and (plain[i - 1] in (0x8d, 0x8b, 0x89) or plain[i - 3] == 0xc5 or plain[i - 4] == 0xc4): lim = size + 0x40000
        if not lim: i += 1; continue
        k = i + 1; far, = struct.unpack_from('<i', plain, k)
        if -k <= far < lim - k: far += k
        elif lim - k <= far < lim: far -= lim
        struct.pack_into('>I', code, k, far & 0xffffffff); i = k + 4
consts = named['.rdata']; moves = []
def tool(name, data):
    exe = os.path.join(os.path.dirname(os.path.abspath(sys.argv[3])), name + '.exe')
    subprocess.run(['clang', '-O2', '-w', f'tools/{name}.c', '-o', exe], check=True)
    return subprocess.run([exe], input=data, capture_output=True, check=True).stdout
fast = lambda b: tool('lz_fast', b)
n_text = len(cuts)
parts = [bytes(code[a:b]) for a, b, small in cuts if small]
known = plain[:edges[0] * PAGE - 32]  # a copy may read a little further than it writes
out = tool('lz', struct.pack(f'<{len(parts) + 2}I', len(known), len(parts), *map(len, parts)) + known + b''.join(parts))
sizes = struct.unpack_from(f'<{len(parts) + 1}I', out); o = 4 * len(sizes); lengths = out[o:o + sizes[0]]; o += sizes[0]; done = []
for k in sizes[1:]: done.append(out[o:o + k]); o += k
done = iter(done)
packed = [next(done) if small else fast(bytes(code[a:b])) for a, b, small in cuts]
tables = min(get('I', opt + 112 + 8 * i)[0] for i in (1, 9, 12)) & -PAGE; o = 0
assert consts[2] < tables < consts[2] + consts[1]
rest, boot = tables, named['.boot'][2]  # what lies in between is copied as it is
rel = bytearray(data['.reloc'])
while o < n:
    page, step = struct.unpack_from('<II', rel, o)
    for k in range(o + 8, o + step, 2):
        e, = struct.unpack_from('<H', rel, k); place = page + (e & 4095)
        if e >> 12 and place < boot:
            assert e >> 12 == 10 and place >= consts[2]; moves.append(place)
            if place < tables: struct.pack_into('<H', rel, k, 0)
    o += step
data['.reloc'] = bytes(rel); fixed = data['.rdata'][:tables - consts[2]]
packed.append(fast(fixed)); cuts.append((consts[2] - text[2], tables - text[2], False))
data['.rdata'] = data['.rdata'][len(fixed):]
k = secs.index(consts); secs[k:k + 1] = [['.const', len(fixed), consts[2], 0, 0, consts[5]], ['.rdata', consts[1] - len(fixed), tables, 0, 0, consts[5]]]; data['.const'] = b''
last = max(s[2] + s[1] for s in secs); new = up(last, salign)
# First the list of parts and the places that hold an address, then the packed parts, first those that every run needs, and the code lengths.
heading = 16 * len(cuts) + 4 * (len(moves) + 1); first = [*range(n_hot), n_text - 1, n_text]; o = heading; at = {}; body = b''
for i in first + [i for i in range(n_text) if i not in first]: at[i] = o; o += len(packed[i]); body += packed[i]
blob = b''.join(struct.pack('<IIII', new + at[i], len(packed[i]) | (1 << 31 if small else 0), text[2] + a, b - a) for i, (a, b, small) in enumerate(cuts))
blob += struct.pack(f'<{len(moves) + 1}I', len(moves), *moves) + body + lengths + bytes(8)
filled = max(s[2] + len(data[s[0]]) for s in secs if rest <= s[2] < boot)
var = named['.data'][2]; first_end = up(var + len(data['.data']), 8); second = min(s[2] for s in secs if s[2] > var)
boots = bytearray(data['.boot']); place, = re.findall(r'^ \S+ +where +([0-9a-f]{16}) ', open(sys.argv[3], errors='replace').read(), re.M)
struct.pack_into('<11I', boots, int(place, 16) - get('Q', opt + 24)[0] - boot, text[2], size, new, n_text, n_hot, new + o, rest, boot, first_end, second, filled); data['.boot'] = bytes(boots)
data['.text'] = b''
# Windows fills in the zeros at the end of a section.
for name, d in data.items(): k = up(len(d.rstrip(b'\0')), falign); data[name] = d[:k]
data['.packed'] = blob + bytes(up(len(blob), falign) - len(blob))
secs.append(['.packed', len(blob), new, 0, 0, bytes(12) + struct.pack('<I', 0x40000040)])
heads = get('I', opt + 60)[0]; assert table + 40 * len(secs) <= heads
struct.pack_into('<H', p, pe + 6, len(secs)); struct.pack_into('<I', p, opt + 56, up(new + len(blob), salign)); struct.pack_into('<I', p, opt + 64, 0)
at = heads; body = b''
for i, (name, vs, va, rs, ra, tail) in enumerate(secs):
    d = data[name]
    p[table + 40 * i:table + 40 * i + 40] = name.encode().ljust(8, b'\0') + struct.pack('<IIII', vs, va, len(d), at if d else 0) + bytes(tail); body += d; at += len(d)
open(sys.argv[2], 'wb').write(bytes(p[:heads]) + body)
print(f'{sys.argv[2]}: {heads + len(body)} bytes, from {len(p)}')
