// What the program asks of Windows. A result below 0 is minus the system's error number.
#if defined(_MSC_VER) && !defined(__clang__)
#pragma function(memcpy, memcmp)
#endif
void *memcpy(void *, const void *, size_t); int memcmp(const void *, const void *, size_t);
#include "box.c"
static int64_t bad(void) { DWORD e = GetLastError(); return e ? -(int64_t)e : -1; }
static wchar_t *wide(const char *s, size_t n) {
    int k = MultiByteToWideChar(CP_UTF8, 0, s, (int)n, 0, 0); wchar_t *w = malloc((k + 1) * 2);
    if (w) { MultiByteToWideChar(CP_UTF8, 0, s, (int)n, w, k); w[k] = 0; }
    return w;
}
static int64_t hold_wide(const wchar_t *w, int n) {
    int k = WideCharToMultiByte(CP_UTF8, 0, w, n, 0, 0, 0, 0); char *b = malloc(k + 1); if (!b) return -8;
    WideCharToMultiByte(CP_UTF8, 0, w, n, b, k, 0, 0); return hold(b, k);
}
// Where files may be: anywhere, or if locked in the folder root (its real path and a backslash). If that is 0, none may be read.
static wchar_t *root; static DWORD root_n; static int locked;
static DWORD real_path(HANDLE h, wchar_t *to) { DWORD k = GetFinalPathNameByHandleW(h, to, 32767, 0); return k < 32767 ? k : 0; }
int64_t sc_root(const char *path, size_t n, int32_t on) {
    free(root); root = 0; locked = on; if (!on || !n) return 0;
    wchar_t *w = wide(path, n); if (!w) return -8;
    HANDLE h = CreateFileW(w, 0, 7, 0, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, 0); free(w); if (h == INVALID_HANDLE_VALUE) return bad();
    if (!(root = malloc(65540))) { CloseHandle(h); return -8; }
    root_n = real_path(h, root); int64_t e = root_n ? 0 : bad(); CloseHandle(h);
    if (e) { free(root); root = 0; return e; }
    if (root[root_n - 1] != L'\\') root[root_n++] = L'\\';
    return 0;
}
// By the path the open file really has, so that no link and no .. leads out.
static int outside(HANDLE h) {
    wchar_t *w = malloc(65540); DWORD k = w ? real_path(h, w) : 0; if (k) w[k++] = L'\\';
    int in = k >= root_n && CompareStringOrdinal(w, root_n, root, root_n, 1) == CSTR_EQUAL; free(w); return !in;
}
// Whether the folder of a file to write is outside; one that is not there fails when the file is opened.
static int strays(const wchar_t *w) {
    int k = lstrlenW(w); while (k && w[k - 1] != L'\\' && w[k - 1] != L'/' && w[k - 1] != L':') k--;
    wchar_t *d = malloc((k + 3) * 2); if (!d) return 1;
    memcpy(d, w, k * 2); d[k] = L'.'; d[k + 1] = 0;
    HANDLE h = CreateFileW(d, 0, 7, 0, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, 0); free(d); if (h == INVALID_HANDLE_VALUE) return 0;
    int out = outside(h); CloseHandle(h); return out;
}
int64_t sc_read(const char *path, size_t n) {
    if (boxed) { File *f = find(path, n); return f ? hold_copy(f->data, f->n) : -2; }
    if (locked && !root) return -5001;
    wchar_t *w = wide(path, n); if (!w) return -8;
    HANDLE h = CreateFileW(w, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, 0, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, 0);
    if (h == INVALID_HANDLE_VALUE) { int64_t e = bad(); free(w); return e; }
    free(w); if (locked && outside(h)) { CloseHandle(h); return -5001; }
    LARGE_INTEGER z; size_t cap = GetFileSizeEx(h, &z) && z.QuadPart > 0 ? (size_t)z.QuadPart + 1 : 65536, at_ = 0; char *b = malloc(cap); int64_t e = b ? 0 : -8;
    while (!e) {  // a pipe has no size, so read until there is no more
        if (at_ == cap) { char *c = malloc(cap * 2); if (!c) { e = -8; break; } memcpy(c, b, at_); free(b); b = c; cap *= 2; }
        DWORD got = 0, want = cap - at_ > (1u << 30) ? 1u << 30 : (DWORD)(cap - at_);
        if (!ReadFile(h, b + at_, want, &got, 0) && GetLastError() != ERROR_BROKEN_PIPE) e = bad();
        if (!got) break;
        at_ += got;
    }
    CloseHandle(h); if (e) { free(b); return e; }
    return hold(b, at_);
}
static int64_t put(HANDLE h, const char *d, size_t n) {
    while (n) { DWORD k = 0; if (!WriteFile(h, d, n > (1u << 30) ? 1u << 30 : (DWORD)n, &k, 0)) return bad(); d += k; n -= k; }
    return 0;
}
// Opens a file to write it anew. To cut a file that is there to its new length at the end is quicker than to empty it first.
static HANDLE fresh(const wchar_t *w, DWORD how, int *there) {
    if (root && strays(w)) { SetLastError(5001); return INVALID_HANDLE_VALUE; }
    HANDLE h = CreateFileW(w, how, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    *there = h != INVALID_HANDLE_VALUE && GetLastError() == ERROR_ALREADY_EXISTS && GetFileType(h) == FILE_TYPE_DISK;
    if (root && h != INVALID_HANDLE_VALUE && outside(h)) { CloseHandle(h); SetLastError(5001); return INVALID_HANDLE_VALUE; }  // a link
    return h;
}
static int64_t finish(HANDLE h, int there) { int64_t e = there && !SetEndOfFile(h) ? bad() : 0; return !CloseHandle(h) && !e ? bad() : e; }
int64_t sc_save(const char *path, size_t n, const char *d, size_t dn, int32_t add) {
    if (boxed) return box_save(path, n, d, dn, add);
    wchar_t *w = wide(path, n); if (!w) return -8;
    int there = 0; HANDLE h = fresh(w, add ? FILE_APPEND_DATA : GENERIC_WRITE, &there); if (add) there = 0;
    int64_t e = h == INVALID_HANDLE_VALUE ? bad() : 0;
    free(w); if (e) return e;
    e = put(h, d, dn); int64_t f = finish(h, there); return e ? e : f;
}
// Streaming file writer handles (slot 1..16) so large exports flush 64 KiB chunks directly to disk.
static HANDLE wfiles[16]; static int wthere[16];
int64_t sc_wopen(const char *path, size_t n) {
    if (boxed) return -5;
    int slot = -1;
    for (int i = 0; i < 16; i++) if (!wfiles[i]) { slot = i; break; }
    if (slot < 0) return -8;
    wchar_t *w = wide(path, n); if (!w) return -8;
    HANDLE h = fresh(w, GENERIC_WRITE, &wthere[slot]);
    free(w);
    if (h == INVALID_HANDLE_VALUE) return bad();
    wfiles[slot] = h;
    return (int64_t)(slot + 1);
}
int64_t sc_wwrite(int64_t h, const char *d, size_t dn) {
    if (h < 1 || h > 16 || !wfiles[h - 1]) return -6;
    return put(wfiles[h - 1], d, dn);
}
int64_t sc_wclose(int64_t h) {
    if (h < 1 || h > 16 || !wfiles[h - 1]) return -6;
    HANDLE f = wfiles[h - 1]; wfiles[h - 1] = 0;
    return finish(f, wthere[h - 1]);
}
void sc_drop(const char *path, size_t n) { wchar_t *w = wide(path, n); if (w && !boxed) DeleteFileW(w); free(w); }
int64_t sc_say(int32_t err, const char *d, size_t n) { return put(GetStdHandle(err ? STD_ERROR_HANDLE : STD_OUTPUT_HANDLE), d, n); }
/// The next piece of standard input; 0 at its end.
int64_t sc_more(void) {
    char *b = malloc(65536); DWORD got = 0; if (!b) return -8;
    if (!ReadFile(GetStdHandle(STD_INPUT_HANDLE), b, 65536, &got, 0) && GetLastError() != ERROR_BROKEN_PIPE) { free(b); return bad(); }
    return hold(b, got);
}
double sc_now(void) { LARGE_INTEGER t, f; QueryPerformanceCounter(&t); QueryPerformanceFrequency(&f); return (double)t.QuadPart / (double)f.QuadPart; }
int64_t sc_env(const char *name, size_t n) {
    wchar_t *w = wide(name, n), b[1024]; if (!w) return -8;
    DWORD k = GetEnvironmentVariableW(w, b, 1024); free(w); return k && k < 1024 ? hold_wide(b, (int)k) : -1;
}
int32_t sc_cores(void) { return (int32_t)GetActiveProcessorCount(ALL_PROCESSOR_GROUPS); }
typedef struct { DWORD size, faults; SIZE_T peak, more[7]; } Used;
BOOL WINAPI K32GetProcessMemoryInfo(HANDLE, Used *, DWORD);
/// How often the memory that this program has had at most fits into a quarter of what is free, up to 300 MB.
int64_t sc_spare(void) {
    MEMORYSTATUSEX m = { sizeof m }; Used u = { sizeof u };
    if (!GlobalMemoryStatusEx(&m) || !K32GetProcessMemoryInfo(GetCurrentProcess(), &u, sizeof u) || !u.peak) return 0;
    uint64_t n = m.ullAvailPhys / 4; return (int64_t)((n < 300000000 ? n : 300000000) / u.peak);
}
/// The arguments after the program's name, split by Windows' own rules, a 0 after each.
int64_t sc_args(void) {
    const wchar_t *s = GetCommandLineW(); size_t n = 0; while (s[n]) n++;
    wchar_t *out = malloc((n + 2) * 2), *o = out; if (!out) return -8;
    int in = 0;
    if (*s == '"') { s++; while (*s && *s != '"') s++; if (*s) s++; } else while (*s && *s != ' ' && *s != '\t') s++;
    for (;;) {
        while (*s == ' ' || *s == '\t') s++;
        if (!*s) break;
        for (in = 0; *s && (in || (*s != ' ' && *s != '\t'));) {
            size_t k = 0; while (*s == '\\') { k++; s++; }
            if (*s == '"') { for (size_t i = 0; i < k / 2; i++) *o++ = '\\';
                if (k & 1) *o++ = '"'; else if (in && s[1] == '"') { *o++ = '"'; s++; } else in = !in;
                s++; }
            else { while (k--) *o++ = '\\'; if (*s && (in || (*s != ' ' && *s != '\t'))) *o++ = *s++; }
        }
        *o++ = 0;
    }
    int64_t r = o == out ? hold_copy("", 0) : hold_wide(out, (int)(o - out)); free(out); return r;
}
static HANDLE begin(wchar_t *line, int inherit) {
    STARTUPINFOW si = { sizeof si }; PROCESS_INFORMATION pi;
    if (!CreateProcessW(0, line, 0, 0, inherit, 0, 0, 0, &si, &pi)) return 0;
    CloseHandle(pi.hThread); return pi.hProcess;
}
/// Runs a program to its end and gives its exit code. Never in the server.
int64_t sc_run(const char *line, size_t n) {
    if (boxed) return -5;
    wchar_t *w = wide(line, n); if (!w) return -8;
    HANDLE h = begin(w, 0); free(w); if (!h) return bad();
    DWORD code = 1; WaitForSingleObject(h, INFINITE); GetExitCodeProcess(h, &code); CloseHandle(h); return code;
}
void sc_exit(int32_t code) { ExitProcess((UINT)code); }
