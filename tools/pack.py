"""pack.py IN OUT MAP: the program with its code compressed, by how often it is used (tools/hot.txt, see order.py):
- the start is not packed: enough for --version
- #HOT, what every run needs, in the fast form of lz.c; unpacked at the start on several threads
- #WARM, what many runs need, in LZMA; unpacked all at once, on several threads, when any of it is first run
- the rest in LZMA, drawing apart from the other code; each unpacked when it is first run
- the last few pages (calls into Windows, memcpy) and the constants, in the fast form; unpacked at the start"""
import lzma, os, re, struct, subprocess, sys
RAW_PAGES = 7
HOT_PARTS = 4
WARM_PARTS = 4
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
often, warm_set = set(), set()
for line in open('tools/hot.txt').read().split():
    if line[0] == '#': tier = warm_set if line == '#WARM' else often
    else: tier.add(line)
start = get('Q', opt + 24)[0] + lo; PAGE = 4096
found = sorted((int(m[2], 16) - start, m[1], m[3]) for m in re.finditer(r'^ 0001:[0-9a-f]{8} +(\S+) +([0-9a-f]{16}) +(\S+)', open(sys.argv[3], errors='replace').read(), re.M))
total_pages = up(size, PAGE) // PAGE
places = [(a // PAGE, max(a, b - 1) // PAGE + 1, name, obj) for (a, name, obj), b in zip(found, [f[0] for f in found[1:]] + [size])]
# The tail holds what every run needs from the end: the stack check, memcmp and memcpy, and the calls into Windows.
tail = min([total_pages - 1] + [a for a, _, name, obj in places if a >= total_pages - 6 and (name == '__chkstk' or 'libvcruntime:mem' in obj)])
def reach(end, wanted):
    """The page where the functions that are wanted end; up to 16 pages of others may lie in between."""
    for a, b, name, obj in places:
        if a < tail and b <= end + 16 and wanted(name, obj): end = max(end, min(tail, b))
    return end
hot_end = reach(RAW_PAGES, lambda name, obj: obj == 'start.o' or name in often)
warm_end = reach(hot_end, lambda name, obj: name in warm_set)
render_end = reach(warm_end, lambda name, obj: 'sculptis.render.' in name)
raw_bytes = RAW_PAGES * PAGE
def split(a, b, n, small):
    step = max(1, (b - a + n - 1) // n)
    return [(k * PAGE, min((k + step) * PAGE, b * PAGE, size), small) for k in range(a, b, step)]
cuts = split(RAW_PAGES, hot_end, HOT_PARTS, False); n_hot = len(cuts)
cuts += split(hot_end, warm_end, WARM_PARTS, True); n_warm = len(cuts)
cuts += split(warm_end, render_end, 1, True) + split(render_end, tail, 1, True) + split(tail, total_pages, 1, False)
print(f'pages: {RAW_PAGES} plain, {hot_end - RAW_PAGES} hot, {warm_end - hot_end} warm, {render_end - warm_end} drawing, {tail - render_end} cold, {total_pages - tail} tail')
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
how = [{'id': lzma.FILTER_LZMA1, 'preset': 9 | lzma.PRESET_EXTREME, 'lc': 4, 'lp': 0, 'pb': 0, 'nice_len': 273}]
consts = named['.rdata']; moves = []
exe = os.path.join(os.path.dirname(sys.argv[3]), 'lz.exe')
subprocess.run(['clang', '-O2', '-w', 'tools/lz.c', '-o', exe], check=True)
fast = lambda b: subprocess.run([exe], input=b, capture_output=True, check=True).stdout
n_text = len(cuts)
packed = [lzma.compress(bytes(code[a:b]), lzma.FORMAT_RAW, filters=how) if small else fast(bytes(code[a:b])) for a, b, small in cuts]
tables = min(get('I', opt + 112 + 8 * i)[0] for i in (1, 9, 12)) & -PAGE; o = 0
assert consts[2] < tables < consts[2] + consts[1]
rel = bytearray(data['.reloc'])
while o < n:
    page, step = struct.unpack_from('<II', rel, o)
    for k in range(o + 8, o + step, 2):
        e, = struct.unpack_from('<H', rel, k)
        if e >> 12 and consts[2] <= page + (e & 4095) < tables: assert e >> 12 == 10; moves.append(page + (e & 4095)); struct.pack_into('<H', rel, k, 0)
    o += step
data['.reloc'] = bytes(rel); fixed = data['.rdata'][:tables - consts[2]]
packed.append(fast(fixed)); cuts.append((consts[2] - text[2], tables - text[2], False))
data['.rdata'] = data['.rdata'][len(fixed):]
k = secs.index(consts); secs[k:k + 1] = [['.const', len(fixed), consts[2], 0, 0, consts[5]], ['.rdata', consts[1] - len(fixed), tables, 0, 0, consts[5]]]; data['.const'] = b''
blob = b''.join(struct.pack('<III', len(c) | (0x80000000 if small else 0), a, b - a) for c, (a, b, small) in zip(packed, cuts)) + struct.pack(f'<{len(moves) + 1}I', len(moves), *moves) + b''.join(packed)
# The packed code goes in a section of its own at the end; .text keeps only its start in the file.
last = max(s[2] + s[1] for s in secs); new = up(last, salign)
where = bytearray(data['.where']); struct.pack_into('<7I', where, 0, text[2], size, new, n_text, raw_bytes, n_hot, n_warm); data['.where'] = bytes(where)
data['.text'] = data['.text'][:raw_bytes]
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
