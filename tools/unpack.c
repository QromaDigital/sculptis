// The program's code is stored compressed by tools/pack.py. This is the first thing to run: it unpacks the code that
// every run needs on several threads at once and goes on to start(). Parts packed for size, if there are any, stay
// packed until they are first run. It must not call anything outside .boot.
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
static volatile LONG next, state[PARTS];  // 0 packed, 1 being unpacked, 2 ready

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

// What tools/lz.c packs: some twenty times faster and a quarter bigger, for the code that every run waits for.
BOOT static inline uint32_t rest(const uint8_t **in, uint32_t n, uint32_t fits) {
    if (n < fits) return n;
    uint32_t k = *(*in)++; if (k == 255) { k = (*in)[0] | (*in)[1] << 8; *in += 2; }
    return n + k;
}
BOOT static int lz(const uint8_t *in, uint8_t *out, uint32_t n) {
    uint8_t *const from = out, *const end = out + n; uint32_t d = 0;
    for (;;) {
        uint32_t t = *in++, l = rest(&in, t >> 5, 7);
        if (l > (uint32_t)(end - out)) return 0;
        if (l <= 8 && end - out >= 8) *(uint64_t __unaligned *)out = *(const uint64_t __unaligned *)in;
        else {
            uint32_t i = 0;
            for (; i + 8 <= l; i += 8) *(uint64_t __unaligned *)(out + i) = *(const uint64_t __unaligned *)(in + i);
            for (; i < l; i++) out[i] = in[i];
        }
        out += l; in += l;
        if (out == end) return 1;
        if (!(t & 16)) { d = in[0] | (in[1] & 127) << 8; if (in[1] & 128) d |= (uint32_t)*(in++ + 2) << 15; in += 2; }
        l = rest(&in, t & 15, 15) + (t & 16 ? 2 : 3);
        if (!d || d > (uint32_t)(out - from) || l > (uint32_t)(end - out)) return 0;
        if (d >= 8 && (uint32_t)(end - out) >= l + 8) { uint8_t *o = out; for (; o < out + l; o += 8) *(uint64_t __unaligned *)o = *(const uint64_t __unaligned *)(o - d); }
        else for (uint32_t i = 0; i < l; i++) out[i] = (out - d)[i];
        out += l;
        if (out == end) return 1;
    }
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
    int ok;
    if (i < where[4] || i == where[3]) {
        ok = lz(in, text + at, n);
    } else {
        // Temporary 16 KiB LZMA probability table: avoids 1 MiB of static BSS and is released immediately.
        uint16_t *probs = (uint16_t *)VirtualAlloc(0, 16384, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        if (!probs) ExitProcess(102);
        ok = lzma(in, size[3 * i], text + at, n, probs);
        VirtualFree(probs, 0, MEM_RELEASE);
    }
    if (!ok) ExitProcess(102);
    if (i < where[3]) aim(text, at, at + n, where[1]);
    else for (uint32_t j = 1; j <= *moves(); j++) *(uint64_t *)(base + moves()[j]) += (uint64_t)base - 0x140000000;
    if (!VirtualProtect(text + at, n, i < where[3] ? PAGE_EXECUTE_READ : PAGE_READONLY, &was)) ExitProcess(102);
    FlushInstructionCache(GetCurrentProcess(), text + at, n);
    state[i] = 2;
}
BOOT static DWORD WINAPI work(void *unused) {
    (void)unused;
    for (LONG i; next < (LONG)where[4] && (i = InterlockedIncrement(&next) - 1) < (LONG)where[4];) part(i);
    return 0;
}
// Code that is not unpacked yet cannot run: the first try ends here, which unpacks only that part and tries again.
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
        DWORD was; SYSTEM_INFO s; GetSystemInfo(&s);
        const uint32_t *fixed = (const uint32_t *)((uint8_t *)&__ImageBase + where[2]) + 3 * where[3];
        if (!VirtualProtect((uint8_t *)&__ImageBase + where[0], where[1], PAGE_READWRITE, &was) || !VirtualProtect((uint8_t *)&__ImageBase + where[0] + fixed[1], fixed[2], PAGE_READWRITE, &was) || !AddVectoredExceptionHandler(1, touched)) ExitProcess(102);
        DWORD more = s.dwNumberOfProcessors < where[4] ? s.dwNumberOfProcessors : where[4];
        for (DWORD t = 1; t < more; t++) { HANDLE h = CreateThread(0, 65536, work, 0, STACK_SIZE_PARAM_IS_A_RESERVATION, 0); if (h) CloseHandle(h); }
        part(where[3]);
        work(0);
    }
    start();
}
