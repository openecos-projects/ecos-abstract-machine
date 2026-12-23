"""Run the linked L4 am-hello ELF from main with a simulated BSP console."""
import sys
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV32, UC_HOOK_CODE
from unicorn.riscv_const import UC_RISCV_REG_A0, UC_RISCV_REG_A1, UC_RISCV_REG_RA, UC_RISCV_REG_SP, UC_RISCV_REG_PC


def check(elf, init_result, write_result, expected, status):
    cpu = Uc(UC_ARCH_RISCV, UC_MODE_RISCV32)
    cpu.mem_map(0xc0000000, 0x800000)
    for name in ('.text', '.rodata', '.data'):
        section = elf.get_section_by_name(name)
        cpu.mem_write(section['sh_addr'], section.data())
    symbols = {sym.name: sym['st_value'] for sym in elf.get_section_by_name('.symtab').iter_symbols()}
    assert symbols['main'] == symbols['_text_op']
    cpu.reg_write(UC_RISCV_REG_SP, symbols['_heap_start'])
    output = bytearray()
    exit_codes = []

    def intercept(cpu, pc, size, data):
        if pc == symbols['halt']:
            exit_codes.append(cpu.reg_read(UC_RISCV_REG_A0))
            cpu.emu_stop()
            return
        if pc == symbols['bsp_console_init']:
            result = init_result
        elif pc == symbols['bsp_console_try_read']:
            if incoming:
                cpu.mem_write(cpu.reg_read(UC_RISCV_REG_A0), incoming)
            result = len(incoming)
        elif pc == symbols['bsp_console_write']:
            assert cpu.reg_read(UC_RISCV_REG_A1) == 1
            if write_result == 1:
                output.extend(cpu.mem_read(cpu.reg_read(UC_RISCV_REG_A0), 1))
            result = write_result
        else:
            return
        cpu.reg_write(UC_RISCV_REG_A0, result & 0xffffffff)
        cpu.reg_write(UC_RISCV_REG_PC, cpu.reg_read(UC_RISCV_REG_RA))

    incoming = b''
    cpu.hook_add(UC_HOOK_CODE, intercept)
    cpu.emu_start(symbols['main'], 0, count=50000)
    assert output == expected, output
    assert exit_codes == [status & 0xffffffff], exit_codes

    if status != 0:
        return

    # Exercise the nonblocking receive path and the unsupported timer probe.
    buf = symbols['_heap_start']
    for reg, incoming, expected in [(3, b'', b'\xff'), (3, b'Z', b'Z'), (4, b'', b'\0\0')]:
        cpu.mem_write(buf, b'\x55\x55')
        cpu.reg_write(UC_RISCV_REG_SP, buf)
        cpu.reg_write(UC_RISCV_REG_RA, buf)
        cpu.reg_write(UC_RISCV_REG_A0, reg)
        cpu.reg_write(UC_RISCV_REG_A1, buf)
        cpu.emu_start(symbols['ioe_read'], buf, count=5000)
        assert cpu.reg_read(UC_RISCV_REG_PC) == buf
        assert cpu.mem_read(buf, len(expected)) == expected


if __name__ == '__main__':
    with open(sys.argv[1], 'rb') as stream:
        elf = ELFFile(stream)
        check(elf, 0, 1, b'Hello from ECOS AM\n', 0)
        check(elf, -2, 1, b'', -2)
        check(elf, 0, 0, b'', 1)
    print('L4 AM entry, console output and error paths passed')
