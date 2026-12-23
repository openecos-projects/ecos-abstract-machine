# ECOS Abstract Machine

ECOS Embedded SDK 4.x 的可选 RISC-V AM 适配。将本仓库作为 SDK 的 `environments/abstract-machine` 子模块使用。需要支持环境组件和示例发现的 ECOS CLI。

## 构建与使用

在 SDK 根目录执行以下命令。示例工程由 CLI 复制到独立目录。

```sh
python3 tools/ecos.py --sdk "$PWD" project create am-hello --board starrysky-l4-c2 --path testdir
python3 tools/ecos.py --sdk "$PWD" validate --project testdir/am-hello
python3 tools/ecos.py --sdk "$PWD" configure --project testdir/am-hello
python3 tools/ecos.py --sdk "$PWD" build --project testdir/am-hello
```

在生成的 `main.c` 中使用 `int main(const char *args)`。示例的 `defines` 只将应用入口改名为 `am_main`。SDK 启动及链接脚本保留原有的 `main(void)` 入口，由 `am-runtime` 初始化板级控制台，再传入空字符串调用 AM 应用。程序返回后，`halt` 将结果存入 `ecos_am_exit_code` 并停留在循环中。

## 已接入的功能

- TRM 提供 `putch`、`halt` 和由链接脚本 `_heap_start`、`_heap_end` 定义的 `Area heap`。应用自行管理该区间时应避免与其他分配器重复使用。
- IOE 支持 UART_CONFIG、UART_TX、UART_RX。采用 BSP 文本控制台的换行转换，接收无数据时返回 `(char)-1`。初始化失败、读写错误或短写会停止程序。
- 其他设备的 CONFIG 查询返回 `present=false`。不支持的读写调用 `halt(1)`。暂未实现单调微秒计时、CTE、VME、MPE。
- 复用上游 Klib 的头文件和 `putstr`、`io_read`、`io_write` 等宏。仅能链接 ECOS libc 实际提供的库函数，未接入完整 Klib 或上游 Make 构建系统。

## 验证

`am-hello` 依赖板级 console 和两个链接堆边界。已交叉链接 StarrySky L4C1、L4C2、L4C3、L5 和 T1 Pico。新板卡还需核对链接脚本与 BSP。

在安装了 `unicorn` 和 `pyelftools` 的 Python 环境中，可以从 SDK 根目录运行 L4 的 ELF 测试。

```sh
python3 environments/abstract-machine/tests/l4_elf.py testdir/am-hello/build/retrosoc_fw.elf
```

测试从 `main` 开始，用模拟的 BSP 验证输出、错误路径、非阻塞接收及 Timer 不可用的声明。它跳过硬件启动和真实 UART。实板验证时使用目标板配置的 console，复位后应输出一行 `Hello from ECOS AM`，调试器可观察到退出码 0。

## 上游来源

`upstream/` 保留 [NJU-ProjectN/abstract-machine](https://github.com/NJU-ProjectN/abstract-machine/tree/068dc8cc150c63388fc5f457ff7b7dd70c5dd0f5) 对应提交的 `am/include/{am.h,amdev.h,arch/riscv.h}`、`klib/include/{klib.h,klib-macros.h}` 和 [原许可证](upstream/LICENSE)。`include/am.h` 为 ECOS 指定 RISC-V 架构头。上游头文件中的接口声明并不表示本移植已实现相应功能。
