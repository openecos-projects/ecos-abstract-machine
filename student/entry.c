/* Board adapter. main is renamed only for the imported application sources. */
#include <am.h>
#include "arguments.h"
#ifdef ECOS_AM_SDRAM
#include <ecos/am/sdram.h>
#endif
#ifdef ECOS_AM_PANEL
#include <ecos/am/panel.h>
#endif

int am_main(const char *unused)
{
    (void)unused;
#ifdef ECOS_AM_SDRAM
    int status = ecos_am_sdram_init(8u << 20);
    if (status) return status;
#endif
    if (!ioe_init()) return 1;
#ifdef ECOS_AM_PANEL
    status = ecos_am_panel_init(400, 300);
    if (status) return status;
#endif
#ifdef ECOS_AM_NO_ARGS
    extern int student_main(void);
    int result = student_main();
#else
    extern int student_main(const char *);
    int result = student_main(student_args);
#endif
#ifdef ECOS_AM_PANEL
    status = ecos_am_panel_deinit();
    if (!result) result = status;
#endif
    return result;
}
