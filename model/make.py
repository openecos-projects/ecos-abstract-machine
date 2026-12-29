"""Translate an explicit GNU Make course invocation into one ECOS CLI command."""
import os
from pathlib import Path
import subprocess
import sys


def main(action):
    sdk = Path(__file__).resolve().parents[3]
    run = action == 'run'
    args = [sys.executable, sdk / 'tools/ecos.py', '--sdk', sdk, 'am', 'run' if run else 'build', '.']
    for source in os.environ['SRCS'].split():
        args.extend(['--src', source])
    if os.getenv('NO_ARGS') == '1':
        args.append('--no-args')
    if os.getenv('MAINARGS'):
        args.append('--mainargs=' + os.environ['MAINARGS'])
    if run:
        if os.getenv('FRAMES'):
            args.extend(['--frames', os.environ['FRAMES']])
    else:
        if not os.getenv('BOARD'):
            sys.exit('Set BOARD for image, e.g. BOARD=t2-pico')
        args.extend(['--board', os.environ['BOARD'], '--path', os.getenv('ECOS_OUT') or '..',
                     '--devices', os.getenv('DEVICES') or 'basic'])
        if os.getenv('NAME'):
            args.extend(['--name', os.environ['NAME'] + '-ecos'])
    return subprocess.call(args)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
