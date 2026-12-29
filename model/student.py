"""Run an independent AM application. No built-in lab expectations or scripted input."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from build import build
from machine import Machine, Screen


def run(request):
    root = Path(request['root'])
    with tempfile.TemporaryDirectory(prefix='ecos-am-') as temp:
        elf = build('student', root, Path(temp), application=request)
        os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
        screen = Screen(root.name) if request['window'] else None
        try:
            machine = Machine(elf, request['mainargs'], screen=screen)
            result = machine.run('student', request['timeout'], frames=request['frames'])
        finally:
            if screen:
                screen.pg.display.quit()
        result['output_truncated'] = machine.console_bytes > len(machine.serial)
        result['elf_sha256'] = hashlib.sha256(elf.read_bytes()).hexdigest()
        if result['exit'] is None:
            result['stop'] = 'frames' if request['frames'] and result['frames'] >= request['frames'] else 'window'
        return result


if __name__ == '__main__':
    try:
        print(json.dumps(run(json.load(sys.stdin))))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
