# AM RV32 运算与访存自检

可在 StarrySky L4C1、L4C2、L4C3、L5、T1-Pico 和 T2-Pico 上构建。程序从 AM 入口读取易变操作数，检查无符号加法回绕、逻辑与算术移位，再用 AM 的 `heap` 前五个字节验证小端布局和重叠复制。`memcpy`、`memmove` 和 `memcmp` 由工具链或 ECOS libc 提供。

```sh
mkdir -p testdir
python3 tools/ecos.py --sdk "$PWD" project create am-cpu-check --board t2-pico --path testdir
python3 tools/ecos.py --sdk "$PWD" build --project testdir/am-cpu-check
python3 environments/abstract-machine/tests/rv32.py am-cpu-check testdir/am-cpu-check
```

正常时控制台输出 `AM CPU check PASS`，`ecos_am_exit_code` 为 0。退出码 1、2、3 分别对应运算、堆区不足、访存结果错误。可以在独立工程中修改预期字节，观察失败再恢复。该示例只检查上述 C 程序行为，尚未覆盖上游 CPU Tests 或 RISC-V 指令集一致性测试。
