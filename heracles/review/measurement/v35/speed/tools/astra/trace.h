/* Included in a private copy of MINEM68K.c by writes.py. Record word
 * transfers with their logical search node, independently of instruction
 * selection and the address at which Retro68 loaded the application. */
#include <stdint.h>
#include <unistd.h>

static unsigned char *tr_start, *tr_count, *tr_phase;
static unsigned char tr_shadow[524288];
static FILE *tr_file;
static uint32_t tr_length;

static uint32_t tr_nodes(void)
{
    const unsigned char *n = tr_count;
    return ((uint32_t)n[0] << 24 | (uint32_t)n[1] << 16 | n[2] << 8 | n[3])
           + 64u - *tr_phase;
}

int tr_begin(unsigned char *ram, unsigned cache, unsigned nodes, unsigned phase)
{
    if (tr_file || cache > 4194304 - sizeof(tr_shadow) ||
        nodes > 4194304 - 4 || phase >= 4194304) return 0;
    char name[4096];
    int len = snprintf(name, sizeof(name), TRACE_DIR "/%ld.bin", (long)getpid());
    if (len < 0 || (size_t)len >= sizeof(name)) return 0;
    tr_file = fopen(name, "wb");
    if (!tr_file) return 0;
    tr_start = ram + cache;
    tr_count = ram + nodes;
    tr_phase = ram + phase;
    tr_length = 0;
    memcpy(tr_shadow, tr_start, sizeof(tr_shadow));
    return 1;
}

static void tr_event(unsigned offset, uint32_t value, unsigned bytes)
{
    if (offset + bytes > sizeof(tr_shadow)) abort();
    uint32_t row[] = {tr_nodes(), offset, bytes == 1 ? 65536u | (value & 255u) : value & 65535u};
    if (fwrite(row, sizeof(row), 1, tr_file) != 1) abort();
    if (bytes == 2) tr_shadow[offset++] = value >> 8;
    tr_shadow[offset] = value;
    ++tr_length;
}

static inline void tr_put(unsigned char *p, uint32_t value, unsigned bytes)
{
    uintptr_t off = (uintptr_t)p - (uintptr_t)tr_start;
    if (__builtin_expect(off < sizeof(tr_shadow), 0)) {
        if (bytes == 4) {
            tr_event(off, value >> 16, 2);
            tr_event(off + 2, value, 2);
        } else {
            tr_event(off, value, bytes);
        }
    }
}

int tr_end(void)
{
    if (!tr_file || fclose(tr_file) || memcmp(tr_shadow, tr_start, sizeof(tr_shadow)))
        return -1;
    tr_file = NULL;
    tr_start = NULL;
    return tr_length;
}
