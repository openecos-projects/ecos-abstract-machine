"""Boot the CL1 SDRAM example from flash, including startup, heap and UART."""
import struct
from functools import partial
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

BASE = 0x80000000
SIZE = 32 << 20
AREA = 8 << 20
CONTROL = 0x100b0000
UART = 0x10010000


def setup(image, fault=None):
    cpu = image.cpu
    if image.board == 'starrysky-t2-pico':
        cpu.mem_map(CONTROL, 4096)
        cpu.mem_map(BASE, SIZE)
        cpu.mem_map(0x100a0000, 4096)
        cpu.mem_write(0x100a0050, struct.pack('<I', (1 << 8) | (1 << 20)))
        # T2 startup samples only the low word for short CLINT delays.
        def tick(cpu, access, addr, size, value, data):
            cpu.mem_write(addr, struct.pack('<I', image.ticks & 0xffffffff))
            image.ticks += 100
        cpu.hook_add(UC_HOOK_MEM_READ, tick, begin=image.mtime, end=image.mtime)
    else:
        assert image.board == 'starrysky-t1-pico'
        # Image already maps the mode register access and initial heap header.
        cpu.mem_map(BASE + 0x40000, SIZE - 0x40000)

    def tx(cpu, access, addr, size, value, data):
        if cpu.mem_read(UART + 12, 1)[0] == 3:
            image.output.append(value)
    cpu.mem_map(UART, 4096)
    cpu.mem_write(UART + 0x14, b'\x60')
    cpu.hook_add(UC_HOOK_MEM_WRITE, tx, begin=UART, end=UART)
    start, end = image.symbols['_heap_start'], image.symbols['_heap_end']
    cpu.mem_write(start, b'\xa5' * (end - start))
    if fault == 'refresh':
        cpu.hook_add(UC_HOOK_MEM_READ, lambda uc, *args: uc.mem_write(CONTROL + 8, bytes(4)),
                     begin=CONTROL + 8, end=CONTROL + 8)
        def reject_write(*args):
            raise AssertionError('SDRAM written after failed startup')
        cpu.hook_add(UC_HOOK_MEM_WRITE, reject_write, begin=BASE, end=BASE + SIZE - 1)
    if fault == 'tail':
        # Locate the expanded buffer by its marker, independent of allocator headers.
        def corrupt_tail(uc, access, addr, size, value, data):
            if size == 4 and uc.mem_read(addr, 4) == b'\xef\xbe\xad\xde':
                uc.mem_write(addr, bytes(4))
        cpu.hook_add(UC_HOOK_MEM_READ, corrupt_tail,
                     begin=BASE + AREA + 2 * 400 * 300 * 4, end=BASE + SIZE - 1)
    if fault == 'data':
        # Corrupt a word in the middle of the reserved span on readback.
        addr = BASE + AREA // 2
        cpu.hook_add(UC_HOOK_MEM_READ, lambda uc, *args: uc.mem_write(addr, bytes(4)),
                     begin=addr, end=addr)


def area(image):
    return struct.unpack('<II', image.cpu.mem_read(image.symbols['heap'], 8))


def check_sdram(image):
    s = image.symbols
    internal = s['_heap_start'], s['_heap_end']
    image.run(b'AM SDRAM 8 MiB area PASS\r\n', 0, setup=setup, real_bsp=True, budget=120000000)
    start, end = area(image)
    assert BASE < start < end <= BASE + SIZE and start % 4096 == 0 and end - start == AREA
    assert image.cpu.mem_read(internal[0], internal[1] - internal[0]) == b'\xa5' * (internal[1] - internal[0])
    for i in (0, AREA // 8, AREA // 4 - 1):
        assert image.cpu.mem_read(start + 4*i, 4) == struct.pack('<I', 0x55000000 ^ i)

    image.run(b'AM SDRAM unavailable\r\n', -7, setup=partial(setup, fault='refresh'), real_bsp=True)
    assert area(image) == internal
    image.run(b'AM SDRAM buffer FAIL\r\n', 5, setup=partial(setup, fault='data'),
              real_bsp=True, budget=120000000)

    image.run(b'AM SDRAM buffer FAIL\r\n', 6, setup=partial(setup, fault='tail'),
              real_bsp=True, budget=120000000)

    # Exercise the actual linked allocator before application entry.
    image.start(setup=setup, real_bsp=True)
    call = image.call
    assert area(image) == internal and call('malloc', 16) == 0
    for size, error in ((0, -1), (4095, -1), (SIZE, -7), (0xfffff000, -7)):
        assert call('ecos_am_sdram_init', size) == error & 0xffffffff
        assert area(image) == internal
    assert call('ecos_am_sdram_init', AREA) == 0
    assert area(image) == (start, end)
    assert call('ecos_am_sdram_init', AREA) == 0xfffffffa  # BUSY
    assert call('ecos_heap_alloc', 0, 16) == 0  # No internal pool.
    assert call('calloc', 0x80000000, 2) == 0
    assert call('malloc', 0xffffffff) == 0
    ptr = call('realloc', 0, 256)
    assert end <= ptr < BASE + SIZE - 256
    image.cpu.mem_write(ptr, b'\x37' * 256)
    assert call('realloc', ptr, SIZE) == 0
    assert image.cpu.mem_read(ptr, 256) == b'\x37' * 256
    assert call('realloc', ptr, 0) == 0
    assert call('malloc', 256) == ptr
    call('free', ptr)
    assert area(image) == (start, end)
    print(f'AM SDRAM [{start:#x}, {end:#x}), Klib allocation at {ptr:#x}')
