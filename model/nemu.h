/* NEMU provides its own logging and symbol export macros. */
#include <inttypes.h>
#include <klib.h>
#undef static_assert
#define static_assert _Static_assert
#undef panic
#undef __EXPORT
#ifndef PRIu64
#define PRIu64 "llu"
#endif
