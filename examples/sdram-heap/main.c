#include <am.h>
#include <klib.h>
#include <ecos/am/sdram.h>

#define AREA_BYTES (8u * 1024u * 1024u)
#define PIXELS (400u * 300u)

/* Exercise the two allocation paths as a future graphics program would.
 * Only RAM is used. No panel, display controller or pins are configured. */
static int check_buffers(void)
{
    volatile uint32_t *front = heap.start;
    if ((uintptr_t)front % 4096u || (uintptr_t)heap.end - (uintptr_t)front != AREA_BYTES)
        return 1;
    for (size_t i = 0; i < AREA_BYTES / sizeof(*front); ++i)
        front[i] = 0x55000000u ^ i;

    uint32_t *back = calloc(PIXELS, sizeof(*back));
    if (!back) return 2;
    for (size_t i = 0; i < PIXELS; ++i) {
        if (back[i] != 0) {
            free(back);
            return 3;
        }
        back[i] = ~front[i];
    }
    uint32_t *expanded = realloc(back, 2u * PIXELS * sizeof(*back));
    if (!expanded) {
        free(back);
        return 4;
    }
    /* Force a read from the expanded region even in optimized builds. */
    volatile uint32_t *tail = &expanded[2u * PIXELS - 1u];
    *tail = 0xdeadbeefu;
    int status = 0;
    for (size_t i = 0; i < AREA_BYTES / sizeof(*front); ++i) {
        if (front[i] != (0x55000000u ^ i) || (i < PIXELS && expanded[i] != ~front[i])) {
            status = 5;
            break;
        }
    }
    if (*tail != 0xdeadbeefu) status = 6;
    free(expanded);
    return status;
}

int main(const char *args)
{
    (void)args;
    int result = ecos_am_sdram_init(AREA_BYTES);
    if (result != ECOS_OK) {
        putstr("AM SDRAM unavailable\n");
        return result;
    }
    result = check_buffers();
    putstr(result ? "AM SDRAM buffer FAIL\n" : "AM SDRAM 8 MiB area PASS\n");
    return result;
}
