#include <am.h>
#include <ecos/arch/riscv.h>

extern void am_trap(void);
static Context *(*dispatch)(Event, Context *);

bool cte_init(Context *(*handler)(Event, Context *))
{
    if (!handler) return false;
    dispatch = handler;
    ecos_riscv_mtvec_write((uintptr_t)am_trap);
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

void iset(bool enable)
{
    if (enable) ecos_riscv_mstatus_set(ECOS_RISCV_MSTATUS_MIE);
    else ecos_riscv_mstatus_clear(ECOS_RISCV_MSTATUS_MIE);
}
