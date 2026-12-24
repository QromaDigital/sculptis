// Memory for a program that runs for a few milliseconds: each thread keeps freed blocks by size and cuts new ones
// off a large piece. Takes the place of malloc and _aligned_malloc when the program is linked.
// Blocks under 1 MB go back to their thread and not to Windows: a server process that has gathered much stops and is started anew.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
static volatile LONG64 gathered;
#define BIG 0xffffffffu
typedef struct { uint32_t kind, back; uint64_t pad; } Head;  // 16 bytes before each block: its size class, and how far back it starts
static __declspec(thread) void *spare[72];
static __declspec(thread) char *at, *end;
static __declspec(thread) size_t piece;

// Four sizes to each doubling: 32 40 48 56 64 80 ...
static inline uint32_t class_of(size_t n) { if (n <= 32) return 0; n--; uint32_t b = 63 - __builtin_clzll(n); return (b - 5) * 4 + (uint32_t)((n >> (b - 2)) & 3) + 1; }
static inline size_t size_of(uint32_t c) { if (!c) return 32; c--; return (size_t)(5 + (c & 3)) << (c / 4 + 3); }

static __declspec(noinline) void *cut(size_t z) {
    if ((size_t)(end - at) < z) {
        piece = piece ? (piece < (32u << 20) ? piece * 2 : piece) : (1u << 20);
        size_t p = piece < z ? z : piece;
        at = VirtualAlloc(0, p, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        if (!at) { end = 0; return 0; }
        end = at + p; InterlockedAdd64(&gathered, (LONG64)p);
    }
    void *r = at; at += z; return r;
}
static __declspec(noinline) void *big(size_t n, size_t al) {
    char *b = VirtualAlloc(0, n + al + 16, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!b) return 0;
    char *p = (char *)(((uintptr_t)b + 16 + al - 1) & ~(uintptr_t)(al - 1));
    ((Head *)p)[-1] = (Head){ BIG, (uint32_t)(p - b), 0 };
    return p;
}
static inline void *take(size_t n, size_t al) {
    if (n > (1u << 20)) return big(n, al);
    uint32_t c = class_of(n + 16 + (al > 16 ? al : 0));
    char *b = spare[c];
    if (b) spare[c] = *(void **)b; else { b = cut((size_of(c) + 15) & ~(size_t)15); if (!b) return 0; }
    char *p = (char *)(((uintptr_t)b + 16 + al - 1) & ~(uintptr_t)(al - 1));
    ((Head *)p)[-1].kind = c; ((Head *)p)[-1].back = (uint32_t)(p - b);
    return p;
}
void *malloc(size_t n) { return take(n, 16); }
void free(void *p) {
    if (!p) return;
    Head h = ((Head *)p)[-1]; char *b = (char *)p - h.back;
    if (h.kind == BIG) { VirtualFree(b, 0, MEM_RELEASE); return; }
    *(void **)b = spare[h.kind]; spare[h.kind] = b;
}
void *calloc(size_t n, size_t z) { char *p = z && n > (size_t)-1 / z ? 0 : malloc(n * z); if (p) for (size_t i = 0; i < n * z; i++) ((volatile char *)p)[i] = 0; return p; }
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
__asm__(".globl __chkstk\n__chkstk:\n"
        "sub $16, %rsp\n mov %r10, (%rsp)\n mov %r11, 8(%rsp)\n xor %r11, %r11\n lea 24(%rsp), %r10\n sub %rax, %r10\n cmovb %r11, %r10\n"
        "mov %gs:16, %r11\n cmp %r11, %r10\n jae 2f\n and $-4096, %r10\n"
        "1: lea -4096(%r11), %r11\n movb $0, (%r11)\n cmp %r11, %r10\n jne 1b\n"
        "2: mov (%rsp), %r10\n mov 8(%rsp), %r11\n add $16, %rsp\n ret\n");
