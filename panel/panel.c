#include <am.h>
#include <klib.h>
#include <ecos/am/panel.h>
#include <ecos/board_resources.h>
#include <ecos/bsp/button.h>
#include <ecos/device/st7735.h>

#define WIDTH ECOS_BOARD_DISPLAY_WIDTH
#define HEIGHT ECOS_BOARD_DISPLAY_HEIGHT
_Static_assert(WIDTH == 128 && HEIGHT == 128, "T2-Pico 128x128 display required");

void ecos_am_base_read(int, void *);
void ecos_am_base_write(int, void *);
void ecos_am_input_reset(void);
AM_INPUT_KEYBRD_T ecos_am_next_key(void);

static ecos_st7735_t panel;
static uint32_t *frame;
static AM_GPU_CONFIG_T screen;

ecos_err_t ecos_am_panel_init(int width, int height)
{
    if (frame) return ECOS_ERR_BUSY;
    if (!((width == 128 && height == 128) || (width == 400 && height == 300)))
        return ECOS_ERR_INVALID_ARGUMENT;
    uint32_t *buffer = calloc(width * height, sizeof(*buffer));
    if (!buffer) return ECOS_ERR_NO_MEMORY;
    const ecos_st7735_config_t config = {
        ECOS_BOARD_QSPI_BUS_CONTROLLER, ECOS_BOARD_DISPLAY_CHIP_SELECT,
        ECOS_BOARD_DISPLAY_DC_PORT, ECOS_BOARD_DISPLAY_DC_PIN,
        ECOS_BOARD_DISPLAY_RESET_PORT, ECOS_BOARD_DISPLAY_RESET_PIN,
        ECOS_BOARD_DISPLAY_BACKLIGHT_PORT, ECOS_BOARD_DISPLAY_BACKLIGHT_PIN,
        WIDTH, HEIGHT, ECOS_BOARD_DISPLAY_ROTATION,
        ECOS_BOARD_DISPLAY_HORIZONTAL_OFFSET, ECOS_BOARD_DISPLAY_VERTICAL_OFFSET,
        ECOS_BOARD_QSPI_BUS_CLOCK_DIVIDER,
    };
    ecos_err_t err = bsp_button_init();
    if (err == ECOS_OK) err = ecos_st7735_init(&panel, &config);
    if (err != ECOS_OK) {
        free(buffer);
        return err;
    }
    ecos_am_input_reset();
    frame = buffer;
    screen = (AM_GPU_CONFIG_T){true, false, width, height, width * height * 4};
    return ECOS_OK;
}

ecos_err_t ecos_am_panel_deinit(void)
{
    if (!frame) return ECOS_ERR_NOT_INITIALIZED;
    ecos_err_t err = ecos_st7735_deinit(&panel);
    free(frame);
    frame = NULL;
    screen = (AM_GPU_CONFIG_T){0};
    return err;
}

static uint16_t rgb565(uint32_t color)
{
    return ((color >> 8) & 0xf800u) | ((color >> 5) & 0x07e0u) | ((color >> 3) & 31u);
}

static ecos_err_t present(void)
{
    uint32_t row[WIDTH / 2];
    ecos_err_t err = ecos_st7735_set_window(&panel, 0, 0, WIDTH, HEIGHT);
    /* Fit the 4:3 teaching canvas in the square panel, centered vertically. */
    unsigned rows = screen.width == 400 ? 96 : HEIGHT;
    unsigned top = (HEIGHT - rows) / 2;
    for (unsigned y = 0; y < HEIGHT && err == ECOS_OK; ++y) {
        for (unsigned x = 0; x < WIDTH; x += 2) {
            uint32_t pair = 0;
            if (y >= top && y < top + rows) {
                const uint32_t *src = frame + ((y - top) * screen.height / rows) * screen.width;
                pair = (uint32_t)rgb565(src[x * screen.width / WIDTH]) << 16;
                pair |= rgb565(src[(x + 1) * screen.width / WIDTH]);
            }
            row[x / 2] = pair;
        }
        err = ecos_st7735_write_pixels(&panel, row, WIDTH);
    }
    return err;
}

void ioe_read(int reg, void *buf)
{
    if (!buf) halt(ECOS_ERR_INVALID_ARGUMENT);
    switch (reg) {
    case AM_GPU_CONFIG: *(AM_GPU_CONFIG_T *)buf = screen; break;
    case AM_GPU_STATUS: *(AM_GPU_STATUS_T *)buf = (AM_GPU_STATUS_T){frame != NULL}; break;
    case AM_INPUT_CONFIG: *(AM_INPUT_CONFIG_T *)buf = (AM_INPUT_CONFIG_T){frame != NULL}; break;
    case AM_INPUT_KEYBRD:
        if (!frame) halt(ECOS_ERR_NOT_INITIALIZED);
        *(AM_INPUT_KEYBRD_T *)buf = ecos_am_next_key();
        break;
    default: ecos_am_base_read(reg, buf);
    }
}

void ioe_write(int reg, void *buf)
{
    if (reg != AM_GPU_FBDRAW) {
        ecos_am_base_write(reg, buf);
        return;
    }
    if (!frame) halt(ECOS_ERR_NOT_INITIALIZED);
    const AM_GPU_FBDRAW_T *d = buf;
    if (!d || d->w < 0 || d->h < 0 || d->w > screen.width || d->h > screen.height ||
        (d->w && d->h && !d->pixels)) halt(ECOS_ERR_INVALID_ARGUMENT);
    /* Reject disjoint rectangles before negating coordinates (including INT_MIN). */
    if (d->w && d->h && d->x > -d->w && d->x < screen.width &&
        d->y > -d->h && d->y < screen.height) {
        int left = d->x < 0 ? -d->x : 0;
        int right = d->w < screen.width - d->x ? d->w : screen.width - d->x;
        for (int y = d->y < 0 ? -d->y : 0; y < d->h && d->y + y < screen.height; ++y)
            memcpy(frame + (d->y + y) * screen.width + (d->x + left),
                   (const uint32_t *)d->pixels + y * d->w + left, (right - left) * 4u);
    }
    if (d->sync) {
        ecos_err_t err = present();
        if (err != ECOS_OK) {
            (void)ecos_am_panel_deinit();
            halt(err);
        }
    }
}
