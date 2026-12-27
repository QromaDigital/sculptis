"""deflate(data, cuts=[]): raw deflate of a text, some 3% smaller than zlib's best. For each byte it looks up the cheapest way
to write the rest, by the code lengths of the round before; `cuts` are places where a new block may start."""
import heapq, zlib
BASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258]
EXTRA = [0] * 8 + [k // 4 for k in range(4, 24)] + [0]
FAR = [1, 2, 3, 4] + [(2 + k % 2 << k // 2 - 1) + 1 for k in range(4, 30)]
MORE = [0] * 4 + [k // 2 - 1 for k in range(4, 30)]
LEN = [0] * 259; DIST = [0] * 32769
for i, b in enumerate(BASE): LEN[b:259] = [i] * (259 - b)
for i, b in enumerate(FAR): DIST[b:] = [i] * (32769 - b)

def lengths(count, most):
    """Code lengths of at most `most` bits."""
    used = [i for i, c in enumerate(count) if c]
    out = [0] * len(count)
    if len(used) < 2: used = (used + [i for i in (0, 1) if i not in used])[:2]
    leaves = sorted((count[i], (i,)) for i in used); row = leaves
    for _ in range(most - 1): row = sorted(leaves + [(a[0] + b[0], a[1] + b[1]) for a, b in zip(row[::2], row[1::2])])
    for _, s in row[:2 * len(used) - 2]:
        for i in s: out[i] += 1
    return out

def codes(lens):
    out, code = {}, 0
    for n in range(1, 16):
        for i, k in enumerate(lens):
            if k == n: out[i] = (int(f'{code:0{n}b}'[::-1], 2), n); code += 1
        code <<= 1
    return out

def matches(d):
    """At each place the nearest copy of each length, as [(length, distance)] with both growing."""
    last, out = {}, []
    for i in range(len(d)):
        found, best = [], 2
        if i + 3 <= len(d):
            chain = last.setdefault(d[i:i + 3], [])
            for j in reversed(chain):
                if i - j > 32768 or best == 258: break
                if d[j:j + best + 1] != d[i:i + best + 1] or i + best >= len(d): continue
                n = best + 1
                while n < 258 and i + n < len(d) and d[j + n] == d[i + n]: n += 1
                found.append((n, i - j)); best = n
            chain.append(i)
        out.append(found)
    return out

def block(d, a, b, near, last):
    lit, far, best = [8] * 286, [5] * 30, None
    for _ in range(25):
        cost = [0.0] * (b - a + 1); step = [None] * (b - a)
        for i in range(b - 1, a - 1, -1):
            k = i - a; least, how = lit[d[i]] + cost[k + 1], (1, 0); low = 3
            for n, dist in near[i]:
                n = min(n, b - i); f = DIST[dist]; w = far[f] + MORE[f]
                for m in range(low, n + 1):
                    c = w + lit[257 + LEN[m]] + EXTRA[LEN[m]] + cost[k + m]
                    if c < least: least, how = c, (m, dist)
                low = max(low, n + 1)
            cost[k], step[k] = least, how
        cl, cf, i, ops = [0] * 286, [0] * 30, a, []
        while i < b:
            m, dist = step[i - a]; ops.append((i, m, dist))
            if m == 1: cl[d[i]] += 1
            else: cl[257 + LEN[m]] += 1; cf[DIST[dist]] += 1
            i += m
        cl[256] = 1; ll, lf = lengths(cl, 15), lengths(cf, 15)
        w = written(d, ops, ll, lf, last)
        if best is None or w[1] < best[1]: best = w
        lit, far = [x or 13 for x in ll], [x or 9 for x in lf]
    return best

def written(d, ops, ll, lf, last):
    out = n = 0
    parts = []
    def put(v, k): parts.append((v, k))
    hl = max(i for i, x in enumerate(ll) if x) + 1; hd = max(i for i, x in enumerate(lf) if x) + 1
    seq = ll[:hl] + lf[:hd]; runs = []; i = 0
    while i < len(seq):
        v = seq[i]; k = 1
        while i + k < len(seq) and seq[i + k] == v: k += 1
        i += k
        if v == 0:
            while k >= 3: m = min(k, 138); runs.append((18, m - 11, 7) if m > 10 else (17, m - 3, 3)); k -= m
        else:
            runs.append((v, 0, 0)); k -= 1
            while k >= 3: m = min(k, 6); runs.append((16, m - 3, 2)); k -= m
        runs += [(v, 0, 0)] * k
    count = [0] * 19
    for s, _, _ in runs: count[s] += 1
    lc = lengths(count, 7); order = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]
    hc = max(4, max(k for k, s in enumerate(order) if lc[s]) + 1)
    put(last, 1); put(2, 2); put(hl - 257, 5); put(hd - 1, 5); put(hc - 4, 4)
    for s in order[:hc]: put(lc[s], 3)
    cc, a, f = codes(lc), codes(ll), codes(lf)
    for s, x, k in runs: put(*cc[s]); put(x, k)
    for i, m, dist in ops:
        if m == 1: put(*a[d[i]]); continue
        s = LEN[m]; put(*a[257 + s]); put(m - BASE[s], EXTRA[s]); s = DIST[dist]; put(*f[s]); put(dist - FAR[s], MORE[s])
    put(*a[256])
    for v, k in parts: out |= v << n; n += k
    return out, n

def deflate(d, cuts=()):
    near = matches(d); places = [0, *sorted(cuts), len(d)]
    # The best row of blocks between the places.
    ways = [(0, [])] + [None] * (len(places) - 1); size = {}
    for j in range(1, len(places)):
        for i in range(j):
            n = ways[i][0] + block(d, places[i], places[j], near, 0)[1]
            if ways[j] is None or n < ways[j][0]: ways[j] = (n, ways[i][1] + [(places[i], places[j])])
    out = n = 0; row = ways[-1][1]
    for a, b in row: v, k = block(d, a, b, near, int(b == len(d))); out |= v << n; n += k
    raw = out.to_bytes((n + 7) // 8, 'little')
    assert zlib.decompressobj(-15).decompress(raw) == d
    return raw
