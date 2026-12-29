# AM Yield OS

在 StarrySky T2-Pico 和 T1-Pico 默认 Flash XIP 配置上观察两个任务协作切换。`cte_init` 接管机器态异常入口，第一次 `yield()` 进入任务 A，随后两个任务各输出一个字符并执行 `ecall`。UART0 115200 8N1 应连续输出 `ABABAB…`，不换行。本例不启用机器定时中断，不写 `mtimecmp`。

从 SDK 根目录构建并验证，需先初始化对应的 AM 子模块和安装 Unicorn。选择 `t1-pico` 可验证另一板型。

```sh
mkdir -p testdir
python3 tools/ecos.py --sdk "$PWD" project create am-yield-os --board t2-pico --path testdir
python3 tools/ecos.py --sdk "$PWD" build --project testdir/am-yield-os
python3 environments/abstract-machine/tests/rv32.py am-yield-os testdir/am-yield-os
```

模型观察六次切换后停止。程序在板上会持续运行，异常停机时检查 `ecos_am_exit_code`。1 表示 CTE 接管失败或启动上下文意外恢复，2 表示收到非预期事件或中断嵌套，3 表示栈哨兵损坏，4 表示任务上下文创建失败。控制台也可能通过 `halt(1)` 报错。不能同时使用 SDK PLIC 中断后端。

移植自 [NJU-ProjectN/am-kernels 的 yield-os](https://github.com/NJU-ProjectN/am-kernels/tree/76c80f8b5b4fdeeabe1b7caa167953cd64c16545/kernels/yield-os)。保留交替输出及轮询延时，适配 AM 入口和错误检查。移除不再恢复的启动 PCB，将任务栈缩至每个 4 KiB，控制块和低端哨兵独立于栈。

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
