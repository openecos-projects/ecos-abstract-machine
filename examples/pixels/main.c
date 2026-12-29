#include <am.h>
#include <klib.h>
#include <ecos/am/sdram.h>
#include <ecos/am/panel.h>

static void tile(int x, int y, uint32_t color)
{
    uint32_t pixels[8 * 8];
    for (int i = 0; i < 64; ++i) pixels[i] = color;
    io_write(AM_GPU_FBDRAW, x, y, pixels, 8, 8, false);
}

int main(const char *args)
{
    (void)args;
    int err = ecos_am_sdram_init(8u << 20);
    if (err) return err;
    if (!ioe_init()) return 1;
    err = ecos_am_panel_init(128, 128);
    if (err) return err;
    AM_GPU_CONFIG_T screen = io_read(AM_GPU_CONFIG);
    if (!screen.present || screen.width != 128 || screen.height != 128 ||
        !io_read(AM_GPU_STATUS).ready || !io_read(AM_INPUT_CONFIG).present) return 2;
    tile(-4, -4, 0xff0000);
    tile(124, 124, 0x0000ff);
    int x = 60, y = 60;
    bool green = true;
    putstr("AM pixels: 8246 move, USER color, Esc exit\n");
    for (;;) {
        tile(x, y, green ? 0x00ff00 : 0xffff00);
        io_write(AM_GPU_FBDRAW, 0, 0, NULL, 0, 0, true);
        AM_INPUT_KEYBRD_T key;
        do { key = io_read(AM_INPUT_KEYBRD); } while (!key.keydown);
        if (key.keycode == AM_KEY_ESCAPE) break;
        tile(x, y, 0);
        switch (key.keycode) {
        case AM_KEY_UP:    if (y > 0) y -= 4; break;
        case AM_KEY_DOWN:  if (y < 120) y += 4; break;
        case AM_KEY_LEFT:  if (x > 0) x -= 4; break;
        case AM_KEY_RIGHT: if (x < 120) x += 4; break;
        case AM_KEY_SPACE: green = !green; break;
        default: break;
        }
    }
    err = ecos_am_panel_deinit();
    if (!err) putstr("AM pixels stopped\n");
    return err;
}
