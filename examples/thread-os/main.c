/* Adapted from NJU-ProjectN/am-kernels kernels/thread-os. See LICENSE. */
#include <am.h>
#include <klib.h>
#include <klib-macros.h>

#define GUARD 0x54485244u
typedef struct task {
  const char *name;
  struct task *next;
  void (*entry)(void *);
  Context *context;
  _Alignas(16) volatile uint32_t guard[4];
  uint8_t stack[2048];
} Task;

static Task *current;
volatile uint32_t timer_switches;

// user-defined tasks

static int locked;
static void lock(void)   { while (atomic_xchg(&locked, 1)); }
static void unlock(void) { atomic_xchg(&locked, 0); }

static void func(void *arg) {
  /* Arm only after the first yield has selected a task. */
  iset(true);
  while (1) {
    lock();
    if (printf("Thread-%s on CPU #%d\n", (const char *)arg, cpu_current()) < 0) halt(5);
    unlock();
    for (int volatile i = 0; i < 100000; i++) ;
  }
}

/* Keep zero-initialized stacks out of the flash image. */
static const char *const names[] = { "A", "B", "C", "D", "E" };
static Task tasks[LENGTH(names)];

static Context *on_interrupt(Event ev, Context *ctx) {
  if (ienabled()) halt(2);
  if (!current) {
    if (ev.event != EVENT_YIELD) halt(2);
    current = &tasks[0];
  } else {
    if (ev.event != EVENT_IRQ_TIMER) halt(2);
    if (current->guard[3] != GUARD) halt(3);
    current->context = ctx;
    ++timer_switches;
  }
  current = current->next;
  return current->context;
}

static void mp_entry(void) {
  yield();
  halt(6);
}

int main(const char *args) {
  (void)args;
  if (cpu_count() != 1 || !cte_init(on_interrupt)) return 1;

  for (size_t i = 0; i < LENGTH(tasks); i++) {
    Task *task = &tasks[i];
    task->name = names[i];
    task->entry = func;
    task->guard[3] = GUARD;
    Area stack = RANGE(task->stack, task->stack + sizeof task->stack);
    task->context = kcontext(stack, task->entry, (void *)task->name);
    if (!task->context) return 4;
    task->next = &tasks[(i + 1) % LENGTH(tasks)];
  }
  return mpe_init(mp_entry) ? 6 : 7;
}
