.section .text.start,"ax"
.globl _start
_start:
    la sp, _stack_pointer
    call main
    tail halt

/* Layout checked against the upstream RV32 Context in cte.c. */
.section .text.trap,"ax"
.balign 4
.globl am_trap
am_trap:
    addi sp, sp, -144
    sw zero, 8(sp)
    sw ra, 12(sp)
    .irp n,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
        sw x\n, (8+4*\n)(sp)
    .endr
    addi t0, sp, 144
    sw t0, 16(sp)
    csrr t0, mepc
    sw t0, 0(sp)
    csrr t0, mcause
    sw t0, 4(sp)
    csrr t0, mstatus
    sw t0, 136(sp)
    sw zero, 140(sp)
    mv a0, sp
    call am_dispatch
    mv sp, a0
    lw t0, 0(sp)
    csrw mepc, t0
    lw t0, 136(sp)
    csrw mstatus, t0
    lw ra, 12(sp)
    .irp n,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
        lw x\n, (8+4*\n)(sp)
    .endr
    lw sp, 16(sp)
    mret
