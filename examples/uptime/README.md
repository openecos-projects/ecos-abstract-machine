# AM 单调计时实验

在 T1-Pico、T2-Pico 或 L5 上，先调用 `ioe_init()`，再读取 `AM_TIMER_CONFIG` 和 `AM_TIMER_UPTIME`。程序等待至少 1,000 微秒，最多读取 4,096 次。正常时输出 `AM uptime advanced 1 ms` 并以 0 退出。初始化失败或计时器缺失返回 1，达到轮询上限返回 2。读数异常时由 AM 运行时记录 SDK 错误码并停止。

在 SDK 源码根目录创建独立工程并运行模型。模型需要 Unicorn 和 SDK Python 依赖。

```sh
mkdir -p testdir
python3 tools/ecos.py --sdk "$PWD" project create am-uptime --board t2-pico --path testdir
python3 tools/ecos.py --sdk "$PWD" build --project testdir/am-uptime
python3 environments/abstract-machine/tests/rv32.py am-uptime testdir/am-uptime
```

模型给 CLINT 注入计数，检查跨回绕、正常前进和停走时的程序行为。板上验证需单独记录时钟配置、镜像摘要和串口输出。串口行只表明采样差值达到门限，计时精度要用独立时基测量。
