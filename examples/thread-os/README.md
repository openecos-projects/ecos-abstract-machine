# AM Thread OS

在 StarrySky T2-Pico 和 T1-Pico 默认 Flash XIP 配置上验证单 hart 定时抢占。启动时只执行一次 `yield()`。首个任务开始后，`iset(true)` 通过 SDK CLINT 驱动设定比较值，打开 `mie.MTIE` 和全局中断。每次定时事件重新设置比较值，切换至下一个任务。默认时基为 5 MHz，间隔为 50,000 个计数，实际间隔还包含处理延迟。

从 SDK 根目录构建并验证，需先初始化对应的 AM 子模块和安装 Unicorn。选择 `t1-pico` 可验证另一板型。

```sh
mkdir -p testdir
python3 tools/ecos.py --sdk "$PWD" project create am-thread-os --board t2-pico --path testdir
python3 tools/ecos.py --sdk "$PWD" build --project testdir/am-thread-os
python3 environments/abstract-machine/tests/rv32.py am-thread-os testdir/am-thread-os
```

UART0 115200 8N1 应持续出现 `Thread-B on CPU #0` 等五个任务的完整行。模型检查 A～E 各至少两行、至少十次定时切换和 `timer_switches`。程序不会主动返回。串口打印次数不等于抢占次数。只看到 B 时检查 `mtvec`、`mie.MTIE`、`mstatus.MIE`、`mtime`、`mtimecmp` 和板级 MTIP 路由。不能同时使用 SDK PLIC 中断后端或其他比较器写入者。

异常停机时检查 `ecos_am_exit_code`。1 为 CTE 接管或 hart 数错误，2 为非预期事件，3 为栈哨兵损坏，4 为建栈失败，5 为控制台输出失败，6～7 为调度启动失败。负值是 SDK 错误码。模型不证明实际中断可达性、时钟精度或长期栈余量。

移植自 [NJU-ProjectN/am-kernels 的 thread-os](https://github.com/NJU-ProjectN/am-kernels/tree/76c80f8b5b4fdeeabe1b7caa167953cd64c16545/kernels/thread-os)。保留五个任务、输出锁和轮询延时，适配 AM 入口和单 hart 调度。每个任务使用 2 KiB 的 BSS 栈，增加低端哨兵与定时切换计数，首个任务就绪后才启用抢占。

## 上游许可

The AbstractMachine software is:

Copyright (c) 2018-2020 Yanyan Jiang and Zihao Yu

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
