#include <am.h>
#include <ecos/arch/riscv.h>

_Static_assert(sizeof(Context) == 144 && offsetof(Context, mepc) == 0 &&
               offsetof(Context, mcause) == 4 && offsetof(Context, gpr) == 8 &&
               offsetof(Context, mstatus) == 136 && offsetof(Context, pdir) == 140,
               "AM RV32 trap ABI");

void yield(void)
{
    __asm__ volatile("li a7, -1; ecall" ::: "a7", "memory");
}

bool ienabled(void)
{
    return (ecos_riscv_mstatus_read() & ECOS_RISCV_MSTATUS_MIE) != 0;
}

static void returned(void) { halt(0); }

Context *kcontext(Area stack, void (*entry)(void *), void *arg)
{
    uintptr_t top = (uintptr_t)stack.end & ~(uintptr_t)15;
    /* Reserve space for the first trap and C dispatch on the task stack. */
    if (!entry || ((uintptr_t)entry & 1u) || !stack.start || top < (uintptr_t)stack.start ||
        top - (uintptr_t)stack.start < 1024u) return NULL;
    Context *ctx = (Context *)top - 1;
    *ctx = (Context){ .mepc = (uintptr_t)entry, .mstatus = 0x1880 };
    ctx->gpr[1] = (uintptr_t)returned;
    ctx->gpr[2] = top;
    __asm__ volatile("mv %0, gp" : "=r"(ctx->gpr[3]));
    __asm__ volatile("mv %0, tp" : "=r"(ctx->gpr[4]));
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
