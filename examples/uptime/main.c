#include <am.h>
#include <klib.h>

int main(const char *args)
{
    (void)args;
    if (!ioe_init() || !io_read(AM_TIMER_CONFIG).present) {
        putstr("AM timer unavailable\n");
        return 1;
    }

    uint64_t start = io_read(AM_TIMER_UPTIME).us;
    /* A stopped clock must not hang the example. */
    for (unsigned n = 0; n < 4096; ++n) {
        uint64_t now = io_read(AM_TIMER_UPTIME).us;
        if (now - start >= 1000) {
            putstr("AM uptime advanced 1 ms\n");
            return 0;
        }
    }
    putstr("AM timer poll limit\n");
    return 2;
}
