#include <am.h>
#include <klib.h>
#include <ecos/am/sdram.h>
#include <ecos/heap.h>

#define PAGE_SIZE 4096u

/* Keep the entire allocation live, including both alignment gaps. No
 * registration of raw SDRAM here: startup owns controller and pool setup. */
static void *reservation;

ecos_err_t ecos_am_sdram_init(size_t bytes)
{
    if (reservation) return ECOS_ERR_BUSY;
    if (!bytes || bytes % PAGE_SIZE || bytes > SIZE_MAX - (PAGE_SIZE - 1u))
        return ECOS_ERR_INVALID_ARGUMENT;
#ifndef CONFIG_BOARD_SDRAM_HEAP
    return ECOS_ERR_NOT_INITIALIZED;
#else
    void *base = ecos_heap_alloc(ECOS_HEAP_ZONE_EXTERNAL, bytes + PAGE_SIZE - 1u);
    if (!base) return ECOS_ERR_NO_MEMORY;
    uintptr_t start = ROUNDUP(base, (uintptr_t)PAGE_SIZE);
    heap = (Area){ (void *)start, (void *)(start + bytes) };
    reservation = base;
    return ECOS_OK;
#endif
}

/* Klib allocations must not overlap the range used by AM programs with
 * their own bump allocator. Never fall back to the linker-owned DSRAM. */
void *malloc(size_t size)
{
    return reservation ? ecos_heap_alloc(ECOS_HEAP_ZONE_EXTERNAL, size) : NULL;
}

void *calloc(size_t count, size_t size)
{
    return reservation ? ecos_heap_calloc(ECOS_HEAP_ZONE_EXTERNAL, count, size) : NULL;
}

void *realloc(void *ptr, size_t size)
{
    if (!ptr) return malloc(size);
    if (!reservation || ptr == reservation) return NULL;
    return ecos_heap_realloc(ptr, size);
}

void free(void *ptr)
{
    if (reservation && ptr != reservation) ecos_heap_free(ptr);
}
