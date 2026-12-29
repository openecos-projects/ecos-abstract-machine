"""T2 Flash boot with the real ST7735, QSPI, UART and GPIO driver paths."""
import struct
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from cl1_sdram import setup, UART

SSI = 0x10040000
GPIO = 0x10060000
TIMER = 0x10080000


class Panel:
    def __init__(self, keys=b'6\x1b', *, button=True, busy=False):
        self.keys = bytearray(keys)
        self.button = button
        self.busy = busy
        self.frames = []
        self.fifo = bytearray()
        self.params = {}
        self.command = None

    def setup(self, image):
        assert image.board == 'starrysky-t2-pico'
        setup(image)
        image.ticks = 0
        cpu = image.cpu
        for addr in (SSI, GPIO, TIMER):
            cpu.mem_map(addr, 4096)
        cpu.mem_write(0x100a005c, struct.pack('<I', 1 << 12))
        cpu.mem_write(TIMER + 0xa8, b'\x01')
        cpu.mem_write(GPIO + 0x54, b'\x40')
        cpu.mem_write(SSI + 0x28, bytes([1 if self.busy else 6]))
        cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=SSI + 0x60, end=SSI + 0x60)
        cpu.hook_add(UC_HOOK_MEM_WRITE, self.select, begin=SSI + 16, end=SSI + 16)
        cpu.hook_add(UC_HOOK_MEM_READ, self.read, begin=UART, end=UART + 0x14)

    def read(self, cpu, op, addr, size, value, data):
        if addr == UART + 0x14:
            cpu.mem_write(addr, bytes([0x60 | int(bool(self.frames and self.keys))]))
        elif addr == UART and self.frames and self.keys:
            cpu.mem_write(addr, bytes([self.keys.pop(0)]))

    def write(self, cpu, op, addr, size, value, data):
        bits = (cpu.mem_read(SSI + 2, 1)[0] & 31) + 1
        assert bits in (8, 16, 32)
        self.fifo.extend(value.to_bytes(bits // 8, 'big'))

    def select(self, cpu, op, addr, size, value, data):
        if not value:
            return
        assert value == 1 and self.fifo
        if not cpu.mem_read(GPIO, 1)[0] & 1:
            assert len(self.fifo) == 1
            self.command = self.fifo[0]
            self.params[self.command] = bytearray()
        else:
            stream = self.params[self.command]
            stream.extend(self.fifo)
            if self.command == 0x2c and len(stream) == 128 * 128 * 2:
                assert self.params[0x2a] == struct.pack('>HH', 2, 129)
                assert self.params[0x2b] == struct.pack('>HH', 3, 130)
                self.frames.append(bytes(stream))
                if self.button:
                    cpu.mem_write(GPIO + 0x54, bytes([0 if len(self.frames) == 1 else 64]))
        self.fifo.clear()


def check_panel(image):
    panel = Panel()
    image.run(b'AM pixels: 8246 move, USER color, Esc exit\r\nAM pixels stopped\r\n',
              0, setup=panel.setup, real_bsp=True, budget=60000000)
    assert not panel.keys and len(panel.frames) == 3
    for frame, (x, color) in zip(panel.frames, [(60, 0x07e0), (60, 0xffe0), (64, 0xffe0)]):
        expected = [0] * 16384
        for left, top, width, pixel in [(0, 0, 4, 0xf800), (124, 124, 4, 31), (x, 60, 8, color)]:
            for y in range(top, top + width):
                start = y * 128 + left
                expected[start:start + width] = [pixel] * width
        assert frame == struct.pack('>16384H', *expected)
    image.start(setup=Panel().setup, real_bsp=True)
    assert image.call('ecos_am_panel_deinit') == 0xfffffffd
    assert image.call('ecos_am_panel_init', 1, 1) == 0xffffffff
    assert image.call('ecos_am_panel_init', 128, 128) == 0xfffffff9
    assert image.call('ecos_am_sdram_init', 8 << 20) == 0
    for width, height in ((128, 128), (400, 300)):
        assert image.call('ecos_am_panel_init', width, height, budget=8000000) == 0
        assert image.call('ecos_am_panel_init', width, height) == 0xfffffffa
        assert image.call('ecos_am_panel_deinit') == 0
    busy = Panel(busy=True)
    image.run(b'', -5, setup=busy.setup, real_bsp=True, budget=40000000)
    assert not busy.frames and image.cpu.mem_read(SSI + 16, 4) == bytes(4)
    print('ST7735: 3 complete RGB565 frames, USER, UART and busy timeout PASS')
