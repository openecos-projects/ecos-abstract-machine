"""Execute a built student BIN without imposing a particular lab's transcript."""
import json
from pathlib import Path
import sys
import time

from unicorn import UC_HOOK_MEM_WRITE, riscv_const as reg
from rv32 import Image


def execute(project, timeout):
    image = Image(project)
    symbols = image.symbols
    deadline = time.monotonic() + timeout
    panel = None
    board = None
    if 'am_trap' in symbols:
        from cl1_cte import Board
        board = Board(image)
    elif 'ecos_am_panel_init' in symbols:
        from t2_panel import Panel
        panel = Panel(keys=b'', button=False)
        image.start(real_bsp=True, setup=panel.setup)
        image.ticks = 0
    elif image.board in ('starrysky-t1-pico', 'starrysky-t2-pico'):
        from cl1_sdram import setup
        image.start(real_bsp=True, setup=setup)
        image.ticks = 0
    else:
        image.start()
        # The simple console model bypasses BSP initialization (including
        # writer registration). Intercept libc writes at the same boundary.
        if 'ecos_stdio_write' in symbols:
            from unicorn import UC_HOOK_CODE

            def write(cpu, address, size, data):
                length = cpu.reg_read(reg.UC_RISCV_REG_A1)
                if length > 65536:
                    raise ValueError('Invalid console write size')
                if length:
                    image.output.extend(cpu.mem_read(cpu.reg_read(reg.UC_RISCV_REG_A0), length))
                cpu.reg_write(reg.UC_RISCV_REG_A0, length)
                cpu.reg_write(reg.UC_RISCV_REG_PC, cpu.reg_read(reg.UC_RISCV_REG_RA))

            addr = symbols['ecos_stdio_write']
            image.cpu.hook_add(UC_HOOK_CODE, write, begin=addr, end=addr)
    cpu = image.cpu
    pc = symbols['main']
    address = symbols['ecos_am_exit_code']
    status = None

    def exited(uc, access, addr, size, value, data):
        nonlocal status
        status = int.from_bytes(value.to_bytes(4, 'little'), 'little', signed=True)
        uc.emu_stop()

    if not board:
        cpu.hook_add(UC_HOOK_MEM_WRITE, exited, begin=address, end=address)
    while status is None:
        if time.monotonic() > deadline:
            raise TimeoutError(f'AM program timed out at {pc:#x}, output tail={image.output[-160:]!r}')
        if board:
            board.advance()
            pc, status = board.pc, board.exit
        else:
            cpu.emu_start(pc, 0, count=100000)
            pc = cpu.reg_read(reg.UC_RISCV_REG_PC)
        if len(image.output) > 65536:
            raise ValueError('AM console output exceeds 64 KiB')
        if panel and len(panel.frames) > 256:
            raise ValueError('Panel capture limit exceeded. Use am run SOURCE --window for interactive input.')
    return dict(exit=status, output=image.output.decode('utf-8', errors='replace'),
                frames=len(panel.frames) if panel else 0)


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Run without Python optimization')
    print(json.dumps(execute(Path(sys.argv[1]), int(sys.argv[2]))))
