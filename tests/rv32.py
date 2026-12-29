"""Run SDK AM firmware from its reset BIN with simulated devices."""
import argparse
import struct
import sys
from pathlib import Path

from unicorn import (Uc, UC_ARCH_RISCV, UC_MODE_RISCV32, UC_HOOK_CODE,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_PROT_READ, UC_PROT_EXEC, riscv_const as reg)

SDK = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(SDK / 'tools/ecos_cli/src'))
from ecos_cli import configuration, sdk_manifest
from ecos_cli.artifacts import inspect_elf, load_manifest


class Image:
    def __init__(self, project):
        context = sdk_manifest.context_from_root(SDK, kind='checkout', source='explicit-path')
        current = configuration.configure_project(context, project_root=project, dry_run=True).data
        manifest = load_manifest(project)
        if any(current[key] != manifest[key] for key in ('source_fingerprint', 'configuration_fingerprint')):
            raise ValueError('Stale AM firmware. Rebuild the project before running the model.')
        self.board = manifest['project']['board']
        self.binary = (project / manifest['files']['bin']['path']).read_bytes()
        elf = inspect_elf(project / manifest['files']['elf']['path'])
        self.entry, self.symbols = elf['entry'], elf['symbols']
        self.l5 = self.board == 'starrysky-l5'
        self.timer = self.l5 or self.board in ('starrysky-t1-pico', 'starrysky-t2-pico')
        self.mtime = 0x0201bff8 if self.l5 else 0x0200bff8

    def start(self, init=0, write=1, step_us=250, pll=False, *, real_bsp=False, setup=None):
        s = self.symbols
        cpu = self.cpu = Uc(UC_ARCH_RISCV, UC_MODE_RISCV32)
        cpu.mem_map(self.entry, (len(self.binary) + 4095) & ~4095, UC_PROT_READ | UC_PROT_EXEC)
        cpu.mem_write(self.entry, self.binary)
        if self.board.startswith('starrysky-t'):
            ram = 0x4000 if self.board == 'starrysky-t1-pico' else 0x10000
            cpu.mem_map(0x01000000, ram)
            cpu.mem_map(0x01800000, ram)
            if self.board == 'starrysky-t1-pico':
                cpu.mem_map(0x100b0000, 4096)
                cpu.mem_map(0x80000000, 0x40000)
        else:
            cpu.mem_map(0x10100000, 0x3000)
            cpu.mem_map(0x80000000 if self.l5 else 0xc0000000, 0x800000)
        if self.timer:
            cpu.mem_map(self.mtime & ~4095, 4096)
            self.clock_writes = []
            cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, op, addr, *args: self.clock_writes.append(addr),
                         begin=self.mtime, end=self.mtime + 7)
            if self.l5:
                cpu.mem_map(0x10002000, 4096)
                cpu.mem_write(0x10002008, struct.pack('<I', int(pll)))
            self.mhz = (100 if pll else 25) if self.l5 else 5
            self.ticks = (1 << 64) - 2
            self.step = step_us * self.mhz
            self.high_reads = 0
            self.torn = False
            cpu.hook_add(UC_HOOK_MEM_READ, self.clock, begin=self.mtime, end=self.mtime + 7)
        self.output = bytearray()

        def console(cpu, pc, size, data):
            result = init
            if pc == s['bsp_console_write']:
                count = cpu.reg_read(reg.UC_RISCV_REG_A1)
                if count > 65536:
                    raise ValueError('Invalid AM console write size')
                if write == 1:
                    self.output.extend(cpu.mem_read(cpu.reg_read(reg.UC_RISCV_REG_A0), count))
                result = count if write == 1 else write
            cpu.reg_write(reg.UC_RISCV_REG_A0, result & 0xffffffff)
            cpu.reg_write(reg.UC_RISCV_REG_PC, cpu.reg_read(reg.UC_RISCV_REG_RA))

        if not real_bsp:
            for name in ('bsp_console_init', 'bsp_console_write'):
                if name in s:
                    cpu.hook_add(UC_HOOK_CODE, console, begin=s[name], end=s[name])
        if setup:
            setup(self)
        cpu.emu_start(self.entry, s['main'], count=500000)
        assert cpu.reg_read(reg.UC_RISCV_REG_PC) == s['main']
        cpu.mem_write(s['ecos_am_exit_code'], b'\xa5' * 4)

    def clock(self, cpu, access, address, size, value, data):
        # One step per high/low/high sample, starting just before 64-bit wrap.
        if address == self.mtime + 4:
            if self.high_reads % 2 == 0:
                cpu.mem_write(self.mtime, struct.pack('<Q', self.ticks))
                self.ticks = (self.ticks + self.step) & ((1 << 64) - 1)
            elif self.torn:
                high = int.from_bytes(cpu.mem_read(address, 4), 'little')
                cpu.mem_write(address, struct.pack('<I', high ^ 1))
            self.high_reads += 1

    def run(self, expected, code, *, budget=20000000, **options):
        self.start(**options)
        cpu, s = self.cpu, self.symbols
        # GCC may inline halt into main and drop its standalone symbol.
        exit_addr = s['ecos_am_exit_code']
        cpu.hook_add(UC_HOOK_MEM_WRITE, lambda uc, *args: uc.emu_stop(),
                     begin=exit_addr, end=exit_addr)
        cpu.emu_start(s['main'], 0, count=budget)
        assert cpu.mem_read(exit_addr, 4) == struct.pack('<i', code), (code, self.output)
        assert self.output == expected, self.output
        assert cpu.mem_read(s['ecos_runtime_result'], 8) == bytes(8)
        if self.timer:
            assert not self.clock_writes

    def call(self, name, *args, error=None, budget=50000):
        cpu, s = self.cpu, self.symbols
        cpu.reg_write(reg.UC_RISCV_REG_RA, s['main'])
        for i, arg in enumerate(args):
            cpu.reg_write(reg.UC_RISCV_REG_A0 + i, arg)
        end = s['main'] if error is None else s['halt']
        cpu.emu_start(s[name], end, count=budget)
        assert cpu.reg_read(reg.UC_RISCV_REG_PC) == end, name
        result = cpu.reg_read(reg.UC_RISCV_REG_A0)
        if error is not None:
            assert result == error & 0xffffffff, result
        return result

    def check_timer(self):
        buf = self.symbols['_heap_start']
        self.start(step_us=0)
        self.cpu.mem_write(buf, b'\x55' * 8)
        self.call('ioe_read', 4, buf)  # AM_TIMER_CONFIG
        assert self.cpu.mem_read(buf, 2) == bytes([self.timer, 0])
        if not self.timer:
            self.call('ioe_read', 6, buf, error=1)
            return
        self.call('ioe_read', 6, buf, error=-9)  # No origin before ioe_init.
        self.start(step_us=0)
        self.torn = True
        assert self.call('ioe_init') == 0 and self.high_reads == 8
        self.torn = False
        assert self.call('ioe_init') == 1
        for us in (0, 1, 1000, (1 << 32) + 17):
            self.ticks = us * self.mhz + self.mhz - 1 - 2
            assert self.call('ioe_init') == 1
            self.call('ioe_read', 6, buf)  # AM_TIMER_UPTIME
            assert int.from_bytes(self.cpu.mem_read(buf, 8), 'little') == us
        assert not self.clock_writes
        self.ticks -= self.mhz
        self.call('ioe_read', 6, buf, error=-9)  # Counter regressed.
        self.start()
        assert self.call('ioe_init') == 1
        self.torn = True
        self.call('ioe_read', 6, buf, error=-4)
        if self.l5:
            self.start()
            assert self.call('ioe_init') == 1
            self.cpu.mem_write(0x10002008, struct.pack('<I', 1))
            self.call('ioe_read', 6, buf, error=-9)  # APB frequency changed.


def verify(project, example):
    image = Image(project)
    if example == 'am-pixels':
        from t2_panel import check_panel
        check_panel(image)
    elif example == 'am-sdram-heap':
        from cl1_sdram import check_sdram
        check_sdram(image)
    elif example in ('am-yield-os', 'am-thread-os'):
        from cl1_cte import check_cte
        check_cte(image, example)
    elif example == 'am-hello':
        image.run(b'Hello from ECOS AM\n', 0)
        image.run(b'', -2, init=-2)
        image.run(b'', 1, write=0)
        image.check_timer()
    elif example == 'am-uptime':
        image.run(b'AM uptime advanced 1 ms\n', 0)
        assert image.high_reads == 12  # Origin, start and four 250 us steps.
        if image.l5:
            image.run(b'AM uptime advanced 1 ms\n', 0, pll=True)
            assert image.high_reads == 12
        image.run(b'AM timer poll limit\n', 2, step_us=0)
    elif example == 'am-cpu-check':
        image.run(b'AM CPU check PASS\n', 0)
        assert image.cpu.mem_read(image.symbols['_heap_start'], 5) == b'\x01\x01\0\0\x80'
    print(image.board, example, 'RV32 model PASS')


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Run without -O to enable model checks')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('example', choices=['am-hello', 'am-uptime', 'am-cpu-check',
                                            'am-yield-os', 'am-thread-os', 'am-sdram-heap', 'am-pixels'])
    parser.add_argument('project', type=Path)
    parser.add_argument('--expect-sdram-disabled', action='store_true',
                        help='check the T2 negative case with BOARD_SDRAM_HEAP=n')
    args = parser.parse_args()
    if args.expect_sdram_disabled:
        if args.example != 'am-sdram-heap':
            parser.error('--expect-sdram-disabled requires am-sdram-heap')
        image = Image(args.project)
        assert image.board == 'starrysky-t2-pico' and 'hal_sdram_init' not in image.symbols
        # No SDRAM mapping: even a speculative pool write fails the model.
        image.run(b'AM SDRAM unavailable\n', -3)
        assert struct.unpack('<II', image.cpu.mem_read(image.symbols['heap'], 8)) == (
            image.symbols['_heap_start'], image.symbols['_heap_end'])
        print('T2 disabled SDRAM rejected without external memory access')
    else:
        verify(args.project, args.example)
