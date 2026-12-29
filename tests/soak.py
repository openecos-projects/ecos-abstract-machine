"""Bounded am-thread-os RTOS feasibility probe on the two default CL1 images."""
import argparse
import json
from pathlib import Path
import re
import time

from rv32 import Image
from cl1_cte import Board


def measure(root, periods):
    image = Image(root)
    board = Board(image)
    cpu, sym = board.cpu, board.sym
    # The default RV32 Task has four pointers, a 16-byte guard and a 2 KiB stack.
    slots = [sym['tasks'] + i * (32 + 2048) for i in range(5)]
    marker = b'\xa5' * 2048
    for base in slots:
        cpu.mem_write(base + 32, marker)
    start = time.monotonic()
    for _ in range(periods * 12 + 100):
        board.advance()
        assert board.exit is None
        if board.timers >= periods and board.pc != sym['am_trap']:
            break
    switches = int.from_bytes(cpu.mem_read(sym['timer_switches'], 4), 'little')
    assert board.ecalls == 1 and switches == board.timers == periods
    assert len(board.compare_writes) == 3 * (periods + 1)
    lines = image.output.split(b'\r\n')[:-1]
    assert all(re.fullmatch(rb'Thread-[A-E] on CPU #0', line) for line in lines)
    counts = {task: lines.count(f'Thread-{task} on CPU #0'.encode()) for task in 'ABCDE'}
    assert min(counts.values()) >= periods // 10
    margins = []
    for base in slots:
        assert int.from_bytes(cpu.mem_read(base + 28, 4), 'little') == 0x54485244
        stack = bytes(cpu.mem_read(base + 32, 2048))
        unused = len(stack) - len(stack.lstrip(b'\xa5'))
        assert 256 <= unused < 2048
        margins.append(unused)
    return dict(board=image.board, simulated=True, periods=switches, uart_lines=counts,
                stack_bytes=2048, untouched_prefix=margins, elapsed_seconds=time.monotonic() - start,
                linker_heap=[sym['_heap_start'], sym['_heap_end']],
                startup_stack=[sym['_stack_bottom'], sym['_stack_top']])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('--periods', type=int, default=10000)
    args = parser.parse_args()
    if not __debug__ or not 100 <= args.periods <= 100000:
        parser.error('run without -O and use 100 to 100000 periods')
    print(json.dumps(measure(args.project, args.periods)))
