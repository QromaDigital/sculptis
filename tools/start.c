// Low-footprint, page-returning allocator replacing malloc/_aligned_malloc on Windows.
// - Small blocks (<= 16 KiB): lock-free per-thread micro-cache backed by shared 64 KiB VirtualAlloc
//   spans with 4 KiB on-demand page commit and immediate VirtualFree when empty.
// - Medium blocks (16 KiB .. 4 MiB): bounded 12 MiB reuse cache eliminating zero-page fault thrash
//   on transient Vecs while preventing unbounded slab growth.
// - Large blocks (> 4 MiB): direct VirtualAlloc / immediate VirtualFree.
// - sc_trim() flushes all caches between HTTP server requests so idle workers drop near zero heap.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>

static volatile LONG64 gathered;

#define SPAN_SHIFT 16u
#define SPAN_SIZE  (1u << SPAN_SHIFT)          // 64 KiB (Windows VirtualAlloc granularity)
#define SPAN_MASK  (~(uintptr_t)(SPAN_SIZE - 1))
#define PAGE_SIZE  4096u
#define SMALL_MAX  16384u
#define NUM_CLS    40u                         // 16 B .. 16384 B
#define SPAN_MAGIC 0x5350414Eu                 // 'SPAN'
#define BIG_MAGIC  0x42494731u                 // 'BIG1'

typedef struct Span {
    uint32_t magic;
    uint32_t cls;
    uint32_t slot_size;
    uint32_t committed;
    uint32_t bump;
    uint32_t live;
    void *free_list;
    struct Span *prev, *next;
} Span;

typedef struct {
    uint32_t magic;
    uint32_t pad;
    size_t size;
} BigHead;

typedef struct {
    SRWLOCK lock;
    Span *partial;
    Span *empty;
} Bin;

static Bin bins[NUM_CLS];

// Lock-free per-thread cache for small objects (capped at ~4 KiB per active class).
static __declspec(thread) void *tls_head[NUM_CLS];
static __declspec(thread) uint16_t tls_cnt[NUM_CLS];

// Bounded medium-block reuse cache (16 KiB .. 4 MiB, total <= 8 MiB) + 64-span (<= 4 MiB) small-span pool.
#define MED_SLOTS   96
#define MED_MAX     (4u << 20)
#define MED_BUDGET  (8u << 20)
#define POOL_SLOTS  64
static SRWLOCK med_lock;
static size_t med_bytes;
static struct { void *base; size_t size; } med_cache[MED_SLOTS];
static Span *span_pool[POOL_SLOTS];
static int span_pool_n;

static inline uint32_t class_of(size_t n) {
    if (n <= 16) return 0;
    if (n <= 32) return 1;
    if (n <= 48) return 2;
    if (n <= 64) return 3;
    n--;
    uint32_t b = 63 - __builtin_clzll(n);
    return (b - 5) * 4 + (uint32_t)((n >> (b - 2)) & 3);
}

static inline size_t size_of(uint32_t c) {
    if (c < 4) return (size_t)(c + 1) * 16;
    c -= 4;
    return (size_t)(5 + (c & 3)) << (c / 4 + 4);
}

static inline uint16_t tls_cap_for(uint32_t sz) {
    if (sz <= 64) return 64;
    if (sz <= 256) return 32;
    if (sz <= 1024) return 16;
    if (sz <= 4096) return 4;
    return 2;
}

static inline uint32_t span_first_off(uint32_t slot_size) {
    uint32_t al = slot_size >= 64 ? 64u : (slot_size >= 32 ? 32u : 16u);
    return (uint32_t)((sizeof(Span) + al - 1) & ~(size_t)(al - 1));
}

static __declspec(noinline) Span *span_new(uint32_t cls, uint32_t slot_size) {
    uint32_t first = span_first_off(slot_size);
    uint32_t need = (first + slot_size + PAGE_SIZE - 1) & ~(PAGE_SIZE - 1);
    if (need > SPAN_SIZE) need = SPAN_SIZE;
    Span *s = 0;
    AcquireSRWLockExclusive(&med_lock);
    if (span_pool_n > 0) s = span_pool[--span_pool_n];
    ReleaseSRWLockExclusive(&med_lock);
    if (s) {
        if (s->committed < need) {
            if (!VirtualAlloc((char *)s + s->committed, need - s->committed, MEM_COMMIT, PAGE_READWRITE)) {
                InterlockedAdd64(&gathered, -(LONG64)s->committed);
                VirtualFree(s, 0, MEM_RELEASE);
                return 0;
            }
            InterlockedAdd64(&gathered, (LONG64)(need - s->committed));
            s->committed = need;
        }
    } else {
        char *base = (char *)VirtualAlloc(0, SPAN_SIZE, MEM_RESERVE, PAGE_NOACCESS);
        if (!base) return 0;
        if (!VirtualAlloc(base, need, MEM_COMMIT, PAGE_READWRITE)) {
            VirtualFree(base, 0, MEM_RELEASE);
            return 0;
        }
        InterlockedAdd64(&gathered, (LONG64)need);
        s = (Span *)base;
        s->magic = SPAN_MAGIC;
        s->committed = need;
    }
    s->cls = cls;
    s->slot_size = slot_size;
    s->bump = first;
    s->live = 0;
    s->free_list = 0;
    s->prev = s->next = 0;
    return s;
}

static inline void bin_unlink(Bin *b, Span *s) {
    if (s->prev) s->prev->next = s->next; else if (b->partial == s) b->partial = s->next;
    if (s->next) s->next->prev = s->prev;
    s->prev = s->next = 0;
}

static inline void bin_link(Bin *b, Span *s) {
    s->prev = 0;
    s->next = b->partial;
    if (b->partial) b->partial->prev = s;
    b->partial = s;
}

static void span_return_locked(Bin *b, void *p) {
    Span *s = (Span *)((uintptr_t)p & SPAN_MASK);
    int was_full = (!s->free_list && s->bump + s->slot_size > SPAN_SIZE);
    *(void **)p = s->free_list;
    s->free_list = p;
    s->live--;
    if (s->live == 0) {
        if (!was_full) bin_unlink(b, s);
        if (!b->empty) {
            b->empty = s;
        } else {
            AcquireSRWLockExclusive(&med_lock);
            int kept = 0;
            if (span_pool_n < POOL_SLOTS) { span_pool[span_pool_n++] = s; kept = 1; }
            ReleaseSRWLockExclusive(&med_lock);
            if (!kept) {
                InterlockedAdd64(&gathered, -(LONG64)s->committed);
                VirtualFree(s, 0, MEM_RELEASE);
            }
        }
        return;
    }
    if (was_full) bin_link(b, s);
}

static __declspec(noinline) void *small_refill(uint32_t c, uint32_t sz) {
    Bin *b = &bins[c];
    uint16_t want = tls_cap_for(sz) / 2;
    if (want < 1) want = 1;
    AcquireSRWLockExclusive(&b->lock);
    void *ret = 0;
    for (uint16_t k = 0; k < want; k++) {
        Span *s = b->partial;
        if (!s) {
            if (b->empty) {
                s = b->empty;
                b->empty = 0;
            } else {
                if (ret) break;  // already have at least one item; avoid extra span commit
                ReleaseSRWLockExclusive(&b->lock);
                s = span_new(c, sz);
                if (!s) return 0;
                AcquireSRWLockExclusive(&b->lock);
            }
            bin_link(b, s);
        }
        void *p;
        if (s->free_list) {
            p = s->free_list;
            s->free_list = *(void **)p;
        } else {
            uint32_t next_end = s->bump + sz;
            if (next_end > s->committed) {
                if (ret) break;  // commit lazily one page at a time only when actually demanded
                uint32_t new_comm = (next_end + PAGE_SIZE - 1) & ~(PAGE_SIZE - 1);
                if (new_comm > SPAN_SIZE) new_comm = SPAN_SIZE;
                if (!VirtualAlloc((char *)s + s->committed, new_comm - s->committed, MEM_COMMIT, PAGE_READWRITE)) {
                    ReleaseSRWLockExclusive(&b->lock);
                    return ret;
                }
                InterlockedAdd64(&gathered, (LONG64)(new_comm - s->committed));
                s->committed = new_comm;
            }
            p = (char *)s + s->bump;
            s->bump = next_end;
        }
        s->live++;
        if (!s->free_list && s->bump + sz > SPAN_SIZE) bin_unlink(b, s);
        if (!ret) {
            ret = p;
        } else {
            *(void **)p = tls_head[c];
            tls_head[c] = p;
            tls_cnt[c]++;
        }
    }
    ReleaseSRWLockExclusive(&b->lock);
    return ret;
}

static __declspec(noinline) void small_flush_half(uint32_t c) {
    uint16_t drop = tls_cnt[c] / 2;
    if (!drop) return;
    Bin *b = &bins[c];
    AcquireSRWLockExclusive(&b->lock);
    for (uint16_t k = 0; k < drop; k++) {
        void *p = tls_head[c];
        tls_head[c] = *(void **)p;
        tls_cnt[c]--;
        span_return_locked(b, p);
    }
    ReleaseSRWLockExclusive(&b->lock);
}

static __declspec(noinline) void *alloc_big(size_t n, size_t al) {
    if (n >> 47) return 0;  // more than there is; the sums below would wrap round
    size_t hdr = sizeof(BigHead);
    if (al < 16) al = 16;
    size_t off = (hdr + al - 1) & ~(al - 1);
    size_t total = (off + n + PAGE_SIZE - 1) & ~(size_t)(PAGE_SIZE - 1);
    char *base = 0;
    if (total <= MED_MAX) {
        size_t max_ok = total + (total >> 2) + PAGE_SIZE;
        AcquireSRWLockExclusive(&med_lock);
        int best = -1;
        size_t best_sz = (size_t)-1;
        for (int i = 0; i < MED_SLOTS; i++) {
            size_t sz = med_cache[i].size;
            if (med_cache[i].base && sz >= total && sz <= max_ok && sz < best_sz) {
                best = i;
                best_sz = sz;
            }
        }
        if (best >= 0) {
            base = (char *)med_cache[best].base;
            total = best_sz;
            med_bytes -= best_sz;
            med_cache[best].base = 0;
            med_cache[best].size = 0;
        }
        ReleaseSRWLockExclusive(&med_lock);
    }
    if (!base) {
        base = (char *)VirtualAlloc(0, total, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        if (!base) return 0;
        InterlockedAdd64(&gathered, (LONG64)total);
    }
    BigHead *h = (BigHead *)base;
    h->magic = BIG_MAGIC;
    h->pad = 0;
    h->size = total;
    return base + off;
}

static inline void *take(size_t n, size_t al) {
    if (n == 0) n = 1;
    if (al > 64) return alloc_big(n, al);
    size_t req = n < al ? al : n;
    if (req > SMALL_MAX) return alloc_big(n, al);
    uint32_t c = class_of(req);
    uint32_t sz = (uint32_t)size_of(c);
    if (al > 16 && (sz & (al - 1)) != 0) {
        req = (req + al - 1) & ~(al - 1);
        if (req > SMALL_MAX) return alloc_big(n, al);
        c = class_of(req);
        sz = (uint32_t)size_of(c);
        if ((sz & (al - 1)) != 0) return alloc_big(n, al);
    }
    void *p = tls_head[c];
    if (p) {
        tls_head[c] = *(void **)p;
        tls_cnt[c]--;
        return p;
    }
    return small_refill(c, sz);
}

void *malloc(size_t n) { return take(n, 16); }

void free(void *p) {
    if (!p) return;
    char *base = (char *)((uintptr_t)p & SPAN_MASK);
    uint32_t magic = *(uint32_t *)base;
    if (magic == BIG_MAGIC) {
        size_t sz = ((BigHead *)base)->size;
        if (sz <= MED_MAX) {
            AcquireSRWLockExclusive(&med_lock);
            int slot = -1;
            for (int i = 0; i < MED_SLOTS; i++) {
                if (!med_cache[i].base) { slot = i; break; }
            }
            if (slot >= 0 && med_bytes + sz <= MED_BUDGET) {
                med_cache[slot].base = base;
                med_cache[slot].size = sz;
                med_bytes += sz;
                ReleaseSRWLockExclusive(&med_lock);
                return;
            }
            // Evict largest cached blocks until we have a free slot and stay within MED_BUDGET.
            void *ev_list[MED_SLOTS];
            size_t ev_sz[MED_SLOTS];
            int ev_n = 0;
            while (slot < 0 || med_bytes + sz > MED_BUDGET) {
                int big_i = -1;
                for (int i = 0; i < MED_SLOTS; i++) {
                    if (med_cache[i].base && (big_i < 0 || med_cache[i].size > med_cache[big_i].size)) big_i = i;
                }
                if (big_i < 0) break;
                ev_list[ev_n] = med_cache[big_i].base;
                ev_sz[ev_n] = med_cache[big_i].size;
                med_bytes -= med_cache[big_i].size;
                med_cache[big_i].base = 0;
                med_cache[big_i].size = 0;
                if (slot < 0) slot = big_i;
                ev_n++;
            }
            if (slot >= 0 && med_bytes + sz <= MED_BUDGET) {
                med_cache[slot].base = base;
                med_cache[slot].size = sz;
                med_bytes += sz;
                ReleaseSRWLockExclusive(&med_lock);
                for (int i = 0; i < ev_n; i++) {
                    InterlockedAdd64(&gathered, -(LONG64)ev_sz[i]);
                    VirtualFree(ev_list[i], 0, MEM_RELEASE);
                }
                return;
            }
            ReleaseSRWLockExclusive(&med_lock);
            for (int i = 0; i < ev_n; i++) {
                InterlockedAdd64(&gathered, -(LONG64)ev_sz[i]);
                VirtualFree(ev_list[i], 0, MEM_RELEASE);
            }
        }
        InterlockedAdd64(&gathered, -(LONG64)sz);
        VirtualFree(base, 0, MEM_RELEASE);
        return;
    }
    Span *s = (Span *)base;
    uint32_t c = s->cls;
    *(void **)p = tls_head[c];
    tls_head[c] = p;
    if (++tls_cnt[c] > tls_cap_for(s->slot_size)) small_flush_half(c);
}

/// Releases all cached small/medium blocks and empty spans back to Windows (called between HTTP server requests).
static void sc_trim(void) {
    for (uint32_t c = 0; c < NUM_CLS; c++) {
        Bin *b = &bins[c];
        AcquireSRWLockExclusive(&b->lock);
        while (tls_head[c]) {
            void *p = tls_head[c];
            tls_head[c] = *(void **)p;
            tls_cnt[c]--;
            span_return_locked(b, p);
        }
        Span *s = b->empty;
        b->empty = 0;
        ReleaseSRWLockExclusive(&b->lock);
        if (s) {
            InterlockedAdd64(&gathered, -(LONG64)s->committed);
            VirtualFree(s, 0, MEM_RELEASE);
        }
    }
    AcquireSRWLockExclusive(&med_lock);
    while (span_pool_n > 0) {
        Span *s = span_pool[--span_pool_n];
        InterlockedAdd64(&gathered, -(LONG64)s->committed);
        VirtualFree(s, 0, MEM_RELEASE);
    }
    for (int i = 0; i < MED_SLOTS; i++) {
        if (med_cache[i].base) {
            InterlockedAdd64(&gathered, -(LONG64)med_cache[i].size);
            VirtualFree(med_cache[i].base, 0, MEM_RELEASE);
            med_cache[i].base = 0;
            med_cache[i].size = 0;
        }
    }
    med_bytes = 0;
    ReleaseSRWLockExclusive(&med_lock);
}

void *memset(void *, int, size_t);
void *calloc(size_t n, size_t z) { char *p = z && n > (size_t)-1 / z ? 0 : malloc(n * z); if (p) memset(p, 0, n * z); return p; }
void *_aligned_malloc(size_t n, size_t al) { return take(n, al < 16 ? 16 : al); }
void _aligned_free(void *p) { free(p); }
#include "host.c"
#include "web.c"
/// A safety check failed: say so and stop.
__declspec(noreturn, noinline) void sculptis_stop(void) {
    static const char m[] = "error: internal check failed\n"; DWORD n;
    WriteFile(GetStdHandle(STD_ERROR_HANDLE), m, sizeof m - 1, &n, 0);
    fail_web("500 Internal Server Error", "internal check failed");
    ExitProcess(101);
}

// The entry point. Windows' C start-up code sets up a locale, console streams and an exit list that nothing here
// uses, and costs 1.6 ms a run, so it is left out, and with it go the few functions the compiler's runtime calls.
int main(int, char **, char **);
typedef void (*Init)(void);
#pragma section(".CRT$XCA", long, read)
#pragma section(".CRT$XCZ", long, read)
__declspec(allocate(".CRT$XCA")) const Init first[] = { 0 };
__declspec(allocate(".CRT$XCZ")) const Init last[] = { 0 };
// Blood reads the command line from Windows itself when main's list is the one that __p___argv gives.
static char *args[1], **args_at = args;
void start(void) {
    for (const Init *i = first; i < last; i++) if (*i) (*i)();
    ExitProcess((UINT)main(0, args, args));
}
__declspec(noreturn) void _exit(int code) { ExitProcess((UINT)code); }
int fflush(void *f) { return 0; }
int _setmode(int fd, int mode) { return 0; }
char *getenv(const char *name) { return 0; }
int printf(const char *f, ...) { return 0; }
int snprintf(char *b, size_t n, const char *f, ...) { if (n) *b = 0; return 0; }
size_t strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
int putchar(int c) { return 0; }
char ***__p___argv(void) { return &args_at; }
char ***__p__environ(void) { return &args_at; }
int _fltused = 1;

// What each thread's own variables start as; Windows finds them through _tls_used.
#pragma section(".tls", long, read, write)
#pragma section(".tls$ZZZ", long, read, write)
#pragma section(".rdata$T", long, read)
#pragma section(".CRT$XLA", long, read)
#pragma section(".CRT$XLZ", long, read)
ULONG _tls_index = 0;
__declspec(allocate(".tls")) char _tls_start = 0;
__declspec(allocate(".tls$ZZZ")) char _tls_end = 0;
__declspec(allocate(".CRT$XLA")) PIMAGE_TLS_CALLBACK tls_first = 0;
__declspec(allocate(".CRT$XLZ")) PIMAGE_TLS_CALLBACK tls_last = 0;
__declspec(allocate(".rdata$T")) const IMAGE_TLS_DIRECTORY64 _tls_used = {
    (ULONGLONG)&_tls_start, (ULONGLONG)&_tls_end, (ULONGLONG)&_tls_index, (ULONGLONG)(&tls_first + 1), 0, { 0 } };

// The library's own socket code is not used and does not reach the program, but the linker wants its names.
int sc_none(void) { return -1; }
#define NONE(f) __pragma(comment(linker, "/alternatename:" #f "=sc_none"))
NONE(WSACleanup) NONE(WSAGetLastError) NONE(WSAPoll) NONE(WSAStartup) NONE(WSASocketW) NONE(accept) NONE(bind) NONE(closesocket) NONE(connect) NONE(getsockname) NONE(ioctlsocket) NONE(listen) NONE(send) NONE(setsockopt) NONE(recv)

// What the copying routines ask about the processor: it has AVX2, as the whole build does.
int __isa_available = 5, __favor = 0;
size_t __memset_nt_threshold = 16u << 20, __memset_fast_string_threshold = 2048;

// Touches each page of a large stack frame in turn (rax bytes), so that Windows grows the stack.
__asm__(".section .text$__chkstk,\"xr\"\n.globl __chkstk\n__chkstk:\n"
        "sub $16, %rsp\n mov %r10, (%rsp)\n mov %r11, 8(%rsp)\n xor %r11, %r11\n lea 24(%rsp), %r10\n sub %rax, %r10\n cmovb %r11, %r10\n"
        "mov %gs:16, %r11\n cmp %r11, %r10\n jae 2f\n and $-4096, %r10\n"
        "1: lea -4096(%r11), %r11\n movb $0, (%r11)\n cmp %r11, %r10\n jne 1b\n"
        "2: mov (%rsp), %r10\n mov 8(%rsp), %r11\n add $16, %rsp\n ret\n.text\n");
