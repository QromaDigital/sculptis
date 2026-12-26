// Files kept in memory: all that the server and the web build ever see.
typedef struct { char *name, *data; size_t name_n, n; } File;
static File files[256];
static int boxed, file_n;
static _Thread_local char *held; static _Thread_local size_t held_n;  // what the thread's last call read, until take() copies it out
static int64_t hold(char *p, size_t n) { free(held); held = p; held_n = n; return (int64_t)n; }
static int64_t hold_copy(const char *p, size_t n) { char *b = malloc(n + 1); if (!b) return -8; memcpy(b, p, n); return hold(b, n); }
void sc_take(char *b, size_t n) { if (n > held_n) n = held_n; memcpy(b, held, n); free(held); held = 0; held_n = 0; }
static File *find(const char *name, size_t n) { for (int i = 0; i < file_n; i++) if (files[i].name_n == n && !memcmp(files[i].name, name, n)) return &files[i]; return 0; }
static int64_t box_save(const char *name, size_t nn, const char *d, size_t n, int add) {
    File *f = find(name, nn);
    if (!f) { if (file_n == 256) return -5; f = &files[file_n]; *f = (File){ malloc(nn + 1), 0, nn, 0 }; if (!f->name) return -8; memcpy(f->name, name, nn); file_n++; }
    size_t from = add ? f->n : 0; char *b = malloc(from + n + 1); if (!b) return -8;
    if (from) memcpy(b, f->data, from);
    memcpy(b + from, d, n); free(f->data); f->data = b; f->n = from + n; return 0;
}
/// From here on every file is one in memory; those of before are gone.
void sc_box(void) { boxed = 1; for (int i = 0; i < file_n; i++) { free(files[i].name); free(files[i].data); } file_n = 0; }
