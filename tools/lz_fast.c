// lz_fast.exe < IN > OUT: packs for tools/unpack.c in a form that unpacks fast. Over and over: a byte with the number of plain bytes (3 bits),
// whether the match is as far back as the last one (1 bit) and its length (4 bits); the plain bytes; how far back, in 2 bytes or 3; and
// after the first byte and the distance what is left of a number that did not fit. Tries every split and takes the shortest.
#include <fcntl.h>
#include <io.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define BOOT
#include "unpack.h"
typedef struct { int cost, run, off, len, was; } Spot;  // the best way to get here: plain bytes since the last match, or the match that ends here
static uint8_t d[1 << 24];
static int head[1 << 16];
static uint8_t *made, *made_at;
static void byte(int b) { *made_at++ = (uint8_t)b; }
static int more(int n, int fits) { return n < fits ? 0 : n < fits + 255 ? 1 : 3; }
static void left(int n, int fits) { if (n < fits) return; n -= fits; if (n < 255) byte(n); else { byte(255); byte(n & 255); byte(n >> 8); } }
static int same(int i, int j, int n) { int l = 0; while (i + l < n && l < 60000 && d[i + l] == d[j + l]) l++; return l; }
int main(void) {
    _setmode(0, _O_BINARY); _setmode(1, _O_BINARY);
    int n = (int)fread(d, 1, sizeof d, stdin), *prev = malloc(4 * (n + 1)); Spot *s = calloc(n + 1, sizeof *s);
    for (int i = 0; i < 1 << 16; i++) head[i] = -1;
    for (int i = 1; i <= n; i++) s[i].cost = 1 << 30;
    for (int i = 0; i < n; i++) {
        Spot a = s[i]; int c = a.cost + 1 + more(a.run + 1, 7) - more(a.run, 7);
        if (c < s[i + 1].cost) s[i + 1] = (Spot){ c, a.run + 1, a.off, 0, a.was };
        if (a.off) for (int m = 2, l = same(i, i - a.off, n); m <= l; m++)
            if ((c = a.cost + 1 + more(m - 2, 15)) < s[i + m].cost) s[i + m] = (Spot){ c, 0, a.off, m, 1 };
        if (i + 4 > n) continue;
        uint32_t h = (d[i] | d[i + 1] << 8 | d[i + 2] << 16) * 2654435761u >> 16; int best = 2;
        for (int j = head[h], t = 0; j >= 0 && t < 1000; j = prev[j], t++) {
            if (i + best >= n || d[j + best] != d[i + best]) continue;
            int l = same(i, j, n), far = i - j < 1 << 15 ? 2 : 3;
            for (int m = best + 1; m <= l; m++) if ((c = a.cost + 1 + far + more(m - 3, 15)) < s[i + m].cost) s[i + m] = (Spot){ c, 0, i - j, m, 0 };
            if (l > best) best = l;
        }
        prev[i] = head[h]; head[h] = i;
    }
    made = made_at = calloc(n + n / 8 + 64, 1);
    // Forward: from each match end (or 0), the plain bytes and then the match.
    int *next = calloc(n + 1, 4);
    for (int i = n; i > 0;) { int m = i, p = s[i].len ? i - s[i].len : i, q = p - (s[p].len ? 0 : s[p].run); next[q] = m; i = q; }
    for (int i = 0; i < n; i = next[i]) {
        int e = next[i], l = s[e].len, p = e - l, run = p - i, fits = s[e].was ? l - 2 : l - 3;
        if (!l) fits = 0;
        byte((run < 7 ? run : 7) << 5 | (l && s[e].was) << 4 | (fits < 15 ? fits : 15)); left(run, 7); memcpy(made_at, d + i, run); made_at += run;
        if (!l) break;
        if (!s[e].was) { int o = s[e].off; byte(o & 255); byte((o >> 8 & 127) | (o >> 15 ? 128 : 0)); if (o >> 15) byte(o >> 15); }
        left(fits, 15);
    }
    uint8_t *back = malloc(n + 64);
    if (!quick(made, back, n) || memcmp(back, d, n)) { fputs("lz_fast: what was packed does not unpack to the same\n", stderr); return 1; }
    fwrite(made, 1, made_at - made, stdout);
    return 0;
}
