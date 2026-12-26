// The two forms in which the program is packed. The packers use this too, to check what they made.
// What tools/lz.c packs: see there. The tables give for the next 11 bits what they mean and how many of them it takes.
enum { MOST = 11, SIGNS = 512, TABLE = 1 << MOST, TABLES = 6 };
#define FILL { b |= *(const uint64_t __unaligned *)in << k; in += (63 - k) >> 3; k |= 56; }
#define SKIP(n) { uint32_t s_ = (n); b >>= s_; k -= s_; }
#define NEXT(v, t) uint32_t v = (t)[b & (TABLE - 1)]; SKIP(v & 15) v >>= 4;
#define MORE(v) { uint32_t m_ = b & 15; SKIP(4) v += (uint32_t)(b & ((1u << m_) - 1)) + (1u << m_) - 1; SKIP(m_) }
BOOT static const uint8_t *tables(const uint8_t *in, uint16_t *t) {
    uint8_t bits[SIGNS + 512 + 3 * 48]; uint32_t n = 0, half = 0;
#define HALF (half++ & 1 ? *in++ >> 4 : *in & 15)
    while (n < sizeof bits) {
        uint32_t l = HALF; bits[n++] = (uint8_t)l; if (l) continue;
        uint32_t k; do { k = HALF; for (uint32_t i = 0; i < k; i++) bits[n++] = 0; } while (k == 15);
    }
    const uint8_t *from = bits;
    for (uint32_t g = 0; g < TABLES; g++, t += TABLE) {
        uint32_t m = g ? g < 3 ? 256 : 48 : SIGNS, at = 0;
        for (uint32_t l = 1; l <= MOST; l++) for (uint32_t i = 0; i < m; i++) if (from[i] == l) {
            // Codes are read from the lowest bit up, so they count up with their bits turned round.
            for (uint32_t j = at; j < TABLE; j += 1u << l) t[j] = (uint16_t)(i << 4 | l);
            uint32_t bit = 1u << (l - 1); while (at & bit) { at ^= bit; bit >>= 1; } at |= bit;
        }
        from += m;
    }
    return in + (half & 1);
}
// A copy from before the start of the part is from the code that every run has, which ends at known.
BOOT static void small(const uint8_t *in, uint8_t *out, uint32_t n, const uint16_t *t, const uint8_t *known) {
    uint8_t *const start = out, *const end = out + n; uint64_t b = 0; uint32_t k = 0, d0 = 1, d1 = 1, d2 = 1;
    const uint16_t *const first = t + TABLE, *const plain = t + 2 * TABLE, *const wide = t + 3 * TABLE;
    for (;;) {
        FILL
        NEXT(s, t)
        uint32_t run = s >> 6, kind = s >> 4 & 3, len = (s & 15) + 2;
        if (run) {
            if (__builtin_expect(run == 7, 0)) { MORE(run) FILL }
            NEXT(c, first) *out++ = (uint8_t)c;
            while (--run) { if (__builtin_expect(k < MOST, 0)) FILL NEXT(c, plain) *out++ = (uint8_t)c; }
            if (out >= end) return;
            FILL
        }
        uint32_t d;
        if (!kind) {
            NEXT(e, wide + (len > 4 ? 2 * TABLE : len > 2 ? TABLE : 0))
            if (e < 3) d = e + 1;
            else { uint32_t x = (e + 1) >> 1; d = (2 | (~e & 1)) << (x - 1); d |= (uint32_t)b & ((1u << (x - 1)) - 1); SKIP(x - 1) }
            d2 = d1; d1 = d0; d0 = d;
        } else if (kind == 1) d = d0;
        else { d = kind == 2 ? d1 : d2; if (kind == 3) d2 = d1; d1 = d0; d0 = d; }
        if (__builtin_expect(len == 17, 0)) MORE(len)
        const uint8_t *from = out - d; uint8_t *o = out; out += len;
        if (from < start) from = known - (start - from);
        if (__builtin_expect(d >= 8 && end - out >= 24, 1)) {
            // Copies of up to 24 bytes, nearly all, without a loop.
            *(uint64_t __unaligned *)o = *(const uint64_t __unaligned *)from; *(uint64_t __unaligned *)(o + 8) = *(const uint64_t __unaligned *)(from + 8);
            *(uint64_t __unaligned *)(o + 16) = *(const uint64_t __unaligned *)(from + 16);
            for (o += 24, from += 24; o < out; o += 8, from += 8) *(uint64_t __unaligned *)o = *(const uint64_t __unaligned *)from;
        } else while (o < out) *o++ = *from++;
        if (out >= end) return;
    }
}

// What tools/lz_fast.c packs: twice as fast and a sixth bigger, for the code that every run waits for.
BOOT static inline uint32_t rest(const uint8_t **in, uint32_t n, uint32_t fits) {
    if (__builtin_expect(n < fits, 1)) return n;
    uint32_t k = *(*in)++; if (__builtin_expect(k == 255, 0)) { k = (*in)[0] | (*in)[1] << 8; *in += 2; }
    return n + k;
}
BOOT static int quick(const uint8_t *in, uint8_t *out, uint32_t n) {
    uint8_t *const from = out, *const end = out + n, *const safe = n > 32 ? end - 32 : out;
    uint32_t d = 0, t;
    while (out < safe) {
        t = *in++;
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
        t = *in++; uint32_t l = rest(&in, t >> 5, 7);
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
