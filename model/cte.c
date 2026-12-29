#include <am.h>
#include <ecos/arch/riscv.h>

_Static_assert(sizeof(Context) == 144 && offsetof(Context, mepc) == 0 &&
               offsetof(Context, mcause) == 4 && offsetof(Context, gpr) == 8 &&
               offsetof(Context, mstatus) == 136, "AM RV32 trap ABI");

extern void am_trap(void);
static Context *(*dispatch)(Event, Context *);

bool cte_init(Context *(*handler)(Event, Context *))
{
    if (!handler) return false;
    dispatch = handler;
    __asm__ volatile("csrw mtvec, %0" :: "r"(am_trap) : "memory");
    return true;
}

Context *am_dispatch(Context *ctx)
{
    Event ev = { .event = EVENT_ERROR, .cause = ctx->mcause };
    if (ctx->mcause == 11) {
        ev.event = ctx->gpr[17] == UINT32_MAX ? EVENT_YIELD : EVENT_SYSCALL;
        ctx->mepc += 4;
    } else if (ctx->mcause == 0x80000007u) {
        ev.event = EVENT_IRQ_TIMER;
    }
    Context *next = dispatch(ev, ctx);
    if (!next) halt(1);
    return next;
}

void yield(void)
{
    __asm__ volatile("li a7, -1; ecall" ::: "a7", "memory");
}

bool ienabled(void)
{
    uintptr_t status;
    __asm__ volatile("csrr %0, mstatus" : "=r"(status));
    return (status & 8) != 0;
}

void iset(bool enable)
{
    if (enable) __asm__ volatile("csrsi mstatus, 8" ::: "memory");
    else __asm__ volatile("csrci mstatus, 8" ::: "memory");
}

static void returned(void) { halt(0); }

Context *kcontext(Area stack, void (*entry)(void *), void *arg)
{
    uintptr_t top = (uintptr_t)stack.end & ~(uintptr_t)15;
    if (!entry || !stack.start || top < (uintptr_t)stack.start ||
        top - (uintptr_t)stack.start < sizeof(Context)) return NULL;
    Context *ctx = (Context *)top - 1;
    *ctx = (Context){ .mepc = (uintptr_t)entry, .mstatus = 0x1880 };
    ctx->gpr[1] = (uintptr_t)returned;
    ctx->gpr[2] = top;
    ctx->gpr[10] = (uintptr_t)arg;
    return ctx;
}

/* Only one hart exists. Interrupt exclusion serializes task exchanges. */
int cpu_current(void) { return 0; }
int cpu_count(void) { return 1; }
bool mpe_init(void (*entry)(void))
{
    if (!entry) return false;
    entry();
    return true;
}
int atomic_xchg(int *addr, int value)
{
    uintptr_t saved = ecos_riscv_irq_save();
    int old = *addr;
    *addr = value;
    ecos_riscv_irq_restore(saved);
    return old;
}
