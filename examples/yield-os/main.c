/* Adapted from NJU-ProjectN/am-kernels kernels/yield-os. See LICENSE. */
#include <am.h>
#include <klib-macros.h>

#define STACK_SIZE 4096
#define GUARD 0x5949454cu
typedef struct {
  Context *cp;
  _Alignas(16) volatile uint32_t guard[4];
  uint8_t stack[STACK_SIZE];
} PCB;
static PCB pcb[2], *current;

static void f(void *arg) {
  while (1) {
    putch("?AB"[(uintptr_t)arg > 2 ? 0 : (uintptr_t)arg]);
    for (int volatile i = 0; i < 100000; i++) ;
    yield();
  }
}

static Context *schedule(Event ev, Context *prev) {
  if (ev.event != EVENT_YIELD || ienabled()) halt(2);
  if (current) {
    if (current->guard[3] != GUARD) halt(3);
    current->cp = prev;
  }
  current = (current == &pcb[0] ? &pcb[1] : &pcb[0]);
  return current->cp;
}

int main(const char *args) {
  (void)args;
  if (!cte_init(schedule)) return 1;
  for (uintptr_t i = 0; i < LENGTH(pcb); ++i) {
    pcb[i].guard[3] = GUARD;
    Area area = RANGE(pcb[i].stack, pcb[i].stack + STACK_SIZE);
    pcb[i].cp = kcontext(area, f, (void *)(i + 1));
    if (!pcb[i].cp) return 4;
  }
  yield();
  panic("Should not reach here!");
}
