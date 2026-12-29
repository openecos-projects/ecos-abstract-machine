"""Bounded RV32 execution with ECOS AM device I/O and optional live display."""
import hashlib
import re
import struct
import sys
import time
from collections import deque

from elftools.elf.elffile import ELFFile
from unicorn import (Uc, UC_ARCH_RISCV, UC_MODE_RISCV32, UC_HOOK_MEM_READ,
                     UC_HOOK_MEM_WRITE, UC_HOOK_INTR, UC_PROT_READ, UC_PROT_EXEC,
                     riscv_const as reg)

from build import AM

BASE, SIZE, PORT = 0x80000000, 128 << 20, 0x10000000
WIDTH, HEIGHT = 400, 300
KEYS = {key: i for i, key in enumerate(re.findall(r'_\(([A-Z0-9]+)\)',
        (AM / 'upstream/am/include/amdev.h').read_text()), 1)}


class Screen:
    def __init__(self, name):
        import pygame
        self.pg = pygame
        pygame.display.init()
        self.window = pygame.display.set_mode((WIDTH * 2, HEIGHT * 2))
        pygame.display.set_caption('ECOS AM — ' + name)

    def display(self, pixels):
        # AM supplies little-endian 0x00RRGGBB. Ignore the unused alpha byte.
        image = self.pg.image.frombuffer(pixels, (WIDTH, HEIGHT), 'BGRA')
        image.set_alpha(None)
        self.pg.transform.scale(image, self.window.get_size(), self.window)
        self.pg.display.flip()

    def events(self, queue):
        for e in self.pg.event.get():
            if e.type == self.pg.QUIT:
                return False
            if e.type not in (self.pg.KEYDOWN, self.pg.KEYUP):
                continue
            code = KEYS.get(self.pg.key.name(e.key).upper())
            if code:
                queue.append(code | (0x8000 if e.type == self.pg.KEYDOWN else 0))
        return True


class Machine:
    def __init__(self, elf, args='', live=False, screen=None):
        cpu = self.cpu = Uc(UC_ARCH_RISCV, UC_MODE_RISCV32)
        cpu.mem_map(BASE, SIZE)
        with elf.open('rb') as stream:
            image = ELFFile(stream)
            self.symbols = {s.name: s['st_value'] for s in image.get_section_by_name('.symtab').iter_symbols()}
            self.pc = image['e_entry']
            for seg in image.iter_segments():
                if seg['p_type'] != 'PT_LOAD':
                    continue
                address = seg['p_vaddr']
                cpu.mem_write(address, seg.data())
                if seg['p_flags'] & 1:
                    cpu.mem_protect(address, (seg['p_memsz'] + 4095) & ~4095, UC_PROT_READ | UC_PROT_EXEC)
        if len(args.encode()) >= 128:
            raise ValueError('mainargs must be shorter than 128 bytes')
        if args:
            cpu.mem_write(self.symbols['model_args'], args.encode() + b'\0')
        self.live, self.screen = live, screen
        self.last_display = 0.0
        self.keys = deque()
        self.serial = bytearray()
        self.samples = []
        self.frames = self.us = self.keys_read = self.yields = self.irqs = 0
        self.video_frames = 0
        self.frame_limit = None
        self.console_bytes = 0
        self.shown = 0
        cpu.mem_write(self.symbols['ecos_am_exit_code'], b'\xa5' * 4)
        cpu.mem_map(PORT, 4096)
        cpu.hook_add(UC_HOOK_MEM_READ, self.read, begin=PORT, end=PORT + 23)
        cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=PORT, end=PORT + 23)
        cpu.hook_add(UC_HOOK_INTR, self.interrupt)
        self.started = time.monotonic()

    def read(self, cpu, access, addr, size, value, data):
        if addr == PORT:
            self.us = int((time.monotonic() - self.started) * 1e6) if self.live else self.us + 10000
            cpu.mem_write(addr, struct.pack('<I', self.us & 0xffffffff))
            cpu.mem_write(PORT + 16, struct.pack('<I', self.us >> 32))
        elif addr == PORT + 8:
            key = self.keys.popleft() if self.keys else 0
            self.keys_read += int(key != 0)
            cpu.mem_write(addr, struct.pack('<I', key))
        elif addr == PORT + 20:
            cpu.mem_write(addr, struct.pack('<I', self.us // 1000000))

    def pending(self):
        n = int.from_bytes(self.cpu.mem_read(self.symbols['used'], 4), 'little')
        if n > 4096:
            raise ValueError('Invalid console buffer length')
        return self.cpu.mem_read(self.symbols['model_output'], n) if n else b''

    def write(self, cpu, access, addr, size, value, data):
        if addr == PORT + 4:
            if not 0 < value <= 4096:
                raise ValueError('Invalid console write')
            text = cpu.mem_read(self.symbols['model_output'], value)
            self.console_bytes += len(text)
            self.video_frames += text.count(b'\x1b[0;0H')
            self.serial.extend(text)
            if len(self.serial) > 65536:
                del self.serial[:-32768]
            if self.live:
                sys.stdout.buffer.write(text[self.shown:])
                self.shown = 0
                sys.stdout.flush()
        elif addr == PORT + 12:
            self.frames += 1
            now = time.monotonic()
            display = self.screen and now - self.last_display >= 1 / 60
            if display or len(self.samples) < 16:
                pixels = cpu.mem_read(self.symbols['model_pixels'], WIDTH * HEIGHT * 4)
                if len(self.samples) < 16:
                    self.samples.append(hashlib.sha256(pixels).hexdigest())
                if display:
                    self.screen.display(pixels)
                    self.last_display = now
            if self.frames == self.frame_limit:
                cpu.emu_stop()

    def trap(self, pc, cause):
        # Unicorn does not provide a board interrupt controller. Enter the guest's
        # mtvec with machine-trap CSR state. The guest saves GPRs and executes mret.
        cpu = self.cpu
        vector = cpu.reg_read(reg.UC_RISCV_REG_MTVEC)
        if not vector or vector != self.symbols.get('am_trap'):
            raise RuntimeError(f'No AM trap entry at {pc:#x}')
        status = cpu.reg_read(reg.UC_RISCV_REG_MSTATUS)
        cpu.reg_write(reg.UC_RISCV_REG_MEPC, pc)
        cpu.reg_write(reg.UC_RISCV_REG_MCAUSE, cause)
        cpu.reg_write(reg.UC_RISCV_REG_MSTATUS, 0x1800 | ((status & 8) << 4))
        cpu.reg_write(reg.UC_RISCV_REG_PC, vector)

    def interrupt(self, cpu, number, data):
        pc = cpu.reg_read(reg.UC_RISCV_REG_PC)
        # Unicorn reports ECALL as 8 on some RV32 releases even for this
        # machine-only target. Verify the instruction and deliver machine cause 11.
        if number not in (8, 11) or cpu.mem_read(pc - 4, 4) != b'\x73\0\0\0':
            raise RuntimeError(f'Unexpected exception {number} at {pc:#x}')
        self.yields += 1
        self.trap(pc - 4, 11)

    def run(self, name, timeout, frames=3):
        cpu, symbols = self.cpu, self.symbols
        status = None
        sent = False
        if name == 'student':
            self.frame_limit = frames
        if not self.live and name in ('snake', 'litenes', 'typing-game'):
            self.keys.append(0x8000 | KEYS[{'snake': 'UP', 'litenes': 'I', 'typing-game': 'A'}[name]])
        while True:
            if time.monotonic() - self.started > timeout:
                raise TimeoutError(f'{name}: pc={self.pc:#x}, frames={self.frames}, '
                                   f'irq={self.irqs}, yields={self.yields}, tail={self.serial[-120:]!r}')
            if self.screen and not self.screen.events(self.keys):
                break
            cpu.emu_start(self.pc, symbols['halt'], count=500000)
            self.pc = cpu.reg_read(reg.UC_RISCV_REG_PC)
            if self.pc == symbols['halt']:
                cpu.emu_start(self.pc, 0, count=16)
                status = int.from_bytes(cpu.mem_read(symbols['ecos_am_exit_code'], 4), 'little', signed=True)
                break
            if name == 'student' and frames and self.frames >= frames:
                break
            if name in ('thread-os', 'student') and cpu.reg_read(reg.UC_RISCV_REG_MSTATUS) & 8:
                self.trap(self.pc, 0x80000007)
                self.pc = cpu.reg_read(reg.UC_RISCV_REG_PC)
                self.irqs += 1
            if self.live:
                pending = self.pending()
                if len(pending) > self.shown:
                    sys.stdout.buffer.write(pending[self.shown:])
                    self.shown = len(pending)
                    sys.stdout.flush()
                continue
            if name == 'yield-os' and self.pending().startswith(b'ABABAB'):
                break
            if name == 'thread-os' and all(self.serial.count(f'Thread-{c} on CPU #0'.encode()) >= 2
                                           for c in 'ABCDE'):
                break
            if name == 'typing-game' and self.frames >= frames and not sent:
                self.keys.append(0x8000 | KEYS['ESCAPE'])
                sent = True
            if name == 'snake' and b'GAME OVER' in self.serial and not sent:
                self.keys.append(0x8000 | KEYS['Q'])
                sent = True
            if name in ('demo', 'slider', 'litenes') and self.frames >= frames:
                break
            if name == 'demo' and b'Press Q to Exit' in self.serial and not sent:
                self.keys.append(0x8000 | KEYS['Q'])
                sent = True
        pending = self.pending()
        if self.live and pending:
            sys.stdout.buffer.write(pending[self.shown:])
            sys.stdout.flush()
        return dict(exit=status, frames=self.frames, samples=self.samples, keys_read=self.keys_read,
                    video_frames=self.video_frames, console_bytes=self.console_bytes + len(pending),
                    timer_interrupts=self.irqs, yields=self.yields,
                    output=(self.serial + pending).decode('utf-8', errors='replace'))
