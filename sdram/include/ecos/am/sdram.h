#ifndef ECOS_AM_SDRAM_H
#define ECOS_AM_SDRAM_H

#include <ecos/error.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Before any use of Area heap, reserve a page-aligned region for the rest
 * of this boot. A successful reservation also enables Klib allocation from
 * the remaining external pool. Single-hart, serialized calls only. */
ecos_err_t ecos_am_sdram_init(size_t bytes);

#ifdef __cplusplus
}
#endif
#endif
