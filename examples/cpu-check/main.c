#include <am.h>
#include <klib.h>

/* Volatile operands keep the operations observable on both RV32E and RV32IMC. */
static volatile uint32_t word = 0x80000001u;
static volatile uint32_t shift = 7;

int main(const char *args)
{
    (void)args;
    uint32_t x = word, n = shift;
    if (n >= 32 || (x << n) != 0x80u || (x >> n) != 0x01000000u ||
        ((int32_t)x >> n) != -16777216 || x + x != 2u) {
        putstr("AM CPU arithmetic FAIL\n");
        return 1;
    }

    uintptr_t start = (uintptr_t)heap.start, end = (uintptr_t)heap.end;
    if (end <= start || end - start < 8) {
        putstr("AM CPU heap too small\n");
        return 2;
    }
    unsigned char *bytes = heap.start;
    memcpy(bytes, &x, sizeof(x));
    memmove(bytes + 1, bytes, sizeof(x));
    const unsigned char expected[] = {1, 1, 0, 0, 0x80};
    if (memcmp(bytes, expected, sizeof(expected)) != 0) {
        putstr("AM CPU memory FAIL\n");
        return 3;
    }
    putstr("AM CPU check PASS\n");
    return 0;
}
