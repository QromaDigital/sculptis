"""pack.py IN OUT: the program with its code compressed. tools/unpack.c, which is inside the program, unpacks it at the start."""
import lzma, struct, sys
PARTS = 12  # at most the 16 of unpack.c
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
step = up(size // PARTS + 1, 16); cuts = [(i, min(i + step, size)) for i in range(0, size, step)]
for a, b in cuts:
    i = a
    while i + 6 <= b:
        k = i + 1 if code[i] & 0xfe == 0xe8 else i + 2 if code[i] == 0x0f and code[i + 1] & 0xf0 == 0x80 else 0
        if not k: i += 1; continue
        v, = struct.unpack_from('<I', code, k); far = v if v < 1 << 31 else v - (1 << 32)
        if -k <= far < size - k: v = (far + k) & 0xffffffff
        elif size - k <= far < size: v = (far - size) & 0xffffffff
        struct.pack_into('>I', code, k, v); i = k + 4
kind = [{'id': lzma.FILTER_LZMA1, 'preset': 9 | lzma.PRESET_EXTREME, 'lc': 3, 'lp': 0, 'pb': 0, 'nice_len': 273}]
packed = [lzma.compress(bytes(code[a:b]), lzma.FORMAT_RAW, filters=kind) for a, b in cuts]
blob = b''.join(struct.pack('<II', len(c), b - a) for c, (a, b) in zip(packed, cuts)) + b''.join(packed)
# The packed code goes in a section of its own at the end; .text keeps its place but nothing of it is in the file.
last = max(s[2] + s[1] for s in secs); new = up(last, salign)
where = bytearray(data['.where']); struct.pack_into('<4I', where, 0, text[2], size, new, len(cuts)); data['.where'] = bytes(where)
data['.text'] = b''; data['.packed'] = blob + bytes(up(len(blob), falign) - len(blob))
secs.append(['.packed', len(blob), new, 0, 0, bytes(12) + struct.pack('<I', 0x40000040)])
heads = get('I', opt + 60)[0]; assert table + 40 * len(secs) <= heads
struct.pack_into('<H', p, pe + 6, len(secs)); struct.pack_into('<I', p, opt + 56, up(new + len(blob), salign)); struct.pack_into('<I', p, opt + 64, 0)
at = heads; body = b''
for i, (name, vs, va, rs, ra, tail) in enumerate(secs):
    d = data[name]
    p[table + 40 * i:table + 40 * i + 40] = name.encode().ljust(8, b'\0') + struct.pack('<IIII', vs, va, len(d), at if d else 0) + bytes(tail); body += d; at += len(d)
open(sys.argv[2], 'wb').write(bytes(p[:heads]) + body)
print(f'{sys.argv[2]}: {heads + len(body)} bytes, from {len(p)}')
