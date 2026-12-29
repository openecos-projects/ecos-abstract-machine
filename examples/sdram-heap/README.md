# AM SDRAM 堆与 Klib 分配

`am-sdram-heap` 适用于 StarrySky T1-Pico 和 T2-Pico 的默认 Flash XIP 配置。入口、静态数据和栈保持原布局。本例用外部堆保留 8 MiB 的 `Area heap`，用该范围的前 400×300 个 32 位字模拟前缓冲区，另外用 Klib 的 `calloc` 分配后缓冲区并用 `realloc` 加倍。整个 8 MiB 区域写入与下标相关的图样并逐字回读。没有连接显示器，也不配置显示引脚。

在已初始化 AM 子模块的 SDK 根目录执行，准备好 RISC-V 工具链和 Unicorn。换用 `t1-pico` 时请在另一个空工程目录下创建。

```sh
mkdir -p testdir
python3 tools/ecos.py --sdk "$PWD" project create am-sdram-heap --board t2-pico --path testdir
python3 tools/ecos.py --sdk "$PWD" build --project testdir/am-sdram-heap
python3 environments/abstract-machine/tests/rv32.py am-sdram-heap testdir/am-sdram-heap
```

正常输出 `AM SDRAM 8 MiB area PASS` 并以 0 停机。`AM SDRAM unavailable` 表示未取得 AM 保留区，检查 `ecos_am_exit_code`，-3 表示未开启外部堆，-7 表示启动未登记可用池或空间不足。`AM SDRAM buffer FAIL` 的 1～6 分别表示布局、分配、清零、扩容、数据保持和末字校验失败。

移植时保留 `.ecos/project.config` 的 `CONFIG_BOARD_SDRAM_HEAP=y`，显式选择 `components: [am-sdram, am-runtime]`。在读取 `heap`、分配缓冲区和启动任务之前调用一次 `ecos_am_sdram_init(bytes)`，大小为正的 4096 字节倍数。成功后仅用 `free` 释放 Klib 返回的指针，不释放 `heap.start`。调用须串行化，禁止在中断内分配。保持板级时钟配置稳定。

实板运行会覆盖本例取得的 SDRAM。先确认板卡、接线、内存使用和加载授权。模型只验证启动、内存管理和软件读写逻辑。真实容量、刷新、缓存可见性和长时间稳定性需要独立测量。
