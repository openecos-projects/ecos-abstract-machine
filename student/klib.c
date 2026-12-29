/* Small AM compatibility helpers, overridable by a course implementation. */
#include <am.h>
#include <klib.h>

#define OPTIONAL __attribute__((weak))
static unsigned seed = 1;

OPTIONAL void srand(unsigned value) { seed = value; }
OPTIONAL int rand(void)
{
    seed = seed * 1103515245u + 12345u;
    return (seed >> 16) & 0x7fff;
}

OPTIONAL int abs(int value) { return value < 0 ? -value : value; }
OPTIONAL void exit(int status) { halt(status); }
OPTIONAL char *strcat(char *dst, const char *src)
{
    strcpy(dst + strlen(dst), src);
    return dst;
}

OPTIONAL char *strrchr(const char *s, int value)
{
    const char *last = NULL;
    do {
        if (*s == (char)value) last = s;
    } while (*s++);
    return (char *)last;
}

OPTIONAL int atoi(const char *s)
{
    while (*s == ' ' || (*s >= '\t' && *s <= '\r')) ++s;
    int negative = *s == '-';
    if (negative || *s == '+') ++s;
    unsigned value = 0;
    while (*s >= '0' && *s <= '9') value = value * 10u + (unsigned)(*s++ - '0');
    return (int)(negative ? 0u - value : value);
}

OPTIONAL int vsprintf(char *buf, const char *fmt, va_list args)
{
    return vsnprintf(buf, SIZE_MAX, fmt, args);
}

OPTIONAL int sprintf(char *buf, const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    int result = vsprintf(buf, fmt, args);
    va_end(args);
    return result;
}
