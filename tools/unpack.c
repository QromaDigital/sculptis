// The program's code is stored compressed by tools/pack.py. This is the first thing to run: it unpacks the code that
// every run needs on several threads at once and goes on to start(), while the threads unpack the rest. It must not call anything outside .boot.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#define BOOT __attribute__((section(".boot"), nothrow))
enum { PARTS = 64 };
// Filled in by tools/pack.py: where the code goes, how much, where the parts are, how many and
// how many of them every run needs. All 0 when not packed. After the parts of the code comes one with the constants.
__attribute__((section(".where"), used)) volatile const uint32_t where[5] = { 0 };
extern IMAGE_DOS_HEADER __ImageBase;
void start(void);
static volatile LONG next, state[PARTS];  // of a part: 0 packed, 1 being unpacked, 2 ready
static uint16_t chance[PARTS][8192];

typedef struct { const uint8_t *in, *end; uint32_t range, code; } Rc;
#define NORM if (r->range < 1u << 24) { r->range <<= 8; r->code = r->code << 8 | (r->in < r->end ? *r->in++ : 0); }
BOOT static inline uint32_t bit(Rc *r, uint16_t *p) {
    NORM uint32_t b = (r->range >> 11) * *p;
    if (r->code < b) { r->range = b; *p += (2048 - *p) >> 5; return 0; }
    r->range -= b; r->code -= b; *p -= *p >> 5; return 1;
}
BOOT static uint32_t tree(Rc *r, uint16_t *p, int n) { uint32_t m = 1; for (int i = 0; i < n; i++) m = m << 1 | bit(r, p + m); return m - (1u << n); }
BOOT static uint32_t back(Rc *r, uint16_t *p, int n) { uint32_t m = 1, v = 0; for (int i = 0; i < n; i++) { uint32_t b = bit(r, p + m); m = m << 1 | b; v |= b << i; } return v; }
BOOT static uint32_t length(Rc *r, uint16_t *p) { return !bit(r, p) ? tree(r, p + 2, 3) : !bit(r, p + 1) ? 8 + tree(r, p + 10, 3) : 16 + tree(r, p + 18, 8); }

// LZMA with lc=3, lp=0, pb=0.
BOOT static int lzma(const uint8_t *in, uint32_t nin, uint8_t *out, uint32_t n, uint16_t *p) {
    uint16_t *match = p, *rep = p + 12, *rep0 = p + 24, *rep1 = p + 36, *rep2 = p + 48, *rep0long = p + 60, *slot = p + 72, *near_ = p + 328,
        *align = p + 456, *len = p + 472, *replen = p + 746, *lit = p + 1020;
    for (int i = 0; i < 8192; i++) p[i] = 1024;
    Rc rc = { in + 5, in + nin, 0xffffffffu, 0 }, *r = &rc;
    for (int i = 1; i < 5; i++) rc.code = rc.code << 8 | in[i];
    uint32_t at = 0, st = 0, d0 = 0, d1 = 0, d2 = 0, d3 = 0;
    while (at < n) {
        uint32_t l;
        if (!bit(r, match + st)) {
            uint16_t *q = lit + 768 * (at ? out[at - 1] >> 5 : 0); uint32_t m = 1;
            if (st >= 7) { if (d0 >= at) return 0; uint32_t w = out[at - d0 - 1];
                do { uint32_t h = w >> 7 & 1, b; w <<= 1; b = bit(r, q + ((1 + h) << 8) + m); m = m << 1 | b; if (h != b) break; } while (m < 256); }
            while (m < 256) m = m << 1 | bit(r, q + m);
            out[at++] = (uint8_t)m; st = st < 4 ? 0 : st < 10 ? st - 3 : st - 6; continue;
        }
        if (bit(r, rep + st)) {
            if (!at) return 0;
            if (!bit(r, rep0 + st)) {
                if (!bit(r, rep0long + st)) { if (d0 >= at) return 0; out[at] = out[at - d0 - 1]; at++; st = st < 7 ? 9 : 11; continue; }
            } else { uint32_t d;
                if (!bit(r, rep1 + st)) d = d1; else { if (!bit(r, rep2 + st)) d = d2; else { d = d3; d3 = d2; } d2 = d1; }
                d1 = d0; d0 = d; }
            l = length(r, replen); st = st < 7 ? 8 : 11;
        } else {
            d3 = d2; d2 = d1; d1 = d0; l = length(r, len); st = st < 7 ? 7 : 10;
            uint32_t s = tree(r, slot + 64 * (l < 4 ? l : 3), 6); d0 = s;
            if (s >= 4) { int k = (int)(s >> 1) - 1; d0 = (2 | (s & 1)) << k;
                if (s < 14) d0 += back(r, near_ + d0 - s, k);
                else { uint32_t v = 0; for (int i = 0; i < k - 4; i++) { NORM r->range >>= 1; uint32_t b = r->code >= r->range; if (b) r->code -= r->range; v = v << 1 | b; }
                    d0 += v << 4; d0 += back(r, align, 4); } }
        }
        l += 2;
        if (d0 >= at || l > n - at) return 0;
        for (; l; l--, at++) out[at] = out[at - d0 - 1];
    }
    return 1;
}

// Deflate, which is some ten times faster and a tenth bigger: for the code that every run waits for.
typedef struct { uint16_t fast[1024], count[16], sym[288]; } Codes;
typedef struct { const uint8_t *in; uint64_t bits; uint32_t have; } Bits;
static struct { Codes lit, dist; } codes[PARTS];
BOOT static inline void fill(Bits *b) { b->bits |= *(const uint64_t __unaligned *)b->in << b->have; b->in += (63 - b->have) >> 3; b->have |= 56; }
BOOT static inline uint32_t take(Bits *b, uint32_t n) { uint32_t v = (uint32_t)(b->bits & ((1ull << n) - 1)); b->bits >>= n; b->have -= n; return v; }
BOOT static void learn(Codes *c, const uint8_t *len, uint32_t n) {
    uint16_t at[16], code[16]; at[0] = at[1] = code[0] = 0;
    for (int i = 0; i < 16; i++) c->count[i] = 0;
    for (int i = 0; i < 1024; i++) c->fast[i] = 0;
    for (uint32_t i = 0; i < n; i++) c->count[len[i]]++;
    c->count[0] = 0;
    for (int i = 1; i < 16; i++) { code[i] = (uint16_t)((code[i - 1] + c->count[i - 1]) << 1); if (i > 1) at[i] = at[i - 1] + c->count[i - 1]; }
    for (uint32_t i = 0; i < n; i++) {
        uint32_t l = len[i], k, r = 0; if (!l) continue;
        c->sym[at[l]++] = (uint16_t)i; k = code[l]++;
        if (l > 10) continue;
        for (uint32_t j = 0; j < l; j++) r |= (k >> j & 1) << (l - 1 - j);
        for (; r < 1024; r += 1u << l) c->fast[r] = (uint16_t)(i << 4 | l);
    }
}
BOOT static inline uint32_t symbol(Bits *b, const Codes *c) {
    uint32_t e = c->fast[b->bits & 1023];
    if (e) { take(b, e & 15); return e >> 4; }
    int code = 0, first = 0, at = 0;
    for (int l = 1; l < 16; l++) { code |= (int)take(b, 1); int k = c->count[l]; if (code - k < first) return c->sym[at + code - first]; at += k; first = (first + k) << 1; code <<= 1; }
    return 1000;
}
__attribute__((section(".where"))) static const uint8_t order[19] = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 };
BOOT static int inflate(const uint8_t *in, uint8_t *out, uint32_t n, Codes *lit, Codes *dist) {
    Bits bits = { in, 0, 0 }, *b = &bits; uint32_t at = 0, last;
    do {
        uint8_t len[320]; uint32_t nl = 288, nd = 30, i = 0, type;
        fill(b); last = take(b, 1); type = take(b, 2);
        if (type == 0) {
            take(b, b->have & 7); fill(b); uint32_t l = take(b, 16); take(b, 16); if (l > n - at) return 0;
            for (; l; l--) { fill(b); out[at++] = (uint8_t)take(b, 8); }
            continue;
        }
        if (type == 1) for (; i < nl + nd; i++) len[i] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : i < 288 ? 8 : 5;
        else { nl = take(b, 5) + 257; nd = take(b, 5) + 1; uint32_t nc = take(b, 4) + 4;
        for (int k = 0; k < 19; k++) len[k] = 0;
        for (uint32_t k = 0; k < nc; k++) { fill(b); len[order[k]] = (uint8_t)take(b, 3); }
        learn(lit, len, 19);
        while (i < nl + nd) {
            fill(b); uint32_t s = symbol(b, lit), v = 0, k = 1;
            if (s < 16) v = s; else if (s == 16) { if (!i) return 0; v = len[i - 1]; k = 3 + take(b, 2); } else if (s == 17) k = 3 + take(b, 3); else k = 11 + take(b, 7);
            if (i + k > nl + nd) return 0;
            while (k--) len[i++] = (uint8_t)v;
        } }
        learn(dist, len + nl, nd); learn(lit, len, nl);
        for (;;) {
            fill(b); uint32_t s = symbol(b, lit);
            if (s < 256) { if (at >= n) return 0; out[at++] = (uint8_t)s; continue; }
            if (s == 256) break;
            if (s > 285) return 0;
            uint32_t l = s - 254, d; if (s == 285) l = 258; else if (s > 264) { uint32_t k = (s - 261) >> 2; l = ((4 + ((s - 261) & 3)) << k) + 3 + take(b, k); }
            d = symbol(b, dist); if (d > 29) return 0;
            if (d > 3) { uint32_t k = (d >> 1) - 1; d = ((2 + (d & 1)) << k) + take(b, k); }
            d++; if (d > at || l > n - at) return 0;
            if (d >= 8 && l + 8 <= n - at) { uint32_t end = at + l; for (; at < end; at += 8) *(uint64_t __unaligned *)(out + at) = *(const uint64_t __unaligned *)(out + at - d); at = end; }
            else for (; l; l--, at++) out[at] = out[at - d];
        }
    } while (!last);
    return at == n;
}

// Calls and jumps are stored by where they go and not by how far, which packs better; the same steps as in pack.py.
BOOT static void aim(uint8_t *t, uint32_t from, uint32_t to, uint32_t all) {
    for (uint32_t i = from; i + 6 <= to;) {
        uint32_t k = (t[i] & 0xfe) == 0xe8 ? i + 1 : t[i] == 0x0f && (t[i + 1] & 0xf0) == 0x80 ? i + 2 : 0;
        if (!k) { i++; continue; }
        uint32_t a = (uint32_t)t[k] << 24 | t[k + 1] << 16 | t[k + 2] << 8 | t[k + 3], v = a;
        if (a < all) v = a - k; else if (a >= 0u - k) v = a + all;
        t[k] = (uint8_t)v; t[k + 1] = (uint8_t)(v >> 8); t[k + 2] = (uint8_t)(v >> 16); t[k + 3] = (uint8_t)(v >> 24); i = k + 4;
    }
}
// After the sizes come the places in the constants that hold an address, which counts from where the program is loaded.
BOOT static const uint32_t *moves(void) { return (const uint32_t *)((uint8_t *)&__ImageBase + where[2]) + 3 * (where[3] + 1); }
BOOT static void part(uint32_t i) {
    uint8_t *base = (uint8_t *)&__ImageBase, *text = base + where[0]; const uint32_t *size = (const uint32_t *)(base + where[2]); uint32_t at = size[3 * i + 1], n = size[3 * i + 2]; DWORD was;
    if (InterlockedCompareExchange(&state[i], 1, 0)) { while (state[i] != 2) SwitchToThread(); return; }
    const uint8_t *in = (const uint8_t *)(moves() + 1 + *moves());
    for (uint32_t j = 0; j < i; j++) in += size[3 * j];
    if (!(i < where[4] || i == where[3] ? inflate(in, text + at, n, &codes[i].lit, &codes[i].dist) : lzma(in, size[3 * i], text + at, n, chance[i]))) ExitProcess(102);
    if (i < where[3]) aim(text, at, at + n, where[1]);
    else for (uint32_t j = 1; j <= *moves(); j++) *(uint64_t *)(base + moves()[j]) += (uint64_t)base - 0x140000000;
    if (!VirtualProtect(text + at, n, i < where[3] ? PAGE_EXECUTE_READ : PAGE_READONLY, &was)) ExitProcess(102);
    FlushInstructionCache(GetCurrentProcess(), text + at, n);
    state[i] = 2;
}
BOOT static DWORD WINAPI work(void *unused) {
    for (LONG i; (i = InterlockedIncrement(&next) - 1) < (LONG)where[3];) part(i);
    return 0;
}
// Code that is not unpacked yet cannot run: the first try ends here, which unpacks it and tries again.
BOOT static LONG WINAPI touched(EXCEPTION_POINTERS *e) {
    const uint32_t *size = (const uint32_t *)((uint8_t *)&__ImageBase + where[2]); const EXCEPTION_RECORD *r = e->ExceptionRecord;
    if (r->ExceptionCode != EXCEPTION_ACCESS_VIOLATION || r->ExceptionInformation[0] != 8) return EXCEPTION_CONTINUE_SEARCH;
    uint64_t at = r->ExceptionInformation[1] - (uint64_t)&__ImageBase - where[0];
    if (at >= where[1]) return EXCEPTION_CONTINUE_SEARCH;
    uint32_t i = 0; while (at - size[3 * i + 1] >= size[3 * i + 2]) i++;
    part(i);
    return EXCEPTION_CONTINUE_EXECUTION;
}
BOOT void boot(void) {
    if (where[3]) {
        DWORD was; SYSTEM_INFO s; GetSystemInfo(&s); const uint32_t *fixed = (const uint32_t *)((uint8_t *)&__ImageBase + where[2]) + 3 * where[3];
        if (!VirtualProtect((uint8_t *)&__ImageBase + where[0], where[1], PAGE_READWRITE, &was) || !VirtualProtect((uint8_t *)&__ImageBase + where[0] + fixed[1], fixed[2], PAGE_READWRITE, &was) || !AddVectoredExceptionHandler(1, touched)) ExitProcess(102);
        for (DWORD i = 1; i < where[4] && i < s.dwNumberOfProcessors; i++) { HANDLE h = CreateThread(0, 65536, work, 0, STACK_SIZE_PARAM_IS_A_RESERVATION, 0); if (h) CloseHandle(h); }
        part(where[3]);
        for (LONG i; next < (LONG)where[4] && (i = InterlockedIncrement(&next) - 1) < (LONG)where[3];) part(i);
    }
    start();
}
