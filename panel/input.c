#include <am.h>
#include <ecos/bsp/button.h>
#include <ecos/bsp/console.h>

static bool pressed;
static int release;

void ecos_am_input_reset(void)
{
    pressed = false;
    release = AM_KEY_NONE;
}

static int decode(uint8_t byte)
{
    static const int letters[] = {
        AM_KEY_A, AM_KEY_B, AM_KEY_C, AM_KEY_D, AM_KEY_E, AM_KEY_F, AM_KEY_G,
        AM_KEY_H, AM_KEY_I, AM_KEY_J, AM_KEY_K, AM_KEY_L, AM_KEY_M, AM_KEY_N,
        AM_KEY_O, AM_KEY_P, AM_KEY_Q, AM_KEY_R, AM_KEY_S, AM_KEY_T, AM_KEY_U,
        AM_KEY_V, AM_KEY_W, AM_KEY_X, AM_KEY_Y, AM_KEY_Z,
    };
    if (byte >= 'A' && byte <= 'Z') return letters[byte - 'A'];
    if (byte >= 'a' && byte <= 'z') return letters[byte - 'a'];
    switch (byte) {
    case 27: return AM_KEY_ESCAPE;
    case '\r': return AM_KEY_RETURN;
    case '8': return AM_KEY_UP;
    case '2': return AM_KEY_DOWN;
    case '4': return AM_KEY_LEFT;
    case '6': return AM_KEY_RIGHT;
    default: return AM_KEY_NONE;
    }
}

AM_INPUT_KEYBRD_T ecos_am_next_key(void)
{
    if (release) {
        int key = release;
        release = AM_KEY_NONE;
        return (AM_INPUT_KEYBRD_T){false, key};
    }
    int state = bsp_button_get_state(BSP_BUTTON_0);
    if (state < 0) halt(state);
    if ((state == BSP_BUTTON_PRESSED) != pressed) {
        pressed = !pressed;
        return (AM_INPUT_KEYBRD_T){pressed, AM_KEY_SPACE};
    }
    uint8_t byte;
    int n = bsp_console_try_read(&byte);
    if (n < 0) halt(n);
    if (n == 1) release = decode(byte);
    return (AM_INPUT_KEYBRD_T){release != AM_KEY_NONE, release};
}
