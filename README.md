# ECOS Abstract Machine

ECOS Abstract Machine 是 [ECOS Embedded SDK](https://github.com/openecos-projects/embedded-sdk) 4.x 官方可选教学扩展，面向一生一芯与 RISC-V 课程。此仓库独立维护 AM 运行时、教学接口、学生程序适配、示例和模型。SDK 提供硬件接口、CLI 和构建系统。运行时依赖 SDK，普通原生工程无需初始化 AM。

## 配套开发与版本

在 SDK 源码根目录执行 `git submodule update --init -- environments/abstract-machine` 获取 SDK 固定的提交。开发时使用该目录作为 AM 工作树。单独克隆本仓库可阅读、修改和评审源码，脚本与测试按 SDK 中的子模块路径寻找依赖。

AM 以本仓库完整提交 ID 标识版本。提交变更时使用 `git commit -s`，在本仓库提交 PR，列出所用 SDK 提交、接口影响、原始观测和验证范围。待 AM 提交可公开获取后，在 SDK 单独更新子模块指针。不要把工作树改动、分支头或课程本地资源当作已发布版本。

从配套 SDK 的干净 checkout 执行 `python3 tools/ci_am.py` 核对两个提交。开发中可在准备好 SDK 工具链、Python 依赖和模拟器的 Linux 主机执行 `python3 -m tools.ci_tests --require-models`。软件模拟和实板测量分别留存。

## 运行自己编写的程序

在已选中配套 SDK 的环境中可以直接模拟本地课程程序，或将源码导入独立板级工程。以下命令从课程目录的父目录执行。

```sh
ecos am run ./my-lab --mainargs 41
ecos am build ./my-lab --board t2-pico --mainargs 41
ecos am run --project ./my-lab-ecos
```

`run` 在临时目录编译 C 和汇编，`build` 导入副本并生成固件，只导入用 `import`。多入口可用多次 `--src` 指定文件，`--no-args` 用于 `int main(void)`。图形课程在模拟器用 `--window`，无头用 `--frames N`，板级构建显式选 `--devices panel`。其他模式为 `basic`、`timer`、`sdram`、`cte`。启动适配器位于 `student/`，为导入工程和独立模型补充 `rand`、`srand`、`atoi`、`abs`、`strcat`、`strrchr`、`sprintf`、`vsprintf` 和 `exit`。板级动态分配要求 `sdram` 或 `panel`。已改写的工程默认报告自己的输出和退出值，`--check` 强制原实验断言。

可信 GNU Make 课程工程若声明 `NAME`、`SRCS` 并包含 `$(AM_HOME)/Makefile`，可以将 `AM_HOME` 指向本子模块，使用 `make ARCH=riscv32-ecos run` 或 `make ARCH=riscv32-ecos BOARD=t2-pico image`。只支持项目内相对源码路径，保留课程端自行生成资源的责任。原 Makefile 的编译标志、库列表、完整上游构建规则不会自动导入。

## 运行 am-kernels

[RV32 模型使用指南](model/README.md)提供 `kernels`、`cpu-tests` 和 `benchmarks` 三组命令。模型直接运行本地课程程序，支持图形、按键、控制台、时基、单 hart 上下文切换和定时中断。模型专用设备不改变开发板声明。以下命令在 SDK 根目录执行。

```sh
python3 -B environments/abstract-machine/model/run.py kernels --source /path/to/am-kernels --nemu /path/to/nemu
```

## 板级构建与使用

在 SDK 根目录执行以下命令。示例工程由 CLI 复制到独立目录。

```sh
python3 tools/ecos.py --sdk "$PWD" project create am-hello --board starrysky-l4-c2 --path testdir
python3 tools/ecos.py --sdk "$PWD" validate --project testdir/am-hello
python3 tools/ecos.py --sdk "$PWD" configure --project testdir/am-hello
python3 tools/ecos.py --sdk "$PWD" build --project testdir/am-hello
```

在生成的 `main.c` 中使用 `int main(const char *args)`。示例的 `defines` 只将应用入口改名为 `am_main`。SDK 启动及链接脚本保留原有的 `main(void)` 入口，由 `am-runtime` 初始化板级控制台，再传入空字符串调用 AM 应用。程序返回后，`halt` 将结果存入 `ecos_am_exit_code` 并停留在循环中。

## 板级已接入的功能

- TRM 提供 `putch`、`halt` 和默认由链接脚本 `_heap_start`、`_heap_end` 定义的 `Area heap`。应用自行管理该区间时应避免与其他分配器重复使用。
- IOE 支持 UART_CONFIG、UART_TX、UART_RX。采用 BSP 文本控制台的换行转换，接收无数据时返回 `(char)-1`。初始化失败、读写错误或短写会停止程序。
- Timer IOE 在具备 `monotonic-time` 的目标上通过 SDK `time` 组件读取 CLINT。`AM_TIMER_UPTIME.us` 从首次成功 `ioe_init()` 开始计时，重复初始化保留原点。首次读取时基失败返回 `false`，允许重试。保持时钟稳定，串行调用。`AM_TIMER_CONFIG.has_rtc` 始终为 `false`。L4 的 `present` 为 `false`。
- 其他设备的 CONFIG 查询返回 `present=false`。不支持的读写调用 `halt(1)`。计时采样错误、检测到换频或微秒数倒退时调用 `halt` 记录 SDK 错误。暂未实现 VME 和多核 MPE。
- 复用上游 Klib 的头文件和 `putstr`、`io_read`、`io_write` 等宏。板级库函数来自 ECOS libc，可选的 `am-sdram` 另提供四个动态分配函数。尚未接入完整 Klib。

## 验证

`am-hello` 和 [am-cpu-check](examples/cpu-check/README.md) 依赖板级 console 和两个链接堆边界，支持 StarrySky L4C1、L4C2、L4C3、L5、T1-Pico 和 T2-Pico。[am-uptime](examples/uptime/README.md) 支持 L5、T1-Pico 和 T2-Pico。三个例程都可以在 SDK 根目录用 Unicorn 运行下列模型，把示例名和工程目录换成要验证的组合。

```sh
python3 environments/abstract-machine/tests/rv32.py am-hello testdir/am-hello
```

## T2-Pico 图形和输入

使用 `ecos am run am-pixels --board t2-pico --path testdir` 创建并检查[图形实验](examples/pixels/README.md)。工程显式选择 `am-panel, am-sdram, am-runtime`，开启外部堆，在 `ecos_am_sdram_init` 和 `ioe_init` 成功后调用 `<ecos/am/panel.h>` 的 `ecos_am_panel_init(width, height)`。`ecos_am_panel_deinit()` 释放帧缓存和 SSI。仅支持单个前台调用者。

- `AM_GPU_CONFIG` 和 `AM_GPU_STATUS` 描述软件缓冲区。`AM_GPU_FBDRAW` 输入为行优先 `0x00RRGGBB`，保留原始行距裁剪越界坐标。矩形宽高均须在逻辑屏范围内。`sync=true` 全屏同步输出，允许空矩形单独刷新。128×128 原尺寸显示，400×300 采用最近邻缩放并加上下黑边。无加速命令或帧率保证。
- `AM_INPUT_KEYBRD` 轮询 USER 电平变化作为空格按下和释放。串口英文字母、回车、Esc 和 `8/2/4/6` 映射字母、回车、退出和上、下、左、右，下一次读返回释放。忽略未知字节。无硬件消抖或 ANSI 组合键解析。避免与 `AM_UART_RX` 竞争同一字节流。
- [课程适配说明](model/README.md)包含本地课程源码的 T2 固件入口。长时间任务栈探针用 `python3 environments/abstract-machine/tests/soak.py testdir/am-thread-os`，只适用于默认 CL1 构建和当前任务布局。

## CL1 上的外部堆

[am-sdram-heap](examples/sdram-heap/README.md) 使用 T1-Pico 或 T2-Pico 启动时登记的 SDRAM，源文件在 `sdram/`。要移植使用大块内存的课程程序，在 `ecos-example.yml` 中选择 `components: [am-sdram, am-runtime]` 和 `requires: [console, sdram]`，设置 `.ecos/project.config` 中的 `CONFIG_BOARD_SDRAM_HEAP=y`。在第一次使用 `heap` 或启动任务前执行初始化。

```c
#include <am.h>
#include <klib.h>
#include <ecos/am/sdram.h>

int main(const char *args) {
    (void)args;
    int status = ecos_am_sdram_init(8u * 1024u * 1024u);
    if (status != ECOS_OK) return status;
    /* The 8 MiB area and the Klib allocation do not overlap. */
    uint32_t *pixels = calloc(400u * 300u, sizeof(*pixels));
    if (!pixels) return 1;
    free(pixels);
    return 0;
}
```

保留区按 4096 字节对齐，大小是页的正整数倍，保留到复位。`malloc`、`calloc`、`realloc` 和 `free` 在剩余外部池中工作。不要释放 `heap.start`，不要在中断中调用分配函数。初始化失败保留原区域，重复初始化返回 `ECOS_ERR_BUSY`。仅选用 `am-runtime` 时不会自动将 `heap` 迁到 SDRAM。

## CL1 上的异常与任务切换

T2-Pico 和 T1-Pico 的默认 Flash XIP 工程可进一步运行 [am-yield-os](examples/yield-os/README.md) 和 [am-thread-os](examples/thread-os/README.md)。这两个示例由 NJU-ProjectN/am-kernels 的同名程序移植，随附上游许可。它们运行在片内 SRAM 中，不依赖独立软件模型的 128 MiB RAM。构建和执行命令见各示例目录。

在 `ecos-example.yml` 同时选择 `components: [am-cte-cl1, am-runtime]`。首次 `cte_init` 成功后独占 Direct 模式 `mtvec`，不能再使用 SDK PLIC 后端。两个环境共享 `cte/context.c` 和 `cte/trap.S` 中的整数现场与单 hart 原语。栈顶以 16 字节对齐，至少保留 1 KiB，应用自行检查实际栈余量。`iset(true)` 首次开启机器定时中断并独占 CLINT 比较器，`iset(false)` 仅关闭全局中断。事件处理程序应保持中断关闭，避免锁、打印及嵌套切换。

`tests/rv32.py` 对这两个实验执行实际 BSP、UART 及 CLINT 固件，模型提供寄存器读数和机器态异常投递。此阶段的板级 CTE 仍需实测 MTIP、上下文恢复、栈余量和串口。

模型核对制品，运行实际 BIN 启动路径，使用模拟控制台与计数器检查输出、退出码和错误路径。它只针对 SDK 默认构建的七个示例。`am-hello` 另检查计时器声明、回绕和失败重试，`am-uptime` 检查计数停走时的有限等待。时基精度、硬件复位和物理串口仍需另行测量。

在安装了 `unicorn` 和 `pyelftools` 的 Python 环境中，可以从 SDK 根目录运行 L4 的 ELF 测试。

```sh
python3 environments/abstract-machine/tests/l4_elf.py testdir/am-hello/build/retrosoc_fw.elf
```

测试从 `main` 开始，用模拟的 BSP 验证输出、错误路径、非阻塞接收及 Timer 不可用的声明。它跳过硬件启动和真实 UART。实板验证时使用目标板配置的 console，复位后应输出一行 `Hello from ECOS AM`，调试器可观察到退出码 0。

## 上游来源

`upstream/` 保留 [NJU-ProjectN/abstract-machine](https://github.com/NJU-ProjectN/abstract-machine/tree/068dc8cc150c63388fc5f457ff7b7dd70c5dd0f5) 对应提交的 `am/include/{am.h,amdev.h,arch/riscv.h}`、`klib/include/{klib.h,klib-macros.h}` 和 [原许可证](upstream/LICENSE)。`include/am.h` 为 ECOS 指定 RISC-V 架构头。上游头文件中的接口声明并不表示本移植已实现相应功能。
