/* Device side of the RV32 teaching model. No addresses here belong to a Board. */
#include <am.h>
#include <klib.h>
#include <ecos/bsp/console.h>
#include <ecos/libc/stdio.h>
#include <ecos/hal/time.h>
#include <ecos/heap.h>

#define PORT(offset) (*(volatile uint32_t *)(0x10000000u + (offset)))
#define WIDTH 400
#define HEIGHT 300
uint32_t model_pixels[HEIGHT][WIDTH];
char model_args[128];
char model_output[4096];
static uint32_t used;

/* The SDK loader supplies zeroed RAM. The model injects arguments before reset. */
int am_main(const char *unused)
{
    (void)unused;
    /* NEMU samples the timer in init_rand before initializing its devices. */
    if (!ioe_init()) return 1;
#if defined(KERNEL_NOARGS)
    extern int kernel_main(void);
    return kernel_main();
#elif defined(KERNEL_NEMU)
    extern int kernel_main(int, char **);
    return kernel_main(0, NULL);
#else
    extern int kernel_main(const char *);
    return kernel_main(model_args);
#endif
}

static int output(void *ctx, const char *text, size_t size)
{
    (void)ctx;
    return bsp_console_write(text, size);
}

ecos_err_t bsp_console_init(void) { return ecos_stdio_set_writer(output, NULL); }
int bsp_console_try_read(uint8_t *byte) { (void)byte; return 0; }
int bsp_console_write(const char *text, size_t size)
{
    for (size_t i = 0; i < size; ++i) {
        model_output[used++] = text[i];
        if (used == sizeof(model_output) || text[i] == '\n') {
            PORT(4) = used;
            used = 0;
        }
    }
    return (int)size;
}

ecos_err_t hal_time_read(ecos_time_point_t *point)
{
    /* Host publishes both words on the low-word read. */
    uint32_t low = PORT(0);
    point->ticks = ((uint64_t)PORT(16) << 32) | low;
    point->frequency_hz = 1000000;
    return ECOS_OK;
}

void basic_read(int, void *);
void basic_write(int, void *);
void ioe_read(int reg, void *buf)
{
    if (!buf) halt(1);
    switch (reg) {
    case AM_GPU_CONFIG:
        *(AM_GPU_CONFIG_T *)buf = (AM_GPU_CONFIG_T){true, false, WIDTH, HEIGHT, sizeof(model_pixels)};
        break;
    case AM_GPU_STATUS:
        *(AM_GPU_STATUS_T *)buf = (AM_GPU_STATUS_T){true};
        break;
    case AM_INPUT_CONFIG:
        *(AM_INPUT_CONFIG_T *)buf = (AM_INPUT_CONFIG_T){true};
        break;
    case AM_INPUT_KEYBRD: {
        unsigned key = PORT(8);
        *(AM_INPUT_KEYBRD_T *)buf = (AM_INPUT_KEYBRD_T){(key & 0x8000) != 0, key & 0x7fff};
        break;
    }
    case AM_TIMER_CONFIG:
        *(AM_TIMER_CONFIG_T *)buf = (AM_TIMER_CONFIG_T){true, true};
        break;
    case AM_TIMER_RTC: {
        unsigned seconds = PORT(20);
        *(AM_TIMER_RTC_T *)buf = (AM_TIMER_RTC_T){2000, 1, 1, seconds / 3600 % 24,
                                                 seconds / 60 % 60, seconds % 60};
        break;
    }
    default: basic_read(reg, buf);
    }
}

void ioe_write(int reg, void *buf)
{
    if (!buf) halt(1);
    if (reg != AM_GPU_FBDRAW) {
        basic_write(reg, buf);
        return;
    }
    AM_GPU_FBDRAW_T *d = buf;
    if (d->w < 0 || d->h < 0 || d->w > WIDTH || d->h > HEIGHT ||
        (d->w && d->h && !d->pixels)) halt(1);
    if (d->x > -d->w && d->x < WIDTH && d->y > -d->h && d->y < HEIGHT) {
        int start = d->x < 0 ? -d->x : 0;
        int end = d->w < WIDTH - d->x ? d->w : WIDTH - d->x;
        for (int i = 0; i < d->h && d->y + i < HEIGHT; ++i) {
            if (d->y + i < 0 || start >= end) continue;
            memcpy(&model_pixels[d->y + i][d->x + start],
                   (uint32_t *)d->pixels + i * d->w + start, (end - start) * sizeof(uint32_t));
        }
    }
    if (d->sync) PORT(12) = 1;
}

/* Only the optional model owns this allocator. Reserve a separate arena, so
 * programs which explicitly use AM heap.start cannot overlap malloc storage. */
#ifdef KERNEL_NEMU
#define POOL_MB 33  /* NEMU reserves a 32 MiB MMIO arena in one allocation. */
#else
#define POOL_MB 4
#endif
static _Alignas(max_align_t) unsigned char pool[POOL_MB * 1024 * 1024];
void *malloc(size_t size)
{
    static bool ready;
    if (!ready) {
        if (ecos_heap_add_pool((uintptr_t)pool, sizeof(pool), ECOS_HEAP_ZONE_INTERNAL)) return NULL;
        ready = true;
    }
    return ecos_heap_malloc(size);
}
void free(void *p) { ecos_heap_free(p); }
static unsigned seed = 1;
void srand(unsigned value) { seed = value; }
int rand(void)
{
    seed = seed * 1103515245u + 12345u;
    return (seed >> 16) & 0x7fff;
}
int abs(int x) { return x < 0 ? -x : x; }
char *strcat(char *dst, const char *src)
{
    strcpy(dst + strlen(dst), src);
    return dst;
}
int sprintf(char *buf, const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    int result = vsnprintf(buf, SIZE_MAX, fmt, args);
    va_end(args);
    return result;
}
