#include <am.h>
#include <ecos/bsp/console.h>
#include <ecos/time.h>

#ifdef ECOS_HAS_MONOTONIC_TIME
static ecos_time_point_t origin;
static uint64_t last_us;

static uint64_t uptime_us(void)
{
    if (!origin.frequency_hz)
        halt(ECOS_ERR_INVALID_STATE);
    ecos_time_point_t now;
    uint64_t us;
    ecos_err_t err = ecos_time_now(&now);
    if (err == ECOS_OK)
        err = ecos_time_elapsed_us(&origin, &now, &us);
    if (err != ECOS_OK)
        halt(err);
    if (us < last_us)
        halt(ECOS_ERR_INVALID_STATE);
    last_us = us;
    return us;
}
#endif

bool ioe_init(void)
{
    /* The console is ready. Repeated calls must preserve the AM time origin. */
#ifdef ECOS_HAS_MONOTONIC_TIME
    if (!origin.frequency_hz)
        return ecos_time_now(&origin) == ECOS_OK;
#endif
    return true;
}

/* Optional board IOE components override the public entries and delegate
 * registers they do not own to these defaults. */
void ecos_am_base_read(int reg, void *buf)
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
#ifdef ECOS_HAS_MONOTONIC_TIME
        ((AM_TIMER_CONFIG_T *)buf)->present = true;
#endif
        break;
#ifdef ECOS_HAS_MONOTONIC_TIME
    case AM_TIMER_UPTIME:
        *(AM_TIMER_UPTIME_T *)buf = (AM_TIMER_UPTIME_T){ .us = uptime_us() };
        break;
#endif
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

void ecos_am_base_write(int reg, void *buf)
{
    if (!buf || reg != AM_UART_TX)
        halt(1);
    putch(((AM_UART_TX_T *)buf)->data);
}

void ioe_read(int, void *) __attribute__((weak, alias("ecos_am_base_read")));
void ioe_write(int, void *) __attribute__((weak, alias("ecos_am_base_write")));
