#include <am.h>
#include <ecos/bsp/console.h>

extern char _heap_start[], _heap_end[];
extern int am_main(const char *args);

Area heap = { _heap_start, _heap_end };
volatile int ecos_am_exit_code;

void halt(int code)
{
#if defined(CONFIG_SOC_CL1_2606) || defined(CONFIG_SOC_CL1_2512)
    /* A pending machine timer must not resume another AM task after halt. */
    __asm__ volatile("csrci mstatus, 8" ::: "memory");
#endif
    /* Keep the result visible to a debugger without requiring EBREAK or WFI. */
    ecos_am_exit_code = code;
    for (;;) {
    }
}

void putch(char ch)
{
    if (bsp_console_write(&ch, 1) != 1)
        halt(1);
}

/* Only application sources are compiled with main=am_main. The SDK loader
 * still enters an ordinary main(void), including on L4's PSRAM layout. */
int main(void)
{
    int result = bsp_console_init();
    if (result < 0)
        halt(result);
    halt(am_main(""));
}
