# AM Kernels 的 RV32 软件模型

在 ECOS Embedded SDK 4.x 源码树内运行 `environments/abstract-machine/model/run.py`。它直接编译用户指定的本地 AM 程序，复用 AM 的 TRM、IOE 和 SDK 的时间、堆、libc 与 RISC-V 中断原语。使用独立的 RV32IM Zicsr 单 hart 模型、128 MiB RAM 和模拟设备。**`model.elf` 只供 Unicorn 加载，不能烧录到开发板。**

## T2-Pico 固件模型

从 SDK 根目录调用 `python3 -B environments/abstract-machine/model/t2.py all --source "$AM_KERNELS_HOME"`。也可把 `all` 换成 `ant`、`snake` 或 `typing-game`。已验来源是 `NJU-ProjectN/am-kernels` 标记 `76c80f8b5b4fdeeabe1b7caa167953cd64c16545` 的本地课程副本，保留根目录及程序自带许可。请仅使用有权使用的本地源码。适配器不会下载或分发课程素材。

脚本在临时工程中加入板级初始化和简单的确定性 `rand`，调整头文件、无参数入口、未使用参数和有符号比较。`demo` 只选择 `ant`，检查分配失败。`typing-game` 额外链接工具链的 `libgcc` 支持 64 位除法。用实际 T2-Pico Flash XIP 固件验证显示和输入，观测至少三个不同的完整 RGB565 帧及上下黑边。`ant` 取得四帧后停止，另外两个程序须消费串口输入并以 0 退出。这里没有运行完整课程应用集、烧录设备或测量物理刷新率。

## 准备与运行

先准备 SDK 的 RISC-V GCC 工具链与 Python 依赖。模型额外依赖 `unicorn`、`pyelftools`。交互图形窗口需要 `pygame-ce` 和可用的 SDL 显示环境。视频例程需要 FFmpeg，可通过 `FFMPEG` 指定可执行文件。默认查找 SDK 管理的工具链，然后查找 `PATH` 中的 `riscv-none-elf-gcc`。如需指定编译器前缀，可设置 `CROSS_COMPILE`。

在 SDK 根目录运行。`AM_KERNELS_HOME` 指向含 `kernels/`、`tests/`、`benchmarks/` 的本地源码根目录。`NEMU_HOME` 指向独立的 NEMU 源码树，只在运行 `nemu` 时需要。两者也可分别用 `--source DIR` 和 `--nemu DIR` 指定。

```sh
export AM_KERNELS_HOME=/path/to/am-kernels
export NEMU_HOME=/path/to/nemu
runner=environments/abstract-machine/model/run.py
python3 -B "$runner" hello --mainargs 'ECOS Lab' --live
python3 -B "$runner" kernels
python3 -B "$runner" cpu-tests
python3 -B "$runner" benchmarks
```

每次在 SDK 的 `testdir/am-kernels-*/` 下创建独立构建目录。`report.json` 包含编译器版本、ELF SHA-256、实际参数、退出码、帧摘要、输入次数、异常计数和结论。批量运行遇到单项失败会继续，任一失败时退出码为 1。缺少程序、资源或 NEMU 源码时不会替换成空实现。源码不在 SDK 内分发，模型不会下载资源或调用外部 Makefile。只运行可信来源的本地程序，构建目录可能包含原程序的资源，请按其授权范围使用。

## 观察程序

默认模式自动验证，按采样推进虚拟时钟，图形界面无需显示器。`--live` 使用宿主时间、真实键盘及图形窗口，控制台输出到终端。关闭窗口可以结束连续程序，交互会话单列为 `LIVE`。每个程序默认限时 120 秒，可用 `--timeout` 调整。`--live` 只适用于单个程序。

```sh
python3 -B "$runner" demo --mainargs 7 --live
python3 -B "$runner" snake --live
python3 -B "$runner" typing-game --live
python3 -B "$runner" yield-os
python3 -B "$runner" thread-os
python3 -B "$runner" cpu/add
```

| 程序 | 默认模式核验内容 |
| --- | --- |
| `hello` | 匹配完整输出及 `mainargs`，退出码为 0 |
| `blockchain` | 执行原 C++ 程序，输出三次区块完成记录并正常退出 |
| `demo` | 分别启动 1～8 的 ant、galton、hanoi、life、aclock、cmatrix、donut、bf，每项检查连续刷新和画面变化 |
| `slider` | 至少三帧并检查切图 |
| `snake` | 注入方向键，检查画面更新、游戏结束、Q 键退出 |
| `typing-game` | 注入字母和 Escape，检查状态文字、画面更新和退出 |
| `litenes` | 使用本地源树已有资源，检查输入消费及连续画面更新 |
| `bad-apple` | 仅使用本地视频流，按 80×25 单色帧转码。逐帧计数核对文本输出，运行至退出。无音频播放，交互播放应给足时限 |
| `yield-os` | 通过 `ecall` 让出执行权，核对至少六次异常和 `ABABAB` 输出 |
| `thread-os` | 在一个 hart 上注入定时中断，检查五个任务各运行至少两次 |
| `nemu` | 执行外部 NEMU 的 AM 解释器，检查内建 RV32 客体的四条指令及 `HIT GOOD TRAP` |

`kernels` 共 11 个目录、18 个运行项。连续程序达到观测条件时停止，报告的 `exit` 为 `null`。这是有界运行证据，不能据此推断全部交互、长稳或程序自然退出。`cpu-tests` 枚举 `tests/cpu-tests/tests/*.c`，逐个运行并要求退出码为 0。`benchmarks` 执行 MicroBench 的 `test` 组、CoreMark 的 10 次功能运行和 Dhrystone。虚拟时基不代表实际性能，不得引用模型分数。

## 适配边界

- 验证使用的本地 am-kernels 副本标记上游 `76c80f8b5b4fdeeabe1b7caa167953cd64c16545`，含本地调整的构建文件、视频和基准程序。模型按该目录组织选择 C、C++ 和汇编输入，程序本体保持原样。C++ 入口只支持本例所需的独立运行时子集。
- `kernels/nemu` 仅含外部构建脚本。这里在 Unicorn 上运行 NEMU 的 `CONFIG_TARGET_AM` 解释器，使用最小 RV32 配置、32 MiB 客体内存及串口。验证过的 [NEMU 修订](https://github.com/NJU-ProjectN/nemu/tree/61a95c38d8a29b73cee6567547b681133560a11b) 在欢迎语后有要求学生移除的 `assert(0)`。构建器只在临时副本中移除精确匹配的这两行，并记录 `welcome_exercise_removed`，其他断言保留。未调用会改写外部工程配置的原 Makefile，也未验证原生 NEMU 套 NEMU。
- 模型提供 400×300 帧缓冲、按键、虚拟秒钟、独立分配池及部分 Klib 兼容函数。RTC 的日期固定为 2000-01-01。CTE 通过模拟器送入机器态异常，实际 RV32 汇编保存现场并执行 `mret`。`cpu_count()` 恒为 1，`atomic_xchg` 仅在单 hart 关中断区内有效。未实现多核、VME、音频或外设实际驱动。
- `python3 -B environments/abstract-machine/tests/kernel_model.py` 可在没有外部程序和素材时验证内存、输入、画面裁剪、计时、上下文恢复、异常退出及超时路径。
