// The web build's side of src/host.blood: memory, files in memory, and one request at a time from the page.
typedef __SIZE_TYPE__ size_t; typedef unsigned char uint8_t; typedef int int32_t; typedef long long int64_t;
#define OUT(name) __attribute__((export_name(name)))
__attribute__((import_module("env"), import_name("now"))) double page_now(void);
__attribute__((import_module("env"), import_name("log"))) void page_log(const char *, size_t);
void *memcpy(void *, const void *, size_t); int memcmp(const void *, const void *, size_t);
void *malloc(size_t); void free(void *);  // Blood brings these
/// Room for a request of n bytes.
OUT("room") void *page_room(size_t n) { return malloc(n); }
// WebAssembly has no fused multiply-add. This one rounds as the real one does (Boldo and Melquiond, "Emulation of FMA and
// correctly rounded sums", 2008); values so large or small that a step could overflow or lose bits go the slow way.
double fma_slow(double, double, double);
static int plain(double x) { double y = __builtin_fabs(x); return y > 0x1p-400 && y < 0x1p400; }
double fma(double a, double b, double c) {
    if (!plain(a) || !plain(b) || (c != 0 && !plain(c))) return a == 0 || b == 0 ? a * b + c : fma_slow(a, b, c);
    if (c == 0) return a * b;
    double t = a * 134217729.0, ah = t - (t - a), al = a - ah; t = b * 134217729.0; double bh = t - (t - b), bl = b - bh;
    double uh = a * b, ul = al * bl - (((uh - ah * bh) - al * bh) - ah * bl);
    double th = c + ul, z = th - c, tl = (c - (th - z)) + (ul - z);
    double vh = uh + th; z = vh - uh; double vl = (uh - (vh - z)) + (th - z);
    double s = tl + vl; z = s - tl; double e = (tl - (s - z)) + (vl - z);
    if (e != 0) { int64_t i; __builtin_memcpy(&i, &s, 8); if (!(i & 1)) { i += (e > 0) == (s > 0) ? 1 : -1; __builtin_memcpy(&s, &i, 8); } }
    return vh + s;
}

_Noreturn void sculptis_stop(void) { __builtin_trap(); }

#include "box.c"
static char *request; static size_t request_n; static struct { const char *head; size_t head_n; const char *body; size_t body_n; } reply;
int64_t sc_read(const char *p, size_t n) { File *f = find(p, n); return f ? hold_copy(f->data, f->n) : -2; }
int64_t sc_root(const char *p, size_t n, int32_t on) { return 0; }
int64_t sc_save(const char *p, size_t n, const char *d, size_t dn, int32_t add) { return box_save(p, n, d, dn, add); }
int64_t sc_wopen(const char *p, size_t n) { return -5; }
int64_t sc_wwrite(int64_t h, const char *d, size_t dn) { return -5; }
int64_t sc_wclose(int64_t h) { return -5; }
void sc_drop(const char *p, size_t n) {}
int64_t sc_say(int32_t err, const char *d, size_t n) { page_log(d, n); return 0; }
int64_t sc_rest(void) { return hold_copy("", 0); }
int64_t sc_line(void) { return -1; }
void sc_watch(const char *i, size_t n, const char *t, size_t tn) {}
void sc_plan(int64_t n) {}
int64_t sc_row(int64_t n) { return 0; }
void sc_did(int32_t ok, const char *who, size_t n) {}
double sc_now(void) { return page_now() / 1000; }
int64_t sc_env(const char *n, size_t k) { return -1; }
int32_t sc_cores(void) { return 1; }
int64_t sc_spare(void) { return 0; }
int64_t sc_args(void) { return hold_copy("", 0); }
int64_t sc_run(const char *l, size_t n) { return -5; }
void sc_exit(int32_t c) { __builtin_trap(); }
int64_t sc_serve(const char *a, size_t n, int32_t w) { return -5; }
int32_t sc_worker(int64_t s) { return 0; }
int64_t sc_next(void) { return hold_copy(request, request_n); }
void sc_reply(const char *h, size_t n, const char *b, size_t bn) { char *p = malloc(n + bn + 1); if (!p) __builtin_trap(); memcpy(p, h, n); memcpy(p + n, b, bn); free((char *)reply.head); reply.head = p; reply.head_n = n; reply.body = p + n; reply.body_n = bn; }
void sculptis_answer(void);
/// Answers the n bytes of request at p, and gives where the answer is written down: head, its length, body, its length.
OUT("answer") void *page_answer(char *p, size_t n) { request = p; request_n = n; sculptis_answer(); free(p); return &reply; }
