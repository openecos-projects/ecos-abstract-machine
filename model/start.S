.section .text.start,"ax"
.globl _start
_start:
    la sp, _stack_pointer
    call main
    tail halt
