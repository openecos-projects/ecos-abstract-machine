/* CL1 machine-mode AM backend. The SDK owns reset and the CLINT driver.
 * CTE takes the direct trap vector for the lifetime of this application. */
#include <am.h>
#include <ecos/arch/riscv.h>
#include <ecos/driver/clint.h>

#if !defined(CONFIG_SOC_CL1_2606) && !defined(CONFIG_SOC_CL1_2512)
#error "am-cte-cl1 requires CL1-2606 or CL1-2512"
#endif

#define MTIE (1u << 7)
#define TICKS_PER_SECOND 100u
#define TIMER_CAUSE 0x80000007u
#define MACHINE_ECALL 11u

extern void ecos_cl1_early_trap(void);
extern void am_trap(void);
/* The SDK links its PLIC trap object directly whenever a driver needs it.
 * Reject both initialization orders before either vector can be displaced. */
extern void ecos_cl1_2512_machine_trap_entry(void) __attribute__((weak));
extern void ecos_cl1_2606_machine_trap_entry(void) __attribute__((weak));
static Context *(*dispatch)(Event, Context *);
static uint64_t deadline;
static bool armed;
static bool handling;

static uintptr_t vector(void)
{
    uintptr_t value;
    __asm__ volatile("csrr %0, mtvec" : "=r"(value) :: "memory");
    return value;
}

static uintptr_t sources(void)
{
    uintptr_t value;
    __asm__ volatile("csrr %0, mie" : "=r"(value) :: "memory");
    return value;
}

bool cte_init(Context *(*handler)(Event, Context *))
{
    if (!handler || dispatch || ienabled() || sources() ||
        ecos_cl1_2512_machine_trap_entry || ecos_cl1_2606_machine_trap_entry ||
        vector() != (uintptr_t)ecos_cl1_early_trap) return false;
    dispatch = handler;
    ecos_riscv_mtvec_write((uintptr_t)am_trap);
    if (vector() == (uintptr_t)am_trap) return true;
    ecos_riscv_mtvec_write((uintptr_t)ecos_cl1_early_trap);
    dispatch = NULL;
    return false;
}

/* MTIP may remain asserted briefly after mtimecmp was advanced. Do not
 * charge a second time slice for that same deadline. No catch-up bursts. */
static bool rearm(void)
{
    ecos_clint_value_t counter;
    int error = ecos_clint_get_mtime(&counter);
    if (error != ECOS_OK) halt(error);
    uint64_t now = ((uint64_t)counter.high << 32) | counter.low;
    if (armed && now < deadline) return false;
    uint32_t period = ecos_clint_get_frequency_hz() / TICKS_PER_SECOND;
    if (!period || now > UINT64_MAX - period) halt(ECOS_ERR_INVALID_STATE);
    deadline = now + period;
    ecos_clint_value_t next = { .low = (uint32_t)deadline, .high = (uint32_t)(deadline >> 32) };
    error = ecos_clint_set_mtimecmp(&next);
    if (error != ECOS_OK) halt(error);
    armed = true;
    return true;
}

void iset(bool enable)
{
    ecos_riscv_mstatus_clear(ECOS_RISCV_MSTATUS_MIE);
    if (!enable) return;
    if (!dispatch || handling || vector() != (uintptr_t)am_trap || sources() != (armed ? MTIE : 0u))
        halt(ECOS_ERR_INVALID_STATE);
    if (!armed) {
        rearm();
        ecos_riscv_mie_set(MTIE);
        if (!(sources() & MTIE)) halt(ECOS_ERR_UNSUPPORTED);
    }
    ecos_riscv_mstatus_set(ECOS_RISCV_MSTATUS_MIE);
}

Context *am_dispatch(Context *ctx)
{
    if (handling) halt(ECOS_ERR_INVALID_STATE);
    handling = true;
    Event ev = { .cause = ctx->mcause };
    if (ctx->mcause == MACHINE_ECALL) {
        ev.event = ctx->GPR1 == UINT32_MAX ? EVENT_YIELD : EVENT_SYSCALL;
        ctx->mepc += 4;
    } else if (ctx->mcause == TIMER_CAUSE && armed) {
        if (!rearm()) {
            handling = false;
            return ctx;
        }
        ev.event = EVENT_IRQ_TIMER;
    } else {
        ev.event = EVENT_ERROR;
    }
    Context *next = dispatch(ev, ctx);
    if (!next || ((uintptr_t)next & 15u) || !next->mepc || (next->mepc & 1u) ||
        !next->gpr[2] || (next->gpr[2] & 15u) || (next->mstatus & 0x1800u) != 0x1800u)
        halt(ECOS_ERR_INVALID_STATE);
    handling = false;
    return next;
}
