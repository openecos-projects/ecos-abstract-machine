"""Self-contained guest regression. No kernel checkout, assets or display required."""
import sys
import tempfile
import unittest
from pathlib import Path

AM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AM / 'model'))
from build import SDK, build
from machine import Machine, KEYS
from run import validate


class ModelTest(unittest.TestCase):
    def guest(self, source):
        workspace = SDK / 'testdir'
        workspace.mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=workspace)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        app = root / 'kernels/hello'
        app.mkdir(parents=True)
        (app / 'hello.c').write_text(source, encoding='utf-8')
        return build('hello', root, root / 'out')

    def test_io_and_heap(self):
        elf = self.guest(r'''
#include <am.h>
#include <klib.h>
int main(const char *args) {
    if (strcmp(args, "ECOS") || !ioe_init()) return 1;
    if (io_read(AM_TIMER_UPTIME).us == 0 || !io_read(AM_TIMER_CONFIG).has_rtc) return 2;
    AM_INPUT_KEYBRD_T key = io_read(AM_INPUT_KEYBRD);
    if (key.keycode != AM_KEY_UP || !key.keydown) return 3;
    if (io_read(AM_INPUT_KEYBRD).keydown || io_read(AM_INPUT_KEYBRD).keycode) return 4;
    uint32_t *p = malloc(8);
    if (!p || IN_RANGE((void *)p, heap)) return 5;
    p[0] = 0xabcdef; p[1] = 0x123456;
    io_write(AM_GPU_FBDRAW, -1, 0, p, 2, 1, true);
    free(p);
    printf("Hello, AbstractMachine!\nmainargs = '%s'.\n", args);
    return 0;
}
''')
        machine = Machine(elf, 'ECOS')
        machine.keys.extend([0x8000 | KEYS['UP'], KEYS['UP']])
        result = machine.run('hello', 5)
        validate('hello', 'ECOS', result, elf.parent)
        self.assertEqual(result['frames'], 1)
        self.assertEqual(result['keys_read'], 2)
        self.assertEqual(machine.cpu.mem_read(machine.symbols['model_pixels'], 8),
                         b'\x56\x34\x12\0\0\0\0\0')
        failed = Machine(elf, 'wrong').run('hello', 5)
        with self.assertRaisesRegex(ValueError, 'guest exit 1'):
            validate('hello', 'wrong', failed, elf.parent)

    def test_scheduler(self):
        elf = self.guest(r'''
#include <am.h>
#include <klib.h>
static char stack[8192];
static Context *boot, *worker;
static volatile int progress, lock;
static Context *schedule(Event ev, Context *prev) {
    if (ienabled()) halt(1);
    if (ev.event == EVENT_YIELD && progress == 0) {
        boot = prev;
        return worker;
    }
    if (ev.event == EVENT_IRQ_TIMER && progress == 1) {
        progress = 2;
        return boot;
    }
    halt(2);
}
static void task(void *arg) {
    if (arg != stack || !ienabled() || cpu_current() != 0 || cpu_count() != 1) halt(3);
    if (atomic_xchg((int *)&lock, 1) || !ienabled()) halt(4);
    progress = 1;
    for (;;) {}
}
int main(const char *args) {
    if (cte_init(NULL) || !cte_init(schedule)) return 5;
    if (kcontext(RANGE(stack, stack + 1), task, stack)) return 6;
    worker = kcontext(RANGE(stack, stack + sizeof stack), task, stack);
    iset(false);
    yield();
    return progress == 2 && lock == 1 && !ienabled() ? 0 : 7;
}
''')
        result = Machine(elf).run('thread-os', 5)
        self.assertEqual((result['exit'], result['timer_interrupts'], result['yields']), (0, 1, 1))

    def test_no_progress_times_out(self):
        elf = self.guest('int main(const char *args) { for (;;) {} }\n')
        with self.assertRaises(TimeoutError):
            Machine(elf).run('hello', 0.05)


if __name__ == '__main__':
    unittest.main()
