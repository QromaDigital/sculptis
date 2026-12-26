// The program's code is stored compressed by tools/pack.py. This is the first thing to run: it unpacks the code that
// every run needs on several threads at once and goes on to start(). The rest is in parts by what is used
// together, each packed for size until it is first run. It must not call anything outside .boot.
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <stdint.h>
#define BOOT __attribute__((section(".boot"), nothrow))
enum { PARTS = 128, THREADS = 4 };
#define SMALL BOOT __attribute__((minsize, noinline))
// Filled in by tools/pack.py: where the code is and its size, where the list of parts is, how many of them are code, how many of those
// every run needs, where the code lengths of lz.c are, where what is not packed starts, where it ends, and the two
// pieces of it that are not all 0 (the end of the first, and the second). After the parts of the code come the constants, and after that the places that hold an address.
__attribute__((section(".where"), used)) volatile const uint32_t where[11] = { 0 };
extern IMAGE_DOS_HEADER __ImageBase;
#define IMAGE ((uint8_t *)&__ImageBase)
static uint8_t *home;  // where the program runs
void start(void);
static volatile LONG state[PARTS];  // 0 packed, 1 being unpacked, 2 ready

#include "unpack.h"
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
// What pack.py says of each part: where it is packed, its packed size (the top bit is set for the small form), where it goes, its size.
typedef struct { uint32_t in, len, at, n; } Part;
#define PART ((const Part *)(IMAGE + where[2]))
SMALL static void bad(void) { ExitProcess(102); }
SMALL static void protect(uint32_t i, uint32_t end, DWORD how) {
    uint32_t at = PART[i].at, n = PART[end - 1].at + PART[end - 1].n - at; DWORD was;
    if (how == PAGE_READWRITE ? !VirtualAlloc(home + at, n, MEM_COMMIT, how) : !VirtualProtect(home + at, n, how, &was)) bad();
    if (how == PAGE_EXECUTE_READ) FlushInstructionCache(GetCurrentProcess(), home + at, n);
}
static uint16_t table[TABLES * TABLE]; static volatile LONG table_state;
SMALL static void one(uint32_t i) {
    const Part *p = PART + i, *last = PART + where[4] - 1; const uint8_t *in = IMAGE + p->in; uint8_t *text = home + where[0]; uint32_t at = p->at - where[0];
    if (p->len >> 31) {
        if (!InterlockedCompareExchange(&table_state, 1, 0)) { tables(IMAGE + where[5], table); table_state = 2; }
        while (table_state != 2) SwitchToThread();
        small(in, text + at, p->n, table, home + last->at + last->n - 32);
        aim_all(text, at, at + p->n, where[1]);
    } else {
        if (!quick(in, text + at, p->n)) bad();
        if (i < where[3]) aim_calls(text, at, at + p->n, where[1]);
    }
}
// The parts that every run needs come first in the file: the code, the end of the code and the constants. Each thread takes the next.
static volatile LONG taken;
SMALL static DWORD WINAPI some(LPVOID arg) {
    for (;;) {
        uint32_t i = (uint32_t)InterlockedIncrement(&taken) - 1, hot = where[4]; if (i >= hot + 2) return 0;
        one(i < hot ? i : where[3] - 1 + i - hot);
    }
}
SMALL static void group(uint32_t i) {
    if (InterlockedCompareExchange(&state[i], 1, 0)) { while (state[i] != 2) SwitchToThread(); return; }
    protect(i, i + 1, PAGE_READWRITE); one(i); protect(i, i + 1, i < where[3] ? PAGE_EXECUTE_READ : PAGE_READONLY);
    state[i] = 2;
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
    const EXCEPTION_RECORD *r = e->ExceptionRecord;
    if (r->ExceptionCode != EXCEPTION_ACCESS_VIOLATION || r->ExceptionInformation[0] == 1) return EXCEPTION_CONTINUE_SEARCH;
    uint64_t at = r->ExceptionInformation[1] - (uint64_t)home;
    for (uint32_t i = 0; i < where[3]; i++) if (at - PART[i].at < PART[i].n) {
        if (state[i] == 2) return EXCEPTION_CONTINUE_EXECUTION;  // another thread has unpacked it since: nothing in it can fail now
        if (PART[i].len >> 31) for (uint32_t k = 0; k < where[4]; k++) group(k);  // a part in the small form copies from these
        group(i); return EXCEPTION_CONTINUE_EXECUTION;
    }
    return EXCEPTION_CONTINUE_SEARCH;
}
SMALL void boot(void) {
    if (!where[1]) { start(); return; }  // not packed
    // The program runs in memory of its own and not where Windows loaded it: to write a page there takes seven times as long.
    uint32_t text = where[3], hot = where[4], rest = where[6], end = where[7];
    const uint32_t *moves = (const uint32_t *)(PART + text + 1);
    home = (uint8_t *)VirtualAlloc(0, end, MEM_RESERVE, PAGE_NOACCESS);
    if (!home || !AddVectoredExceptionHandler(1, touched) || !VirtualAlloc(home + rest, end - rest, MEM_COMMIT, PAGE_READWRITE)) bad();
    if (is_version()) { group(0); group(text - 1); group(text); }
    else {
        uint32_t len = PART[text].in + PART[text].len - PART->in; void *in = IMAGE + PART->in;
        // To have Windows bring all of the packed parts in at once is quicker than one page after the other.
        SetProcessWorkingSetSize(GetCurrentProcess(), 4 << 20, 512 << 20);
        protect(0, hot, PAGE_READWRITE); protect(text - 1, text, PAGE_READWRITE); protect(text, text + 1, PAGE_READWRITE);
        HANDLE h[THREADS]; uint32_t n = 0;
        for (uint32_t i = 1; i < THREADS; i++) if ((h[n] = CreateThread(0, 65536, some, 0, STACK_SIZE_PARAM_IS_A_RESERVATION, 0))) n++;
        VirtualLock(in, len);
        some(0);
        if (n) WaitForMultipleObjects(n, h, TRUE, INFINITE);
        while (n) CloseHandle(h[--n]);
        VirtualUnlock(in, len); VirtualUnlock(in, len);  // the second time takes it out of the memory in use
        protect(0, hot, PAGE_EXECUTE_READ); protect(text - 1, text, PAGE_EXECUTE_READ); protect(text, text + 1, PAGE_READONLY);
        for (uint32_t i = 0; i < hot; i++) state[i] = 2;
        state[text - 1] = state[text] = 2;
    }
    // The variables and the calls into Windows, as Windows has filled them in, and then every address that lies in the program: those
    // in the constants count from where the linker put it, and the others from where Windows did.
    for (uint32_t i = rest; i < where[10]; i += 8) {
        if (i == where[8]) i = where[9];
        *(uint64_t *)(home + i) = *(const uint64_t *)(IMAGE + i);
    }
    DWORD was; const Part *c = PART + text; VirtualProtect(home + c->at, c->n, PAGE_READWRITE, &was);
    for (uint32_t j = 1; j <= *moves; j++) *(uint64_t *)(home + moves[j]) += (uint64_t)home - (moves[j] < rest ? 0x140000000 : (uint64_t)IMAGE);
    VirtualProtect(home + c->at, c->n, PAGE_READONLY, &was);
    // What was read of the program as Windows loaded it is not needed any more.
    VirtualUnlock(IMAGE, PART[text].in + PART[text].len);
    ((void (*)(void))(home + ((uint8_t *)start - IMAGE)))();
}
