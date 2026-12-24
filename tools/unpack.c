// The program's code is stored compressed by tools/pack.py. This is the first thing to run: it unpacks the code on
// several threads at once, makes it read-only again and goes on to start(). It must not call anything outside .boot.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#define BOOT __attribute__((section(".boot"), nothrow))
enum { PARTS = 16 };
// Filled in by tools/pack.py: where the code goes, how much, where the parts are and how many. All 0 when not packed.
__attribute__((section(".where"), used)) volatile const uint32_t where[4] = { 0 };
extern IMAGE_DOS_HEADER __ImageBase;
void start(void);
static volatile LONG next, done, bad;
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
BOOT static DWORD WINAPI work(void *unused) {
    uint8_t *base = (uint8_t *)&__ImageBase, *text = base + where[0]; const uint32_t *size = (const uint32_t *)(base + where[2]); uint32_t n = where[3];
    for (LONG i; (i = InterlockedIncrement(&next) - 1) < (LONG)n;) {
        const uint8_t *in = (const uint8_t *)(size + 2 * n); uint32_t at = 0;
        for (LONG j = 0; j < i; j++) { in += size[2 * j]; at += size[2 * j + 1]; }
        if (!lzma(in, size[2 * i], text + at, size[2 * i + 1], chance[i])) InterlockedIncrement(&bad);
        aim(text, at, at + size[2 * i + 1], where[1]);
        InterlockedIncrement(&done);
    }
    return 0;
}
BOOT void boot(void) {
    uint32_t n = where[3];
    if (n) {
        void *text = (uint8_t *)&__ImageBase + where[0]; DWORD was;
        if (!VirtualProtect(text, where[1], PAGE_READWRITE, &was)) ExitProcess(102);
        SYSTEM_INFO s; GetSystemInfo(&s);
        for (DWORD i = 1; i < n && i < s.dwNumberOfProcessors; i++) { HANDLE h = CreateThread(0, 65536, work, 0, STACK_SIZE_PARAM_IS_A_RESERVATION, 0); if (h) CloseHandle(h); }
        work(0);
        while (done < (LONG)n) SwitchToThread();
        if (bad || !VirtualProtect(text, where[1], PAGE_EXECUTE_READ, &was)) ExitProcess(102);
        FlushInstructionCache(GetCurrentProcess(), text, where[1]);
    }
    start();
}
