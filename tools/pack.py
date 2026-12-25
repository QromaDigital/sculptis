"""pack.py IN OUT MAP: the program with its code compressed. tools/unpack.c, which is inside the program, unpacks it.
MAP is the linker's map; order.txt beside it lists the functions that ordinary runs use, and those are unpacked first."""
import lzma, os, re, struct, subprocess, sys
CORE = 1216 << 10  # bytes at the front, where the linker puts what most runs use: packed for speed, the rest for size
FAST, WARM, REST = 4, 6, 5  # parts, together at most the 64 of unpack.c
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
often = set(open(sys.argv[3].replace('map.txt', 'order.txt')).read().split() + open('tools/hot.txt').read().split()); start = get('Q', opt + 24)[0] + lo; PAGE = 4096
found = sorted((int(m[2], 16) - start, m[1], m[3]) for m in re.finditer(r'^ 0001:[0-9a-f]{8} +(\S+) +([0-9a-f]{16}) +(\S+)', open(sys.argv[3], errors='replace').read(), re.M))
hot = [False] * (up(size, PAGE) // PAGE)
for (a, name, where_from), b in zip(found, [f[0] for f in found[1:]] + [size]):
    if where_from == 'start.o' or name in often:
        for k in range(a // PAGE, max(a, b - 1) // PAGE + 1): hot[k] = True
kind = [2 if not h else 0 if k < CORE // PAGE else 1 for k, h in enumerate(hot)]
def split(want, n):
    step = kind.count(want) // n + 1; out = []
    for k, h in enumerate(kind):
        if h != want: continue
        if out and out[-1][1] == k and k - out[-1][0] < step: out[-1][1] = k + 1
        else: out.append([k, k + 1])
    return [(a * PAGE, min(b * PAGE, size)) for a, b in out]
cuts = split(0, FAST); hots = len(cuts); cuts += split(1, WARM) + split(2, REST); assert len(cuts) <= 64
print(f'{kind.count(0) * PAGE} of {size} bytes of code unpacked at the start, in {hots} of {len(cuts)} parts')
for a, b in cuts:
    i = a
    while i + 6 <= b:
        k = i + 1 if code[i] & 0xfe == 0xe8 else i + 2 if code[i] == 0x0f and code[i + 1] & 0xf0 == 0x80 else 0
        if not k: i += 1; continue
        v, = struct.unpack_from('<I', code, k); far = v if v < 1 << 31 else v - (1 << 32)
        if -k <= far < size - k: v = (far + k) & 0xffffffff
        elif size - k <= far < size: v = (far - size) & 0xffffffff
        struct.pack_into('>I', code, k, v); i = k + 4
how = [{'id': lzma.FILTER_LZMA1, 'preset': 9 | lzma.PRESET_EXTREME, 'lc': 3, 'lp': 0, 'pb': 0, 'nice_len': 273}]
# So are the constants, up to the page with the tables that Windows reads. What Windows would move there is left to unpack.c.
consts = named['.rdata']; tables = min(get('I', opt + 112 + 8 * i)[0] for i in (1, 9, 12)) & -PAGE; moves = []; o = 0
assert consts[2] < tables < consts[2] + consts[1]
rel = bytearray(data['.reloc'])
while o < n:
    page, step = struct.unpack_from('<II', rel, o)
    for k in range(o + 8, o + step, 2):
        e, = struct.unpack_from('<H', rel, k)
        if e >> 12 and consts[2] <= page + (e & 4095) < tables: assert e >> 12 == 10; moves.append(page + (e & 4095)); struct.pack_into('<H', rel, k, 0)
    o += step
data['.reloc'] = bytes(rel); fixed = data['.rdata'][:tables - consts[2]]
exe = os.path.join(os.path.dirname(sys.argv[3]), 'lz.exe')
subprocess.run(['clang', '-O2', '-w', 'tools/lz.c', '-o', exe], check=True)
fast = lambda b: subprocess.run([exe], input=b, capture_output=True, check=True).stdout
packed = [fast(bytes(code[a:b])) if i < hots else lzma.compress(bytes(code[a:b]), lzma.FORMAT_RAW, filters=how) for i, (a, b) in enumerate(cuts)]
packed.append(fast(fixed)); cuts.append((consts[2] - text[2], tables - text[2]))
blob = b''.join(struct.pack('<III', len(c), a, b - a) for c, (a, b) in zip(packed, cuts)) + struct.pack(f'<{len(moves) + 1}I', len(moves), *moves) + b''.join(packed)
# The packed code goes in a section of its own at the end; .text keeps its place but nothing of it is in the file.
last = max(s[2] + s[1] for s in secs); new = up(last, salign)
where = bytearray(data['.where']); struct.pack_into('<5I', where, 0, text[2], size, new, len(cuts) - 1, hots); data['.where'] = bytes(where)
data['.text'] = b''; data['.rdata'] = data['.rdata'][len(fixed):]
k = secs.index(consts); secs[k:k + 1] = [['.const', len(fixed), consts[2], 0, 0, consts[5]], ['.rdata', consts[1] - len(fixed), tables, 0, 0, consts[5]]]; data['.const'] = b''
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
