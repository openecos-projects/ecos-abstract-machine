"""Compile local AM programs for the ECOS RV32 software model only."""
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
AM = HERE.parent
SDK = AM.parents[1]
KERNELS = ('hello', 'blockchain', 'demo', 'slider', 'snake', 'typing-game', 'litenes',
           'bad-apple', 'yield-os', 'thread-os', 'nemu')


def nemu_sources(root, out):
    # Minimal RV32 AM interpreter configuration, using NEMU's own built-in guest.
    config = out / 'generated/autoconf.h'
    config.parent.mkdir(exist_ok=True)
    config.write_text('''#define CONFIG_TARGET_AM 1
#define CONFIG_ISA_riscv 1
#define CONFIG_MBASE 0x80000000u
#define CONFIG_MSIZE 0x02000000u
#define CONFIG_PC_RESET_OFFSET 0
#define CONFIG_PMEM_GARRAY 1
#define CONFIG_DEVICE 1
#define CONFIG_HAS_SERIAL 1
#define CONFIG_SERIAL_MMIO 0xa00003f8
''')
    sources = ['nemu-main.c', 'am-bin.S', 'monitor/monitor.c', 'engine/interpreter/init.c',
               'engine/interpreter/hostcall.c', 'cpu/cpu-exec.c', 'memory/paddr.c', 'memory/vaddr.c',
               'utils/state.c', 'utils/log.c', 'utils/timer.c', 'device/device.c', 'device/serial.c',
               'device/io/map.c', 'device/io/mmio.c', 'isa/riscv32/init.c', 'isa/riscv32/inst.c',
               'isa/riscv32/logo.c', 'isa/riscv32/reg.c']
    # The teaching checkout deliberately stops at the welcome exercise. Remove
    # only that exact two-line exercise in the build copy. Preserve all checks.
    monitor = root / 'src/monitor/monitor.c'
    exercise = ('  Log("Exercise: Please remove me in the source code and compile NEMU again.");\n'
                '  assert(0);\n')
    text = monitor.read_text(encoding='utf-8')
    paths = [root / 'src' / name for name in sources]
    if text.count(exercise) == 1:
        copy = out / 'monitor.c'
        copy.write_text(text.replace(exercise, ''), encoding='utf-8')
        paths[paths.index(monitor)] = copy
    return paths


@lru_cache(maxsize=1)
def compiler():
    prefix = os.getenv('CROSS_COMPILE')
    if not prefix:
        sys.path.insert(0, str(SDK / 'tools/ecos_cli/src'))
        from ecos_cli import toolchain
        manifest, host = toolchain.load_manifest(), toolchain.detect_host()
        status = toolchain.compatible_installation_status(
            manifest, toolchain.default_prefix(), host, legacy_roots=(toolchain.legacy_prefix(),))
        if status['state'] == 'installed':
            return str(toolchain.compiler_path(Path(status['root']), manifest, host))
    cc = shutil.which((prefix or 'riscv-none-elf-') + 'gcc')
    if not cc:
        raise ValueError('Install the SDK toolchain or set CROSS_COMPILE')
    return str(Path(cc).absolute())


def build(name, source, out, nemu=None, *, application=None):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cc = compiler()
    root = source / 'kernels' / name
    options = []
    mode = []
    if application is not None:
        root = source
        files = [root / path for path in application['sources']]
        options = ['-I' + str(root / path) for path in application['include_dirs']]
        options += ['-I' + str(AM / 'student/include')]
        if application['no_args']:
            mode = ['-DKERNEL_NOARGS']
    elif name == 'nemu':
        if not nemu or not (nemu / 'src/nemu-main.c').is_file():
            raise ValueError('nemu requires an external NEMU_HOME source checkout')
        root = nemu
        files = nemu_sources(root, out)
        mode = ['-DKERNEL_NEMU']
        options = ['-D__GUEST_ISA__=riscv32', '-I' + str(root / 'src/isa/riscv32/include'), '-I' + str(out)]
    elif name.startswith('cpu/'):
        root = source / 'tests/cpu-tests'
        files = [root / 'tests' / (name[4:] + '.c')]
        mode = ['-DKERNEL_NOARGS']
    elif name == 'coremark':
        root = source / 'benchmarks/coremark'
        mode = ['-DKERNEL_NOARGS']
        files = sorted((root / 'src').glob('*.c'))
        options = ['-DMAIN_HAS_NOARGC=1', '-DPERFORMANCE_RUN=1', '-DITERATIONS=10']
    elif name == 'dhrystone':
        root = source / 'benchmarks/dhrystone'
        mode = ['-DKERNEL_NOARGS']
        files = [root / 'dry.c']
    elif name == 'microbench':
        root = source / 'benchmarks/microbench'
        files = sorted(p for p in (root / 'src').rglob('*') if p.suffix in ('.c', '.cc'))
    elif name in KERNELS:
        files = sorted((root / 'src').rglob('*.cpp' if name == 'blockchain' else '*.c'))
        if not files:
            files = sorted(root.glob('*.c'))
        if name not in ('hello', 'demo', 'blockchain'):
            mode = ['-DKERNEL_NOARGS']
        if name == 'slider':
            files.append(root / 'image.S')
        if name == 'bad-apple':
            video = out / 'video.frame'
            # This source tree has playback disabled. Decode the video stream only.
            subprocess.run([os.environ.get('FFMPEG', 'ffmpeg'), '-nostdin', '-v', 'error', '-y',
                            '-i', str(root / 'bad-apple.mp4'), '-an', '-s', '80x25', '-pix_fmt', 'monow',
                            '-f', 'rawvideo', str(video)], check=True, timeout=120)
            if not video.stat().st_size or video.stat().st_size % 250:
                raise ValueError('Invalid monochrome video data')
            (out / 'empty.pcm').write_bytes(b'')
            options += ['-DVIDEO_ROW=25', '-DVIDEO_COL=80', '-DAUDIO_FREQ=44100', '-DAUDIO_CHANNEL=1',
                        '-DVIDEO_FILE="video.frame"', '-DAUDIO_FILE="empty.pcm"', '-Wa,-I', '-Wa,' + str(out)]
            files.append(root / 'resources.S')
    else:
        raise ValueError('Unknown program ' + name)
    if not files or not root.is_dir():
        raise ValueError('Missing sources for ' + name)
    common = ['-march=rv32im_zicsr', '-mabi=ilp32', '-msmall-data-limit=0', '-O2', '-ffreestanding',
              # GCC applies the last matching mapping, including nested SDK/testdir sources.
              f'-ffile-prefix-map={SDK}=sdk', f'-ffile-prefix-map={root}=program', f'-ffile-prefix-map={out}=build',
              '-fno-strict-aliasing', '-fdata-sections', '-ffunction-sections', '-fno-common', '-Wall',
              '-Werror=implicit-function-declaration', '-DECOS_HAS_MONOTONIC_TIME=1']
    includes = [AM / 'include', AM / 'upstream/am/include', AM / 'upstream/klib/include']
    includes += [SDK / path / 'include' for path in ('components/core', 'components/libc',
                 'components/heap', 'arch/riscv', 'boards', 'hal/time')]
    common += ['-I' + str(p) for p in includes]
    sources = [HERE / 'start.S', AM / 'cte/trap.S', AM / 'cte/context.c', HERE / 'cte.c',
               HERE / 'platform.c', AM / 'src/trm.c', AM / 'src/ioe.c']
    sources += [SDK / 'components' / path for path in ('time/src/time.c', 'heap/src/heap.c',
                'libc/src/stdio.c', 'libc/src/stdio_port.c', 'libc/src/string.c')]
    sources.append(AM / 'student/klib.c')
    objects = []
    for i, path in enumerate(sources + files):
        flags = common.copy()
        if path in files:
            flags += ['-Dmain=kernel_main', '-I' + str(root / 'include'), *options]
        if path == HERE / 'platform.c':
            flags += mode
        if path == AM / 'src/trm.c':
            flags += ['-fno-inline']  # Keep halt as the emulator's single exit point.
        if path == AM / 'src/ioe.c':
            flags += ['-Dioe_read=basic_read', '-Dioe_write=basic_write']
        if path.suffix in ('.cpp', '.cc'):
            flags.remove('-Werror=implicit-function-declaration')
            flags += ['-std=gnu++17', '-fno-exceptions', '-fno-rtti', '-include', str(HERE / 'entry.h')]
        elif path.suffix == '.c':
            flags += ['-std=gnu11']
            if name == 'nemu' and path in files:
                flags += ['-include', str(HERE / 'nemu.h')]
        obj = out / f'{i}-{path.stem}.o'
        env = dict(os.environ, SOURCE_DATE_EPOCH='0')  # NEMU prints __DATE__ and __TIME__.
        subprocess.run([cc, *flags, '-c', str(path), '-o', str(obj)], cwd=root, env=env, check=True, timeout=60)
        objects.append(str(obj))
    elf = out / 'model.elf'
    subprocess.run([cc, *common[:2], '-nostdlib', '-Wl,--gc-sections', '-T', str(HERE / 'ram.ld'),
                    *objects, '-lgcc', '-o', str(elf)], check=True, timeout=60)
    return elf
