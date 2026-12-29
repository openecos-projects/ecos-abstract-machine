# T2-Pico AM 像素与输入实验

在包含配套 AM 子模块的 SDK 源码根目录执行。`testdir/am-pixels` 应尚不存在。

```sh
mkdir -p testdir
python3 tools/ecos.py --sdk "$PWD" am run am-pixels --board t2-pico --path testdir
```

本命令只运行模型，核对三个 128×128 RGB565 完整画面、两处裁剪、USER、串口输入和 SSI 超时退出。生成的默认 Flash XIP 固件启用 SDRAM，初始化时占用 Timer0 延时，运行期间独占 SSI。不能同时访问该总线的测试 Flash。板上实际显示效果、按键抖动和刷新速率待测。

获准加载前按板卡修订核对电平、共地和接线。ST7735 用 QSPI0 CS0，DC 为 GPIOA0，RST 为 GPIOA1，128×128，偏移 2/3。USER 为 GPIOB6，低有效。终端为 UART0 115200 8N1，发送单字节 ASCII，关闭本地回显与自动换行。

正常画面左上红色、右下蓝色、中间绿色。用 `8`、`2`、`4`、`6` 移动，每次四个像素，USER 按下切换绿色与黄色，Esc 停止并输出 `AM pixels stopped`。记录每次输入、串口原文和屏幕照片。初始化失败或显示写入失败时检查 `ecos_am_exit_code`。复位前不复用外部堆保留区。
