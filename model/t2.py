"""Build local teaching programs for T2-Pico, then check physical panel traffic in Unicorn."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

AM = Path(__file__).resolve().parents[1]
SDK = AM.parents[1]
sys.path.insert(0, str(AM / 'tests'))
from rv32 import Image
from t2_panel import Panel
from unicorn import UC_HOOK_MEM_WRITE, riscv_const as reg

PROGRAMS = {'ant': ['demo/src/ant/ant.c', 'demo/include/io.h'],
            'snake': ['snake/snake.c'], 'typing-game': ['typing-game/game.c', 'typing-game/font.c']}


def build(source, name, parent):
    def ecos(*args):
        subprocess.run([sys.executable, SDK / 'tools/ecos.py', '--sdk', SDK, *args],
                       check=True, timeout=120)
    files = [source / 'kernels' / path for path in PROGRAMS[name]]
    if not all(path.is_file() for path in files):
        raise ValueError(f'Missing {name} sources under {source}/kernels')
    ecos('project', 'create', 'am-pixels', '--name', name, '--board', 't2-pico', '--path', parent)
    project = parent / name
    for license in [source / 'LICENSE', files[0].parent / 'LICENSE']:
        if license.is_file():
            shutil.copyfile(license, project / ('LICENSE' if license.parent == source else 'LICENSE.program'))
    for path in files[1:]:
        shutil.copyfile(path, project / path.name)
    manifest = project / 'ecos-example.yml'
    sources = 'main.c, font.c' if name == 'typing-game' else 'main.c'
    manifest.write_text(manifest.read_text().replace('sources: [main.c]',
                        f'sources: [{sources}]\ninclude_dirs: [.]'), encoding='utf-8')
    # The SDK libc has no stdlib.h. Klib declares rand and malloc.
    text = files[0].read_text(encoding='utf-8').replace('#include <stdlib.h>', '#include <klib.h>')
    # Keep small portability adjustments confined to this generated project.
    text = text.replace('i < LENGTH(chars)', 'i < (int)LENGTH(chars)')
    text = text.replace('i < LENGTH(buf)', 'i < (int)LENGTH(buf)')
    if name == 'typing-game':
        with (project / 'CMakeLists.txt').open('a', encoding='utf-8') as out:
            out.write('\ntarget_link_libraries(firmware PRIVATE gcc)\n')
    if name == 'ant':
        text = text.replace('void refresh(int x, int y) {',
                            'void refresh(int x, int y) { (void)x; (void)y;')
        text = text.replace('pix = malloc(w * h);', 'pix = malloc(w * h); if (!pix) halt(-7);')
        header = project / 'io.h'
        header.write_text(header.read_text().replace('void set_color(int c) {',
                                                      'void set_color(int c) { (void)c;'))
    if name != 'ant':
        if text.count('int main()') != 1:
            raise ValueError('Unexpected course entry signature')
        text = text.replace('int main()', 'static int course_main(void)')
    call = 'ant(); return 0;' if name == 'ant' else 'return course_main();'
    (project / 'main.c').write_text('''#include <ecos/am/panel.h>
#include <ecos/am/sdram.h>
#include <am.h>
#include <klib.h>
int rand(void) {
    static uint32_t state = 1;
    state = state * 1103515245u + 12345u;
    return (state >> 16) & 32767;
}
''' + text + '''
int main(const char *args) {
    (void)args;
    int err = ecos_am_sdram_init(8u << 20);
    if (err) return err;
    if (!ioe_init()) return 1;
    err = ecos_am_panel_init(400, 300);
    if (err) return err;
    ''' + call + '\n}\n', encoding='utf-8')
    ecos('build', '--project', project)
    return project


def check(project, name):
    image = Image(project)
    panel = Panel(b'', button=False)
    image.start(real_bsp=True, setup=panel.setup, step_us=2000)
    cpu = image.cpu
    pc = image.symbols['main']
    address = image.symbols['ecos_am_exit_code']
    result = []

    def exit_code(uc, op, addr, size, value, data):
        result.append(value)
        uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_WRITE, exit_code, begin=address, end=address)
    sent = []
    for _ in range(800):
        cpu.emu_start(pc, 0, count=500000)
        pc = cpu.reg_read(reg.UC_RISCV_REG_PC)
        if result or (name == 'ant' and len(panel.frames) >= 4):
            break
        if name != 'ant' and panel.frames and not sent:
            sent.append(ord('6' if name == 'snake' else 'a'))
            panel.keys.extend(sent)
        if len(sent) == 1 and ((name == 'snake' and b'GAME OVER' in image.output) or
                               (name == 'typing-game' and len(panel.frames) >= 12)):
            sent.append(ord('q') if name == 'snake' else 27)
            panel.keys.append(sent[-1])
    else:
        raise TimeoutError((name, hex(pc), len(panel.frames), image.output[-80:]))
    assert result == ([] if name == 'ant' else [0]), (name, result)
    assert not panel.keys and len(set(panel.frames)) >= 3, (name, len(set(panel.frames)))
    assert all(frame[:4096] == frame[-4096:] == bytes(4096) for frame in panel.frames)
    if name == 'typing-game':
        assert b'Hit:' in image.output
    return dict(program=name, input=sent, exit=result, frames=len(panel.frames),
                unique_frames=len(set(panel.frames)), sha256=hashlib.sha256(image.binary).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('program', choices=['all', *PROGRAMS], default='all', nargs='?')
    parser.add_argument('--source', type=Path, default=os.environ.get('AM_KERNELS_HOME'))
    args = parser.parse_args()
    if not args.source or not __debug__:
        parser.error('provide --source or AM_KERNELS_HOME and run without -O')
    root = SDK / 'testdir'
    root.mkdir(exist_ok=True)
    parent = Path(tempfile.mkdtemp(prefix='am-t2-', dir=root))
    print('Local projects:', parent, flush=True)
    cases = []
    for name in PROGRAMS if args.program == 'all' else [args.program]:
        cases.append(check(build(args.source, name, parent), name))
        print('PASS', cases[-1], flush=True)
    (parent / 'report.json').write_text(json.dumps(cases, indent=2) + '\n')


if __name__ == '__main__':
    main()
