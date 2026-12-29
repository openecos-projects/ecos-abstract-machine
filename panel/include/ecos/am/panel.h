#ifndef ECOS_AM_PANEL_H
#define ECOS_AM_PANEL_H

#include <ecos/error.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Single foreground owner. Initialize AM SDRAM first. Supported logical
 * sizes are 128x128 and 400x300. The physical panel is always 128x128. */
ecos_err_t ecos_am_panel_init(int width, int height);
ecos_err_t ecos_am_panel_deinit(void);

#ifdef __cplusplus
}
#endif
#endif
