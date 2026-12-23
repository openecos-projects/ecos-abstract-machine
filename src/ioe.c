#include <am.h>
#include <ecos/bsp/console.h>

bool ioe_init(void)
{
    /* The TRM entry already initialized the board console. */
    return true;
}

void ioe_read(int reg, void *buf)
{
    if (!buf)
        halt(1);
    switch (reg) {
    case AM_UART_CONFIG:
        *(AM_UART_CONFIG_T *)buf = (AM_UART_CONFIG_T){ .present = true };
        break;
    case AM_UART_RX: {
        uint8_t byte;
        int result = bsp_console_try_read(&byte);
        if (result < 0)
            halt(result);
        ((AM_UART_RX_T *)buf)->data = result == 1 ? (char)byte : (char)-1;
        break;
    }
    case AM_TIMER_CONFIG:
        *(AM_TIMER_CONFIG_T *)buf = (AM_TIMER_CONFIG_T){0};
        break;
    case AM_INPUT_CONFIG:
        *(AM_INPUT_CONFIG_T *)buf = (AM_INPUT_CONFIG_T){0};
        break;
    case AM_GPU_CONFIG:
        *(AM_GPU_CONFIG_T *)buf = (AM_GPU_CONFIG_T){0};
        break;
    case AM_AUDIO_CONFIG:
        *(AM_AUDIO_CONFIG_T *)buf = (AM_AUDIO_CONFIG_T){0};
        break;
    case AM_DISK_CONFIG:
        *(AM_DISK_CONFIG_T *)buf = (AM_DISK_CONFIG_T){0};
        break;
    case AM_NET_CONFIG:
        *(AM_NET_CONFIG_T *)buf = (AM_NET_CONFIG_T){0};
        break;
    default:
        halt(1);
    }
}

void ioe_write(int reg, void *buf)
{
    if (!buf || reg != AM_UART_TX)
        halt(1);
    putch(((AM_UART_TX_T *)buf)->data);
}
