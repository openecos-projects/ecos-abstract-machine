#include <am.h>
#include <klib.h>

int main(const char *args)
{
    if (!args || args[0] || (uintptr_t)heap.start >= (uintptr_t)heap.end)
        return 1;
    if (!ioe_init() || !io_read(AM_UART_CONFIG).present)
        return 2;
    putstr("Hello from ECOS AM");
    io_write(AM_UART_TX, '\n');
    return 0;
}
