// The program's code is stored compressed by tools/pack.py. This is the first thing to run: it unpacks the code that
// every run needs on several threads at once and goes on to start(). The rest is packed for size and stays packed until it is
// first run. It must not call anything outside .boot.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#define BOOT __attribute__((section(".boot"), nothrow))
enum { PARTS = 128, PROBS = 1020 + 768 * 16 };
#define SMALL BOOT __attribute__((minsize, noinline))
// Filled in by tools/pack.py: where the code is and its size, where the packed parts are and how many, how much of the code is
// not packed, how many parts every run needs, and where those that many runs need end. After the code come the constants.
__attribute__((section(".where"), used)) volatile const uint32_t where[7] = { 0 };
#define SIZES ((const uint32_t *)((uint8_t *)&__ImageBase + where[2]))
extern IMAGE_DOS_HEADER __ImageBase;
void start(void);
static volatile LONG state[PARTS];  // 0 packed, 1 being unpacked, 2 ready; of parts unpacked together, only the first

// LZMA with lc=4, lp=0, pb=0. The state is in plain variables, and the bits of literals and lengths are read without branches
// (they are close to random), which makes it about twice as fast.
#define NORM if (range < 1u << 24) { range <<= 8; code = code << 8 | *in++; }
#define PICK(c, a, b) (__builtin_unpredictable(c) ? (a) : (b))
#define BIT(P, m) { NORM uint32_t p_ = (P)[m], low = (range >> 11) * p_, left = code - low, more = range - low; int one = code >= low; \
    range = PICK(one, more, low); code = PICK(one, left, code); (P)[m] = (uint16_t)(p_ + ((int32_t)(PICK(one, 31, 2048) - p_) >> 5)); m = m + m + (uint32_t)one; }
#define IS(P) ({ NORM uint32_t p_ = *(P), low = (range >> 11) * p_; int one = code >= low; \
    if (one) { range -= low; code -= low; *(P) = (uint16_t)(p_ - (p_ >> 5)); } else { range = low; *(P) = (uint16_t)(p_ + ((2048 - p_) >> 5)); } one; })
#define LENGTH(P, l) { uint16_t *q_ = (P); uint32_t m = 1; \
    if (!IS(q_)) { BIT(q_ + 2, m) BIT(q_ + 2, m) BIT(q_ + 2, m) l = m - 8; } \
    else if (!IS(q_ + 1)) { BIT(q_ + 10, m) BIT(q_ + 10, m) BIT(q_ + 10, m) l = m; } \
    else { while (m < 256) BIT(q_ + 18, m) l = m - 240; } }
BOOT static int lzma(const uint8_t *in, uint32_t nin, uint8_t *out, uint32_t n, uint16_t *p) {
    uint16_t *match = p, *rep = p + 12, *rep0 = p + 24, *rep1 = p + 36, *rep2 = p + 48, *rep0long = p + 60, *slot = p + 72, *near_ = p + 328,
        *align = p + 456, *len = p + 472, *replen = p + 746, *lit = p + 1020;
    for (int i = 0; i < PROBS; i++) p[i] = 1024;
    const uint8_t *const stop = in + nin;
    uint32_t range = 0xffffffffu, code = 0;
    for (int i = 1; i < 5; i++) code = code << 8 | in[i];
    in += 5;
    uint32_t at = 0, st = 0, d0 = 0, d1 = 0, d2 = 0, d3 = 0;
    while (at < n) {
        uint32_t l;
        if (in > stop) return 0;
        if (!IS(match + st)) {
            uint16_t *q = lit + 768 * (at ? out[at - 1] >> 4 : 0); uint32_t m = 1;
            if (st >= 7) { if (d0 >= at) return 0; uint32_t w = out[at - d0 - 1], off = 256;
                do { w <<= 1; uint32_t h = w & off; uint16_t *z = q + off + h; BIT(z, m) off = (m & 1) ? h : off & ~h; } while (m < 256); }
            else { BIT(q, m) BIT(q, m) BIT(q, m) BIT(q, m) BIT(q, m) BIT(q, m) BIT(q, m) BIT(q, m) }
            out[at++] = (uint8_t)m; st = st < 4 ? 0 : st < 10 ? st - 3 : st - 6; continue;
        }
        if (IS(rep + st)) {
            if (!at) return 0;
            if (!IS(rep0 + st)) {
                if (!IS(rep0long + st)) { if (d0 >= at) return 0; out[at] = out[at - d0 - 1]; at++; st = st < 7 ? 9 : 11; continue; }
            } else { uint32_t d;
                if (!IS(rep1 + st)) d = d1; else { if (!IS(rep2 + st)) d = d2; else { d = d3; d3 = d2; } d2 = d1; }
                d1 = d0; d0 = d; }
            LENGTH(replen, l) st = st < 7 ? 8 : 11;
        } else {
            d3 = d2; d2 = d1; d1 = d0; LENGTH(len, l) st = st < 7 ? 7 : 10;
            uint16_t *q = slot + 64 * (l < 4 ? l : 3); uint32_t s = 1;
            BIT(q, s) BIT(q, s) BIT(q, s) BIT(q, s) BIT(q, s) BIT(q, s)
            s -= 64; d0 = s;
            if (s >= 4) { int k = (int)(s >> 1) - 1; d0 = (2 | (s & 1)) << k;
                uint16_t *t = align; int nb = 4;
                if (s < 14) { t = near_ + d0 - s; nb = k; }
                else { uint32_t v = 0; for (int i = 0; i < k - 4; i++) { NORM range >>= 1; uint32_t b = code >= range; code -= range & (0u - b); v = v << 1 | b; } d0 += v << 4; }
                uint32_t m = 1; for (int i = 0; i < nb; i++) { BIT(t, m) d0 += (m & 1) << i; } }
        }
        l += 2;
        if (d0 >= at || l > n - at) return 0;
        uint8_t *o = out + at; const uint8_t *f = o - d0 - 1; at += l;
        if (d0 >= 7 && n - at >= 8) { for (int32_t k = (int32_t)l; k > 0; k -= 8, o += 8, f += 8) *(uint64_t __unaligned *)o = *(const uint64_t __unaligned *)f; }
        else for (; l; l--) *o++ = *f++;
    }
    return 1;
}

// What tools/lz.c packs: some twenty times faster and a quarter bigger, for the code that every run waits for.
BOOT static inline uint32_t rest(const uint8_t **in, uint32_t n, uint32_t fits) {
    if (__builtin_expect(n < fits, 1)) return n;
    uint32_t k = *(*in)++; if (__builtin_expect(k == 255, 0)) { k = (*in)[0] | (*in)[1] << 8; *in += 2; }
    return n + k;
}
BOOT static int lz(const uint8_t *in, uint8_t *out, uint32_t n) {
    uint8_t *const from = out, *const end = out + n, *const safe = n > 32 ? end - 32 : out;
    uint32_t d = 0;
    while (out < safe) {
        uint32_t t = *in++;
        uint32_t l = t >> 5;
        if (__builtin_expect(l < 7, 1)) {
            *(uint64_t __unaligned *)out = *(const uint64_t __unaligned *)in;
            out += l; in += l;
        } else {
            l = rest(&in, l, 7);
            if (__builtin_expect(l > (uint32_t)(end - out), 0)) return 0;
            if (l <= 16 && out + 16 <= end) {
                *(uint64_t __unaligned *)out = *(const uint64_t __unaligned *)in;
                *(uint64_t __unaligned *)(out + 8) = *(const uint64_t __unaligned *)(in + 8);
            } else {
                uint32_t i = 0;
                for (; i + 8 <= l; i += 8) *(uint64_t __unaligned *)(out + i) = *(const uint64_t __unaligned *)(in + i);
                for (; i < l; i++) out[i] = in[i];
            }
            out += l; in += l;
            if (out >= safe) { if (out == end) return 1; goto tail_match; }
        }
        if (!(t & 16)) {
            uint32_t b0 = in[0], b1 = in[1];
            d = b0 | (b1 & 127) << 8;
            in += 2;
            if (__builtin_expect(b1 & 128, 0)) d |= (uint32_t)(*in++) << 15;
        }
        l = t & 15;
        if (__builtin_expect(l < 15, 1)) {
            l += (t & 16) ? 2 : 3;
            const uint8_t *src = out - d;
            if (__builtin_expect(d >= 8, 1)) {
                *(uint64_t __unaligned *)out = *(const uint64_t __unaligned *)src;
                if (l > 8) {
                    *(uint64_t __unaligned *)(out + 8) = *(const uint64_t __unaligned *)(src + 8);
                    if (l > 16) *(uint64_t __unaligned *)(out + 16) = *(const uint64_t __unaligned *)(src + 16);
                }
            } else if (d == 1) {
                uint64_t fill = (uint64_t)src[0] * 0x0101010101010101ULL;
                *(uint64_t __unaligned *)out = fill;
                if (l > 8) {
                    *(uint64_t __unaligned *)(out + 8) = fill;
                    if (l > 16) *(uint64_t __unaligned *)(out + 16) = fill;
                }
            } else {
                for (uint32_t i = 0; i < l; i++) out[i] = src[i];
            }
            out += l;
            continue;
        }
        l = rest(&in, l, 15) + ((t & 16) ? 2 : 3);
        if (!d || d > (uint32_t)(out - from) || l > (uint32_t)(end - out)) return 0;
        if (d >= 8 && (uint32_t)(end - out) >= l + 8) {
            uint8_t *o = out, *oe = out + l;
            for (; o < oe; o += 8) *(uint64_t __unaligned *)o = *(const uint64_t __unaligned *)(o - d);
        } else if (d == 1 && (uint32_t)(end - out) >= l + 8) {
            uint64_t fill = (uint64_t)out[-1] * 0x0101010101010101ULL;
            uint8_t *o = out, *oe = out + l;
            for (; o < oe; o += 8) *(uint64_t __unaligned *)o = fill;
        } else {
            for (uint32_t i = 0; i < l; i++) out[i] = (out - d)[i];
        }
        out += l;
    }
    for (;;) {
        if (out == end) return 1;
        uint32_t t = *in++, l = rest(&in, t >> 5, 7);
        if (l > (uint32_t)(end - out)) return 0;
        for (uint32_t i = 0; i < l; i++) out[i] = in[i];
        out += l; in += l;
        if (out == end) return 1;
    tail_match:
        if (!(t & 16)) { d = in[0] | (in[1] & 127) << 8; if (in[1] & 128) d |= (uint32_t)*(in++ + 2) << 15; in += 2; }
        l = rest(&in, t & 15, 15) + (t & 16 ? 2 : 3);
        if (!d || d > (uint32_t)(out - from) || l > (uint32_t)(end - out)) return 0;
        for (uint32_t i = 0; i < l; i++) out[i] = (out - d)[i];
        out += l;
    }
}

// Calls, and in the parts packed for size also jumps and the places of constants, are stored by where they go and not by
// how far, which packs better; the same steps as in pack.py. What is looked at to decide lies before what is changed.
BOOT static inline uint32_t aimed(uint8_t *t, uint32_t k, uint32_t all) {
    uint32_t a = __builtin_bswap32(*(const uint32_t __unaligned *)(t + k)), v = a;
    if (a < all) v = a - k; else if (a >= 0u - k) v = a + all;
    *(uint32_t __unaligned *)(t + k) = v;
    return k + 4;
}
BOOT static void aim_calls(uint8_t *t, uint32_t from, uint32_t to, uint32_t all) {
    uint32_t i = from + 4;
    while (i + 13 <= to) {
        uint64_t w = *(const uint64_t __unaligned *)(t + i), a = (w & 0xfefefefefefefefeULL) ^ 0xe8e8e8e8e8e8e8e8ULL;
        uint64_t m = (a - 0x0101010101010101ULL) & ~a & 0x8080808080808080ULL;
        if (!m) { i += 8; continue; }
        i += (uint32_t)(__builtin_ctzll(m) >> 3);
        i = aimed(t, i + 1, all);
    }
    while (i + 5 <= to) if ((t[i] & 0xfe) == 0xe8) i = aimed(t, i + 1, all); else i++;
}
BOOT static void aim_all(uint8_t *t, uint32_t from, uint32_t to, uint32_t all) {
    uint32_t i = from + 4;
    while (i + 5 <= to) {
        uint32_t x = t[i], lim = 0;
        if ((x & 0xc7) == 5) { uint32_t b = t[i - 1]; if (b == 0x8d || b == 0x8b || b == 0x89 || t[i - 3] == 0xc5 || t[i - 4] == 0xc4) lim = all + 0x40000; }
        else if ((x & 0xfe) == 0xe8 || ((x & 0xf0) == 0x80 && t[i - 1] == 0x0f)) lim = all;
        i = lim ? aimed(t, i + 1, lim) : i + 1;
    }
}
// After the sizes come the places in the constants that hold an address, which counts from where the program is loaded.
SMALL static const uint32_t *moves(void) { return (const uint32_t *)((uint8_t *)&__ImageBase + where[2]) + 3 * (where[3] + 1); }
SMALL static const uint8_t *chunk_in(uint32_t i) {
    const uint32_t *size = SIZES; const uint8_t *in = (const uint8_t *)(moves() + 1 + *moves());
    for (uint32_t j = 0; j < i; j++) in += size[3 * j] & 0x7fffffffu;
    return in;
}
SMALL static void one(uint32_t i) {
    uint8_t *base = (uint8_t *)&__ImageBase, *text = base + where[0]; const uint32_t *size = SIZES + 3 * i, all = where[1];
    uint32_t small = size[0] >> 31, len = size[0] & 0x7fffffffu, at = size[1], n = size[2]; const uint8_t *in = chunk_in(i);
    if (small) {
        uint16_t *probs = (uint16_t *)VirtualAlloc(0, PROBS * sizeof(uint16_t), MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        if (!probs || !lzma(in, len, text + at, n, probs)) ExitProcess(102);
        VirtualFree(probs, 0, MEM_RELEASE);
        aim_all(text, at, at + n, all);
    } else {
        if (!lz(in, text + at, n)) ExitProcess(102);
        if (i < where[3]) aim_calls(text, at, at + n, all);
        else for (uint32_t j = 1; j <= *moves(); j++) *(uint64_t *)(base + moves()[j]) += (uint64_t)base - 0x140000000;
    }
    VirtualUnlock((void *)in, len);  // not read again: this takes it out of the memory in use
}
SMALL static DWORD WINAPI some(LPVOID arg) {
    for (uint32_t i = (uint32_t)(uintptr_t)arg & 0xffff, end = (uint32_t)(uintptr_t)arg >> 16; i < end; i++) one(i);
    return 0;
}
// Unpacks the parts from a up to b, each on a thread of its own, and those from c up to d together on one more.
SMALL static void unpack(uint32_t a, uint32_t b, uint32_t c, uint32_t d) {
    HANDLE th[16]; uint32_t nt = 0;
    for (uint32_t i = a + 1; i <= b; i++) {
        LPVOID arg = (LPVOID)(uintptr_t)(i < b ? i | (i + 1) << 16 : c | d << 16);
        if (i == b && c == d) break;
        HANDLE h = nt < 16 ? CreateThread(0, 65536, some, arg, STACK_SIZE_PARAM_IS_A_RESERVATION, 0) : 0;
        if (h) th[nt++] = h; else some(arg);
    }
    one(a);
    if (nt) WaitForMultipleObjects(nt, th, TRUE, INFINITE);
    while (nt) CloseHandle(th[--nt]);
}
SMALL static void protect(uint32_t a, uint32_t b, DWORD how) {
    const uint32_t *size = SIZES; uint8_t *from = (uint8_t *)&__ImageBase + where[0] + size[3 * a + 1]; DWORD was;
    uint32_t n = size[3 * b - 2] + size[3 * b - 1] - size[3 * a + 1];
    if (!VirtualProtect(from, n, how, &was)) ExitProcess(102);
    if (how == PAGE_EXECUTE_READ) FlushInstructionCache(GetCurrentProcess(), from, n);
}
SMALL static void group(uint32_t a, uint32_t b) {
    if (InterlockedCompareExchange(&state[a], 1, 0)) { while (state[a] != 2) SwitchToThread(); return; }
    protect(a, b, PAGE_READWRITE);
    unpack(a, b, 0, 0);
    protect(a, b, a < where[3] ? PAGE_EXECUTE_READ : PAGE_READONLY);
    state[a] = 2;
}
// Whether the command line is `--version` or `-V`, which needs next to no code (without text in quotes, as that is a constant).
SMALL static int is_version(void) {
    const char *s = GetCommandLineA(); char end = ' ';
    if (*s == '"') { s++; end = '"'; }
    while (*s && *s != end) s++;
    if (*s) s++;
    while (*s == ' ' || *s == '\t') s++;
    if (s[0] != '-') return 0;
    if (s[1] == 'V') return s[2] <= ' ';
    return s[1] == '-' && s[2] == 'v' && s[3] == 'e' && s[4] == 'r' && s[5] == 's' && s[6] == 'i' && s[7] == 'o' && s[8] == 'n' && s[9] <= ' ';
}
// Code that is not unpacked yet cannot run or be read: the first try ends here, which unpacks it and goes on.
SMALL static LONG WINAPI touched(EXCEPTION_POINTERS *e) {
    const uint32_t *size = SIZES; const EXCEPTION_RECORD *r = e->ExceptionRecord;
    if (r->ExceptionCode != EXCEPTION_ACCESS_VIOLATION || r->ExceptionInformation[0] == 1) return EXCEPTION_CONTINUE_SEARCH;
    uint64_t at = r->ExceptionInformation[1] - (uint64_t)&__ImageBase - where[0];
    if (at < where[4] || at >= where[1]) return EXCEPTION_CONTINUE_SEARCH;
    uint32_t i = 0, end; while (at - size[3 * i + 1] >= size[3 * i + 2]) i++;
    // What every run needs and what many need are each unpacked all at once, on several threads; the rest one by one.
    if (i < where[5]) { i = 0; end = where[5]; } else if (i < where[6]) { i = where[5]; end = where[6]; } else end = i + 1;
    if (state[i] == 2) return EXCEPTION_CONTINUE_SEARCH;
    group(i, end);
    return EXCEPTION_CONTINUE_EXECUTION;
}
SMALL void boot(void) {
    uint32_t n = where[3], hot = where[5];
    if (n) {
        protect(0, n, PAGE_NOACCESS);
        if (!AddVectoredExceptionHandler(1, touched)) ExitProcess(102);
        if (is_version()) { group(n, n + 1); group(n - 1, n); }
        else {
            // The code that every run needs, and on one more thread the end of the code and the constants.
            state[0] = state[n - 1] = state[n] = 1;
            protect(0, hot, PAGE_READWRITE); protect(n - 1, n, PAGE_READWRITE); protect(n, n + 1, PAGE_READWRITE);
            unpack(0, hot, n - 1, n + 1);
            protect(0, hot, PAGE_EXECUTE_READ); protect(n - 1, n, PAGE_EXECUTE_READ); protect(n, n + 1, PAGE_READONLY);
            state[0] = state[n - 1] = state[n] = 2;
        }
    }
    start();
}
