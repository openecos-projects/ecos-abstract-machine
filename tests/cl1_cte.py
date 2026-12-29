"""CL1 flash boot, actual BSP/UART, machine ECALL and CLINT-driven MTIP delivery."""
import struct
from unicorn import UC_HOOK_INTR, UC_HOOK_MEM_WRITE, riscv_const as reg

UART = 0x10010000
COMPARE = 0x02004000
PERIOD = 50000  # Default T1 and T2 profiles, 5 MHz / 100 Hz.
MTIE = 1 << 7
MIE = 1 << 3


class Board:
    def __init__(self, image):
        assert image.board in ('starrysky-t1-pico', 'starrysky-t2-pico')
        assert image.entry == 0x20000000
        image.start(step_us=0, real_bsp=True)
        self.image = image
        self.cpu, self.sym = cpu, s = image.cpu, image.symbols
        assert cpu.reg_read(reg.UC_RISCV_REG_MTVEC) == s['ecos_cl1_early_trap']
        self.pc = s['main']
        self.ecalls = self.timers = 0
        self.compare_writes = []
        self.exit = None
        image.ticks = (1 << 32) - 10000  # First deadline carries into the high word.
        cpu.mem_map(COMPARE, 4096)
        cpu.mem_map(UART, 4096)
        cpu.mem_write(UART + 0x14, b'\x60')
        if image.board == 'starrysky-t2-pico':
            cpu.mem_map(0x100a0000, 4096)
            cpu.mem_write(0x100a0050, struct.pack('<I', 1 << 20))
        cpu.hook_add(UC_HOOK_INTR, self.ecall)
        cpu.hook_add(UC_HOOK_MEM_WRITE, self.uart, begin=UART, end=UART)
        cpu.hook_add(UC_HOOK_MEM_WRITE, self.compare, begin=COMPARE, end=COMPARE + 7)
        address = s['ecos_am_exit_code']
        cpu.hook_add(UC_HOOK_MEM_WRITE, self.exited, begin=address, end=address)

    def uart(self, cpu, access, address, size, value, data):
        if cpu.mem_read(UART + 12, 1)[0] == 3:  # Exclude divisor writes with DLAB set.
            self.image.output.append(value)

    def compare(self, cpu, access, address, size, value, data):
        assert size == 4 and not cpu.reg_read(reg.UC_RISCV_REG_MSTATUS) & MIE
        self.compare_writes.append((address - COMPARE, value))
        if len(self.compare_writes) % 3 == 0:
            when = self.image.ticks + PERIOD
            assert self.compare_writes[-3:] == [(4, 0xffffffff), (0, when & 0xffffffff), (4, when >> 32)]

    def exited(self, cpu, access, address, size, value, data):
        self.exit = int.from_bytes(value.to_bytes(4, 'little'), 'little', signed=True)
        assert not cpu.reg_read(reg.UC_RISCV_REG_MSTATUS) & MIE
        cpu.emu_stop()

    def trap(self, pc, cause):
        cpu = self.cpu
        vector = cpu.reg_read(reg.UC_RISCV_REG_MTVEC)
        assert vector == self.sym['am_trap'] and not vector & 3
        status = cpu.reg_read(reg.UC_RISCV_REG_MSTATUS)
        cpu.reg_write(reg.UC_RISCV_REG_MEPC, pc)
        cpu.reg_write(reg.UC_RISCV_REG_MCAUSE, cause)
        cpu.reg_write(reg.UC_RISCV_REG_MSTATUS, 0x1800 | ((status & MIE) << 4))
        cpu.reg_write(reg.UC_RISCV_REG_PC, vector)

    def ecall(self, cpu, number, data):
        pc = cpu.reg_read(reg.UC_RISCV_REG_PC)
        assert number in (8, 11) and cpu.mem_read(pc - 4, 4) == b'\x73\0\0\0'
        assert cpu.reg_read(reg.UC_RISCV_REG_A7) == 0xffffffff
        self.ecalls += 1
        self.trap(pc - 4, 11)

    def advance(self):
        cpu = self.cpu
        cpu.emu_start(self.pc, 0, count=50000)
        self.pc = cpu.reg_read(reg.UC_RISCV_REG_PC)
        assert not self.image.clock_writes
        if self.exit is not None:
            return
        self.image.ticks += 5000
        if cpu.reg_read(reg.UC_RISCV_REG_MSTATUS) & MIE and cpu.reg_read(reg.UC_RISCV_REG_MIE) & MTIE:
            assert self.compare_writes and len(self.compare_writes) % 3 == 0
            if self.image.ticks >= int.from_bytes(cpu.mem_read(COMPARE, 8), 'little'):
                self.trap(self.pc, 0x80000007)
                self.pc = cpu.reg_read(reg.UC_RISCV_REG_PC)
                self.timers += 1

    def run(self, threaded):
        out = self.image.output
        for _ in range(800):
            self.advance()
            assert self.exit is None, (self.exit, out)
            if threaded:
                # An injected trap is serviced in the next instruction slice.
                if self.pc == self.sym['am_trap']:
                    continue
                if self.timers >= 10 and all(out.count(f'Thread-{c} on CPU #0\r\n'.encode()) >= 2
                                             for c in 'ABCDE'):
                    assert self.ecalls == 1
                    assert len(self.compare_writes) == 3 * (self.timers + 1)
                    assert int.from_bytes(self.cpu.mem_read(self.sym['timer_switches'], 4), 'little') == self.timers
                    break
            elif len(out) >= 6:
                assert out == b'ABABAB' and self.ecalls == 6
                assert not self.timers and not self.compare_writes and not self.image.high_reads
                break
        else:
            raise AssertionError((hex(self.pc), self.ecalls, self.timers, out[-160:]))
        print(f'ecall={self.ecalls} timer={self.timers} uart={bytes(out)!r}')


def check_cte(image, example):
    threaded = example == 'am-thread-os'
    Board(image).run(threaded)
    # Corrupt the word immediately below each task stack. The scheduler
    # must fail on the first switch out, before using a damaged context.
    board = Board(image)
    board.advance()
    guard = struct.pack('<I', 0x54485244 if threaded else 0x5949454c)
    ram = 0x01800000
    memory = board.cpu.mem_read(ram, board.sym['_heap_start'] - ram)
    assert memory.count(guard) == (5 if threaded else 2)
    board.cpu.mem_write(ram, bytes(memory.replace(guard, bytes(4))))
    for _ in range(60):
        board.advance()
        if board.exit is not None:
            break
    assert board.exit == 3
    # Reject a vector or interrupt source already owned by another runtime.
    for csr, value in ((reg.UC_RISCV_REG_MTVEC, 0x20000000), (reg.UC_RISCV_REG_MIE, MTIE)):
        board = Board(image)
        board.cpu.reg_write(csr, value)
        board.advance()
        assert board.exit == 1 and not board.compare_writes and board.cpu.reg_read(csr) == value
    if threaded:
        # A delayed MTIP after rearming must not consume a second time slice.
        board = Board(image)
        board.advance()
        board.trap(board.pc, 0x80000007)
        board.pc = board.sym['am_trap']
        board.advance()
        assert board.exit is None and len(board.compare_writes) == 3
        assert board.cpu.mem_read(board.sym['timer_switches'], 4) == bytes(4)
        # A wrapped deadline would leave MTIP continuously asserted.
        board = Board(image)
        image.ticks = (1 << 64) - 2
        board.advance()
        assert board.exit == -9 and not board.compare_writes
        for first in (True, False):
            board = Board(image)
            if not first:
                board.advance()
            image.torn = True
            for _ in range(20):
                board.advance()
                if board.exit is not None:
                    break
            assert board.exit == -4 and board.timers == int(not first)
            assert len(board.compare_writes) == (0 if first else 3)
