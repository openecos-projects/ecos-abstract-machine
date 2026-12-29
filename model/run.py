#!/usr/bin/env python3
"""Build and execute locally supplied am-kernels programs on the ECOS RV32 model."""
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from unicorn import UcError

from build import KERNELS, SDK, build, compiler
from machine import Machine, Screen

BENCHMARKS = ('microbench', 'coremark', 'dhrystone')
GRAPHICS = ('demo', 'slider', 'litenes', 'snake', 'typing-game')


def validate(name, arg, result, folder):
    def require(condition, detail):
        if not condition:
            raise ValueError(detail)

    output = result['output']
    if name in ('yield-os', 'thread-os', 'slider', 'litenes', 'demo'):
        require(result['exit'] is None or (name == 'demo' and result['exit'] == 0),
                'unexpected return from a continuous program')
    else:
        require(result['exit'] == 0, f"guest exit {result['exit']}")
    if name in GRAPHICS:
        require(result['frames'] >= 3 and len(set(result['samples'])) >= 2,
                'expected at least three frames with changing content')
    if name == 'hello':
        require(output == f"Hello, AbstractMachine!\nmainargs = '{arg}'.\n", 'incorrect mainargs or console')
    elif name == 'blockchain':
        require(output.count('Block mined:') == 3, 'missing block result')
    elif name == 'thread-os':
        require(result['timer_interrupts'] >= 5 and result['yields'] > 0 and
                all(output.count(f'Thread-{c} on CPU #0') >= 2 for c in 'ABCDE'),
                'five tasks must all resume on the single hart')
    elif name == 'yield-os':
        require(result['yields'] >= 6 and output.startswith('ABABAB'), 'context alternation failed')
    elif name == 'snake':
        require('GAME OVER' in output and result['keys_read'] >= 2, 'direction or quit key missing')
    elif name == 'typing-game':
        require('Hit:' in output and result['keys_read'] >= 2, 'typing or Escape key missing')
    elif name == 'litenes':
        require('LiteNES' in output and result['keys_read'] > 0, 'input was not consumed')
    elif name == 'bad-apple':
        expected = (folder / 'video.frame').stat().st_size // 250
        require(expected > 0 and result['video_frames'] == expected, 'incomplete text video')
    elif name == 'nemu':
        require('HIT GOOD TRAP' in output and 'total guest instructions = 4' in output,
                'NEMU built-in RV32 guest did not complete')
    elif name == 'microbench':
        require('MicroBench PASS' in output and output.count(' Passed.') == 10,
                'not all ten workloads passed')
    elif name == 'coremark':
        require('CoreMark PASS' in output and all(crc in output for crc in
                ('0xe9f5', '0xe714', '0x1fd7', '0x8e3a')), 'CoreMark functional validation failed')
    elif name == 'dhrystone':
        require('Dhrystone PASS' in output, 'Dhrystone functional validation failed')


def selection(parser, args):
    source = args.source
    if not source or not source.is_dir():
        parser.error('provide --source DIR or AM_KERNELS_HOME pointing to the am-kernels root')
    cpu = ['cpu/' + p.stem for p in sorted((source / 'tests/cpu-tests/tests').glob('*.c'))]
    if args.program == 'kernels':
        if not (source / 'kernels').is_dir():
            parser.error('no kernels directory in source')
        unknown = {p.name for p in (source / 'kernels').iterdir() if p.is_dir()} - set(KERNELS)
        if unknown:
            parser.error('unrecognized kernel directories: ' + ', '.join(sorted(unknown)))
        names = KERNELS
    elif args.program == 'cpu-tests':
        if not cpu:
            parser.error('no CPU test sources found')
        names = cpu
    elif args.program == 'benchmarks':
        names = BENCHMARKS
    elif args.program in (*KERNELS, *BENCHMARKS, *cpu):
        names = [args.program]
    else:
        parser.error('unknown program ' + args.program)
    if len(names) != 1 and (args.mainargs is not None or args.live):
        parser.error('--mainargs and --live require a single program')
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('--timeout must be a positive number of seconds')
    if args.program == 'demo' and args.mainargs is not None and args.mainargs not in list('12345678'):
        parser.error('demo takes a number from 1 to 8')
    return names


def exercise(name, arg, elf, args):
    screen = Screen(f'{name} {arg}') if args.live and name in GRAPHICS else None
    try:
        model = Machine(elf, arg, args.live, screen)
        result = model.run(name, args.timeout)
    finally:
        if screen:
            screen.pg.display.quit()
    if not args.live:
        validate(name, arg, result, elf.parent)
    elif result['exit'] not in (None, 0):
        raise ValueError(f"guest exit {result['exit']}")
    # Keep the evidence numerical for large media and synthetic timing workloads.
    if name == 'bad-apple' or name in BENCHMARKS:
        result.pop('output')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('program', help='kernels, one kernel directory name, cpu-tests, cpu/NAME, '
                                        'benchmarks, microbench, dhrystone or coremark')
    parser.add_argument('--source', type=Path, default=os.getenv('AM_KERNELS_HOME'))
    parser.add_argument('--nemu', type=Path, default=os.getenv('NEMU_HOME'), help='external NEMU source root')
    parser.add_argument('--mainargs', help='AM argument string, e.g. 1 through 8 for demo')
    parser.add_argument('--live', action='store_true', help='interactive execution, use pygame-ce for graphics')
    parser.add_argument('--timeout', type=float, default=120, help='wall time limit per guest in seconds')
    args = parser.parse_args()
    names = selection(parser, args)
    try:
        cc = compiler()
    except (OSError, RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    workspace = SDK / 'testdir'
    workspace.mkdir(exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='am-kernels-', dir=workspace))
    print(f'Model reports and local build files: {out}', flush=True)
    report = {'model': 'ECOS RV32IM single hart', 'hardware': False, 'live': args.live,
              'compiler': subprocess.check_output([cc, '--version'], text=True).splitlines()[0],
              'nemu': str(args.nemu.resolve()) if 'nemu' in names and args.nemu else None,
              'source': str(args.source.resolve()), 'cases': []}
    for name in names:
        arguments = [args.mainargs] if args.mainargs is not None else [
            {'hello': 'ECOS', 'microbench': 'test', 'demo': '1'}.get(name, '')]
        if name == 'demo' and not args.live and args.mainargs is None:
            arguments = list('12345678')
        try:
            elf = build(name, args.source.resolve(), out / name, args.nemu.resolve() if args.nemu else None)
            digest = hashlib.sha256(elf.read_bytes()).hexdigest()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f'FAIL {name} build: {exc}', file=sys.stderr)
            report['cases'].append(dict(name=name, result='FAIL', error=str(exc)))
            continue
        for arg in arguments:
            case = dict(name=name, mainargs=arg, elf_sha256=digest)
            try:
                result = exercise(name, arg, elf, args)
                case.update(result, result='LIVE' if args.live else 'PASS')
                if name == 'nemu':
                    case['welcome_exercise_removed'] = (elf.parent / 'monitor.c').is_file()
                print(f"{case['result']} {name} {arg}  exit={case['exit']} frames={case['frames']} "
                      f"keys={case['keys_read']} yields={case['yields']} irqs={case['timer_interrupts']}", flush=True)
            except (OSError, ImportError, KeyError, RuntimeError, ValueError, UcError) as exc:
                case.update(result='FAIL', error=str(exc))
                print(f'FAIL {name} {arg}: {exc}', file=sys.stderr)
            report['cases'].append(case)
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    failures = sum(c['result'] == 'FAIL' for c in report['cases'])
    print(f"{len(report['cases'])} model cases, {failures} failed. Simulated times are not benchmark scores.")
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
