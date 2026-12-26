// lz.exe < IN > OUT: packs parts of the program for tools/unpack.c, small but quick to unpack.
// IN: the size of the code that is there already, how many parts, the size of each, that code, and the parts. A part can copy from that code
// as if it lay right before it. OUT: the size of the code lengths, the size of each packed part, the code
// lengths and the packed parts. All parts share the code lengths, so that they are read once and a small part is not much worse off.
// A part is a row of steps: some plain bytes, then a copy of what came before. Each step has a sign (how many plain bytes, whether the
// copy is as far back as one of the last three, how long it is), the plain bytes, and how far back when that is new. Signs, plain
// bytes and distances have Huffman codes; what does not fit in them follows as plain bits.
// Finds the cheapest steps for the codes it has, makes new codes for those steps, and so on a few times.
#include <fcntl.h>
#include <io.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define BOOT
#include "unpack.h"
enum { PLAIN = 2 * 256, FARS = 3 * 48, ALL = SIGNS + PLAIN + FARS, ROUNDS = 7 };
typedef struct { float cost; int from, start, off, len, kind, back[3]; } Spot;  // the best way for a copy to end here
typedef struct { int len, off; } Copy;
typedef struct { uint8_t *d; int n; int *first; Copy *copies; } Part;
static float price[ALL]; static int64_t count[ALL]; static uint8_t bits[ALL]; static uint32_t code[ALL];
static uint8_t *out; static uint64_t hold; static int held;
static void put(uint32_t v, int n) { hold |= (uint64_t)v << held; held += n; while (held >= 8) { *out++ = (uint8_t)hold; hold >>= 8; held -= 8; } }
static int log_2(uint32_t v) { return 31 - __builtin_clz(v); }
static int more_bits(int v) { return 4 + log_2(v + 1); }
static void put_more(int v) { int k = log_2(v + 1); put(k, 4); put(v + 1 - (1 << k), k); }
static int sign(int run, int kind, int len) { return (run < 7 ? run : 7) << 6 | kind << 4 | (len - 2 < 15 ? len - 2 : 15); }
static int slot(int off) { int e = log_2(off); return e < 2 ? off - 1 : 2 * e - 1 + (off >> (e - 1) & 1); }
static int slot_bits(int off) { int e = log_2(off); return e < 2 ? 0 : e - 1; }
static int far(int off, int len) { return SIGNS + PLAIN + (len > 4 ? 2 : len > 2 ? 1 : 0) * 48 + slot(off); }
static int known;  // the size of that code
static int same(const uint8_t *d, int i, int j, int n) { int l = 0, most = j < known ? known - j : 32000; while (i + l < n && l < most && d[i + l] == d[j + l]) l++; return l; }
// Plain bytes have two codes: one for the first after a copy.
static float plain(const uint8_t *d, int i) { return price[SIGNS + 256 + d[i]]; }

// For each place the nearest copy of each length: those that are longer than all nearer ones.
static void look(Part *p) {
    static int head[1 << 16]; int n = p->n, *prev = malloc(4 * (n + 1)), all = 0, room = 8 * n + 64; const uint8_t *d = p->d;
    static int two[1 << 16];
    memset(head, -1, sizeof head); memset(two, -1, sizeof two); p->first = malloc(4 * (n + 2)); p->copies = malloc(sizeof(Copy) * room);
    for (int i = 0; i < n; i++) {
        p->first[i] = all; if (i < known) { if (i + 3 <= known) { uint32_t h = (d[i] | d[i + 1] << 8 | d[i + 2] << 16) * 2654435761u >> 16; prev[i] = head[h]; head[h] = i; } continue; } if (all + 300 > room) p->copies = realloc(p->copies, sizeof(Copy) * (room *= 2));
        if (i + 3 > n) continue;
        int best = 1, t2 = d[i] | d[i + 1] << 8;
        if (two[t2] >= 0 && i - two[t2] < 512) { best = 2; p->copies[all++] = (Copy){ 2, i - two[t2] }; } two[t2] = i;
        if (best < 2) best = 2;
        uint32_t h = (d[i] | d[i + 1] << 8 | d[i + 2] << 16) * 2654435761u >> 16;
        for (int j = head[h], t = 0; j >= 0 && t < 4000 && all - p->first[i] < 250; j = prev[j], t++) {
            if (i + best >= n || d[j + best] != d[i + best]) continue;
            int l = same(d, i, j, n); if (l > best) p->copies[all++] = (Copy){ best = l, i - j };
        }
        prev[i] = head[h]; head[h] = i;
    }
    p->first[n] = all; free(prev);
}
static Spot *spots;
static void reach(int at, Spot s) { if (s.cost < spots[at].cost) spots[at] = s; }
static void copy(Part *p, int i, int from, float cost, int run, int kind, int off, int low, int len) {
    const int *b = spots[from].back; Spot s = { 0, from, i, off, 0, kind };
    if (kind == 0) { s.back[0] = off; s.back[1] = b[0]; s.back[2] = b[1]; }
    else { s.back[0] = off; s.back[1] = kind == 1 ? b[1] : b[0]; s.back[2] = kind == 3 ? b[1] : b[2]; }
    int extra = slot_bits(off);
    for (int l = low; l <= len; l++) {
        if (l > 80 && l < len - 2) l = len - 2;
        s.cost = cost + price[sign(run, kind, l)] + (l >= 17 ? more_bits(l - 17) : 0) + (kind ? 0 : price[far(off, l)] + extra); s.len = l;
        reach(i + l, s);
    }
}
// The cheapest steps with the prices as they are; counts the codes they use, and writes them if asked.
static int step_through(Part *p, int write) {
    int n = p->n; const uint8_t *d = p->d; uint8_t *start = out;
    float *sum = malloc(sizeof(float) * (n + 1)); sum[known] = 0;
    for (int i = known; i < n; i++) sum[i + 1] = sum[i] + plain(d, i);
    spots = realloc(spots, sizeof(Spot) * (n + 1));
    for (int i = known; i <= n; i++) spots[i].cost = 1e30f;
    spots[known] = (Spot){ 0, -1, 0, 0, 0, 0, { 1, 1, 1 } };
    int low = -1; float low_cost = 1e30f;  // the best place at least 7 back
#define FIRST(j) ((j) < n ? price[SIGNS + d[j]] - plain(d, j) : 0)
    for (int i = known; i < n; i++) {
        if (i >= known + 7) { int j = i - 7; float c = spots[j].cost - sum[j] + FIRST(j); if (c <= low_cost - (low >= 0 && j - low > 64 ? 1 : 0)) { low_cost = c; low = j; } }
        for (int r = 0; r < 8; r++) {
            int j = r < 7 ? i - r : low; if (j < known || spots[j].cost > 1e29f) continue;
            int run = i - j; float c = spots[j].cost + (run ? sum[i] - sum[j] + FIRST(j) : 0) + (run >= 7 ? more_bits(run - 7) : 0);
            for (int k = 0; k < 3; k++) {
                int off = spots[j].back[k]; if (off > i || (k && off == spots[j].back[k - 1])) continue;
                int l = same(d, i, i - off, n); if (l >= 2) copy(p, i, j, c, run, k + 1, off, 2, l);
            }
            int from = 2; for (int k = p->first[i]; k < p->first[i + 1]; k++) { Copy m = p->copies[k]; copy(p, i, j, c, run, 0, m.off, from, m.len); from = m.len + 1; }
        }
    }
    int end = -1; float best = 1e30f;
    for (int j = n; j >= known && j > n - 3000; j--) if (spots[j].cost < 1e29f) {
        int run = n - j; float c = spots[j].cost + (run ? sum[n] - sum[j] + FIRST(j) + price[sign(run, 0, 2)] + (run >= 7 ? more_bits(run - 7) : 0) : 0);
        if (c < best) { best = c; end = j; }
    }
    int *next = malloc(4 * (n + 1)); next[end] = -1;
    for (int i = end; i > known;) { int j = spots[i].from; next[j] = i; i = j; }
#define CODE(s) { int s_ = (s); if (write) put(code[s_], bits[s_]); else count[s_]++; }
    for (int i = known; i < n;) {
        int e = next[i], stop = e < 0 ? n : spots[e].start, run = stop - i;
        CODE(e < 0 ? sign(run, 0, 2) : sign(run, spots[e].kind, spots[e].len)) if (write && run >= 7) put_more(run - 7);
        for (int k = i; k < stop; k++) CODE(SIGNS + (k > i) * 256 + d[k])
        if (e < 0) break;
        int off = spots[e].off, l = spots[e].len;
        if (!spots[e].kind) { CODE(far(off, l)) if (write) put(off & ((1u << slot_bits(off)) - 1), slot_bits(off)); }
        if (write && l >= 17) put_more(l - 17);
        i = e;
    }
    if (write) { if (held) put(0, 8 - held); held = 0; hold = 0; }
    free(sum); free(next); return (int)(out - start);
}
// Huffman code lengths of at most MOST: the counts are flattened until they fit.
static void lengths(int from, int n) {
    for (int64_t add = 0;; add = add ? add * 2 : 1) {
        int64_t w[1024]; int up[1024], live[512], k = 0, all = 0;
        for (int i = 0; i < n; i++) if (count[from + i]) { w[k] = count[from + i] + add; live[k++] = i; }
        memset(bits + from, 0, n); if (!k) return; if (k == 1) { bits[from + live[0]] = 1; return; }
        all = k; int used[1024] = { 0 };
        for (int left = k; left > 1; left--) {
            int a = -1, b = -1;
            for (int i = 0; i < all; i++) if (!used[i]) { if (a < 0 || w[i] < w[a]) { b = a; a = i; } else if (b < 0 || w[i] < w[b]) b = i; }
            used[a] = used[b] = 1; w[all] = w[a] + w[b]; up[a] = up[b] = all++;
        }
        int deep = 0; up[all - 1] = -1;
        for (int i = 0; i < k; i++) { int l = 0; for (int j = i; up[j] >= 0; j = up[j]) l++; bits[from + live[i]] = l; if (l > deep) deep = l; }
        if (deep <= MOST) return;
    }
}
static void codes(int from, int n) {
    uint32_t at = 0;
    for (int l = 1; l <= MOST; l++) for (int i = 0; i < n; i++) if (bits[from + i] == l) {
        uint32_t r = 0; for (int b = 0; b < l; b++) r |= (at >> (MOST - 1 - b) & 1) << b;
        code[from + i] = r; at += 1u << (MOST - l);
    }
}
static const int groups[][2] = { { 0, SIGNS }, { SIGNS, 256 }, { SIGNS + 256, 256 }, { SIGNS + PLAIN, 48 }, { SIGNS + PLAIN + 48, 48 }, { SIGNS + PLAIN + 96, 48 } };
int main(void) {
    _setmode(0, _O_BINARY); _setmode(1, _O_BINARY);
    int n = 0; fread(&known, 4, 1, stdin); fread(&n, 4, 1, stdin); Part *p = calloc(n, sizeof *p); int *size = malloc(4 * (n + 1)); int64_t all = 0;
    for (int i = 0; i < n; i++) { fread(&p[i].n, 4, 1, stdin); all += p[i].n; }
    uint8_t *code_there = malloc(known + 1); if (fread(code_there, 1, known, stdin) != (size_t)known) return 1;
    for (int i = 0; i < n; i++) {
        p[i].d = malloc(known + p[i].n + 1); memcpy(p[i].d, code_there, known);
        if (fread(p[i].d + known, 1, p[i].n, stdin) != (size_t)p[i].n) return 1; p[i].n += known; look(p + i);
    }
    for (int i = 0; i < ALL; i++) price[i] = i < SIGNS ? 6 + (i >> 6) * .5f : i < SIGNS + PLAIN ? 6.5f : 4;
    uint8_t *space = malloc(2 * all + 4096);
    for (int r = 0;; r++) {
        memset(count, 0, sizeof count);
        for (int i = 0; i < n; i++) step_through(p + i, 0);
        for (int g = 0; g < 6; g++) {
            int from = groups[g][0], m = groups[g][1]; double sum = 0;
            for (int i = 0; i < m; i++) sum += count[from + i];
            lengths(from, m); codes(from, m);
            for (int i = from; i < from + m; i++) price[i] = !count[i] ? 13 : r < ROUNDS - 2 ? (float)-log2(count[i] / sum) : bits[i];
        }
        if (r == ROUNDS) break;
    }
    // The steps that were counted last are found again only if the prices are the same: what has no code by now must not be used.
    for (int i = 0; i < ALL; i++) price[i] = bits[i] ? bits[i] : 1e9f;
    // Code lengths: 4 bits each; 0 is followed by how many more there are, 15 of those by another count.
    out = space; for (int i = 0; i < ALL;) { put(bits[i], 4); if (bits[i++]) continue; int k = 0; while (i < ALL && !bits[i]) i++, k++; for (; k >= 15; k -= 15) put(15, 4); put(k, 4); }
    if (held) put(0, 8 - held); held = 0; hold = 0; size[0] = (int)(out - space);
    for (int i = 0; i < n; i++) size[i + 1] = step_through(p + i, 1);
    memset(out, 0, 16); static uint16_t t[TABLES * TABLE]; const uint8_t *in = tables(space, t); uint8_t *back = malloc(all + 64);
    for (int i = 0; i < n; in += size[++i]) {
        small(in, back, p[i].n - known, t, code_there + known);
        if (memcmp(back, p[i].d + known, p[i].n - known)) { fputs("lz: what was packed does not unpack to the same\n", stderr); return 1; }
    }
    fwrite(size, 4, n + 1, stdout); fwrite(space, 1, out - space, stdout); return 0;
}
