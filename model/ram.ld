/* Unicorn-only RV32 machine. It is not a flashable board image. */
OUTPUT_ARCH(riscv)
ENTRY(_start)
MEMORY { RAM (rwx) : ORIGIN = 0x80000000, LENGTH = 128M }
PHDRS { code PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); }
SECTIONS {
    .text : { KEEP(*(.text.start)) *(.text .text.*) *(.rodata .rodata.* .srodata*) } > RAM :code
    .data ALIGN(4096) : { *(.data .data.* .sdata .sdata.*) } > RAM :data
    .bss ALIGN(4096) (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) } > RAM :data
    _heap_start = ALIGN(16);
    _stack_pointer = ORIGIN(RAM) + LENGTH(RAM);
    _heap_end = _stack_pointer - 1024K;
    ASSERT(_heap_start + 4096 <= _heap_end, "AM model RAM exhausted")
}
