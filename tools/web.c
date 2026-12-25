// The HTTP server's sockets. The first process holds the port and starts the workers; each worker takes one request at
// a time from the same port. One that crashes answers 500 and is started anew, and the others never notice.
#define _WINSOCK_DEPRECATED_NO_WARNINGS
#include <winsock2.h>
#define DAY 30000       // milliseconds a client has to send its whole request
#define LONGEST 120000  // milliseconds a request may run
#define MOST (16u << 20)
static SOCKET door = INVALID_SOCKET, client = INVALID_SOCKET;
static volatile LONG64 since;
// Loaded here and not by Windows at the start, which would cost every run of the program time.
#define USE(X) X(int, WSAStartup, (WORD, WSADATA *)) X(SOCKET, WSASocketW, (int, int, int, void *, GROUP, DWORD)) X(int, bind, (SOCKET, const struct sockaddr *, int)) \
    X(int, listen, (SOCKET, int)) X(SOCKET, accept, (SOCKET, struct sockaddr *, int *)) X(int, recv, (SOCKET, char *, int, int)) X(int, send, (SOCKET, const char *, int, int)) \
    X(int, closesocket, (SOCKET)) X(int, shutdown, (SOCKET, int)) X(int, setsockopt, (SOCKET, int, int, const char *, int)) X(int, WSAGetLastError, (void))
#define X(r, f, a) static r (WSAAPI *w_##f) a;
USE(X)
#undef X
static int sockets(void) {
    HMODULE m = LoadLibraryExW(L"ws2_32.dll", 0, LOAD_LIBRARY_SEARCH_SYSTEM32); if (!m) return 0;
#define X(r, f, a) if (!(w_##f = (void *)GetProcAddress(m, #f))) return 0;
    USE(X)
#undef X
    WSADATA d; return !w_WSAStartup(0x202, &d);
}
static int deliver(const char *d, size_t n) { while (n) { int k = w_send(client, d, n > (1u << 20) ? 1 << 20 : (int)n, 0); if (k <= 0) return 0; d += k; n -= k; } return 1; }
/// Sends the last of the answer and waits for the other side to have it: closing with unread input would cut it off.
static void hang_up(void) {
    char b[4096]; DWORD t = 1000; w_shutdown(client, 1); w_setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, (char *)&t, sizeof t);
    for (int i = 0; i < 4096 && w_recv(client, b, sizeof b, 0) > 0; i++);
    w_closesocket(client); client = INVALID_SOCKET;
}
/// Answers with an error, if a request is being answered.
static void fail_web(const char *status, const char *why) {
    if (client == INVALID_SOCKET) return;
    char b[512]; size_t n = 0;
#define ADD(s) for (const char *p = s; *p && n < sizeof b; p++) b[n++] = *p;
    ADD("HTTP/1.1 ") ADD(status) ADD("\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n{\"ok\":false,\"error\":\"") ADD(why) ADD("\"}\n")
#undef ADD
    deliver(b, n); hang_up();
}
static LONG WINAPI crashed(EXCEPTION_POINTERS *p) { fail_web("500 Internal Server Error", "internal error"); ExitProcess(102); }
static DWORD WINAPI watch(void *p) {
    for (;;) { Sleep(1000); LONG64 s = since; if (s && GetTickCount64() - s > LONGEST) { fail_web("504 Gateway Timeout", "the script ran for too long"); ExitProcess(103); } }
}
/// Opens addr, a.b.c.d:port, for `workers` worker processes and keeps them running. Comes back only when it cannot.
/// shortcut: IPv4 addresses only; put a proxy in front for names, IPv6 or TLS.
int64_t sc_serve(const char *addr, size_t n, int32_t workers) {
    unsigned long v[5] = { 0 }; int k = 0, digits = 0;
    for (size_t i = 0; i < n; i++) {
        if (addr[i] >= '0' && addr[i] <= '9') { v[k] = v[k] * 10 + (addr[i] - '0'); if (++digits > 5) return -87; }
        else if (digits && k < 4 && addr[i] == (k == 3 ? ':' : '.')) { k++; digits = 0; }
        else return -87;
    }
    if (k != 4 || !digits || v[0] > 255 || v[1] > 255 || v[2] > 255 || v[3] > 255 || v[4] > 65535 || !v[4]) return -87;
    if (!sockets()) return bad();
    SOCKET s = w_WSASocketW(AF_INET, SOCK_STREAM, IPPROTO_TCP, 0, 0, WSA_FLAG_OVERLAPPED); int on = 1;
    struct sockaddr_in a = { AF_INET, (u_short)(v[4] << 8 | v[4] >> 8) }; a.sin_addr.s_addr = (u_long)(v[0] | v[1] << 8 | v[2] << 16 | v[3] << 24);
    w_setsockopt(s, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (char *)&on, sizeof on);
    if (s == INVALID_SOCKET || w_bind(s, (struct sockaddr *)&a, sizeof a) || w_listen(s, workers * 8)) return -(int64_t)w_WSAGetLastError();
    SetHandleInformation((HANDLE)s, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT);
    HANDLE job = CreateJobObjectW(0, 0), w[64]; JOBOBJECT_EXTENDED_LIMIT_INFORMATION j = { 0 };  // the workers end with this process
    j.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE; SetInformationJobObject(job, JobObjectExtendedLimitInformation, &j, sizeof j);
    AssignProcessToJobObject(job, GetCurrentProcess());
    wchar_t line[MAX_PATH + 64], num[20]; int at_ = 0, d = 0; line[at_++] = '"';
    DWORD got = GetModuleFileNameW(0, line + 1, MAX_PATH); if (!got || got == MAX_PATH) return -206;
    at_ += got; for (const wchar_t *p = L"\" serve --worker "; *p; p++) line[at_++] = *p;
    for (uint64_t x = s; x; x /= 10) num[d++] = '0' + x % 10;
    while (d) line[at_++] = num[--d];
    line[at_] = 0;
    for (int i = 0; i < workers; i++) if (!(w[i] = begin(line, 1))) return bad();
    for (;;) {
        DWORD i = WaitForMultipleObjects(workers, w, 0, INFINITE); if (i >= (DWORD)workers) return bad();
        CloseHandle(w[i]); Sleep(20); if (!(w[i] = begin(line, 1))) return bad();
    }
}
/// Makes this process a worker on a port that is already open.
int32_t sc_worker(int64_t s) {
    if (!sockets()) return 0;
    door = (SOCKET)s; ULONG spare_ = 65536; SetThreadStackGuarantee(&spare_); SetUnhandledExceptionFilter(crashed);
    CloseHandle(CreateThread(0, 65536, watch, 0, 0, 0)); sc_box(); return 1;
}
static int same(const char *p, const char *low, size_t n) { for (size_t i = 0; i < n; i++) if ((p[i] >= 'A' && p[i] <= 'Z' ? p[i] + 32 : p[i]) != low[i]) return 0; return 1; }
/// The next whole request: its head, the blank line, its body. Wrong ones are answered here.
int64_t sc_next(void) {
    for (;;) {
        since = 0; sc_trim(); if (gathered > (1LL << 30)) ExitProcess(0);
        client = w_accept(door, 0, 0);
        if (client == INVALID_SOCKET) { if (w_WSAGetLastError() == WSAECONNRESET) continue; ExitProcess(104); }
        SetHandleInformation((HANDLE)client, HANDLE_FLAG_INHERIT, 0);
        DWORD t = 15000; w_setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, (char *)&t, sizeof t); w_setsockopt(client, SOL_SOCKET, SO_SNDTIMEO, (char *)&t, sizeof t);
        ULONGLONG t0 = GetTickCount64(); size_t cap = 65536, n = 0, head = 0, body = 0; char *b = malloc(cap); const char *no = 0, *why = 0;
        while (b && (!head || n < head + body)) {
            int k = w_recv(client, b + n, (int)(cap - n > (1u << 20) ? 1u << 20 : cap - n), 0);
            if (k <= 0 || GetTickCount64() - t0 > DAY) break;
            size_t i = n > 3 ? n - 3 : 0; n += k;
            for (; !head && i + 4 <= n; i++) if (!memcmp(b + i, "\r\n\r\n", 4)) head = i + 4;
            if (!head) { if (n == cap) { no = "431 Request Header Fields Too Large"; why = "the headers are too long"; break; } continue; }
            if (cap > 65536 || body) continue;
            int seen = 0, expects = 0, lines = 0;
            for (size_t p = 0; p + 2 < head && !no;) {
                size_t e = p; while (b[e] != '\r' || b[e + 1] != '\n') e++;
                if (e - p > 16384 || ++lines > 128) { no = "431 Request Header Fields Too Large"; why = "too many or too long headers"; }
                if (e - p > 18 && same(b + p, "transfer-encoding:", 18)) { no = "501 Not Implemented"; why = "send a Content-Length"; }
                if (e - p > 7 && same(b + p, "expect:", 7)) expects = 1;
                if (e - p > 15 && same(b + p, "content-length:", 15)) {
                    size_t q = p + 15; while (q < e && b[q] == ' ') q++;
                    if (seen++ || q == e) { no = "400 Bad Request"; why = "bad Content-Length"; }
                    for (; q < e && !no; q++) if (b[q] < '0' || b[q] > '9') { no = "400 Bad Request"; why = "bad Content-Length"; }
                        else if ((body = body * 10 + (b[q] - '0')) > MOST) { no = "413 Payload Too Large"; why = "the body may be 16 MiB"; }
                }
                p = e + 2;
            }
            if (no) break;
            if (head + body > cap) { char *c = malloc(cap = head + body); if (c) memcpy(c, b, n); free(b); b = c; }
            if (b && expects && n < head + body) deliver("HTTP/1.1 100 Continue\r\n\r\n", 25);
        }
        if (b && !no && head && n >= head + body) { since = GetTickCount64(); return hold(b, head + body); }
        free(b); if (no) fail_web(no, why); else if (n) fail_web("408 Request Timeout", "the request did not arrive whole"); else { w_closesocket(client); client = INVALID_SOCKET; }
    }
}
void sc_reply(const char *head, size_t n, const char *body, size_t bn) { if (deliver(head, n) && bn) deliver(body, bn); hang_up(); }
