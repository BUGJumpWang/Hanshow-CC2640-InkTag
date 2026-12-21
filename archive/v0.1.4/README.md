# Stellar-M3N@ E31A / CC2640R2F → Ink-Tag

> 本公共仓库保留此版本源码，但不分发其旧 HEX/BIN、构建目录、ZIP 或校验清单。文中下载路径及 SHA 仅作历史记录；详情见 [archive/README.md](../README.md)。

已生成用于汉朔 Stellar-M3N@ E31A 2.13 寸、104×212 面板的 Ink-Tag 协议兼容候选固件。目标是连接原版 https://solar2ain.github.io/ink-tag/ ，网页无需改代码。**当前 v0.1.4 为 WebUI 连接回归修正候选版，九份离线报告通过，尚待实机复测。用户反馈 v0.1.2 普通功能正常、v0.1.3 在读取 InkTag 服务阶段超时；本版将启动状态从 1,720 字节降至 720 字节，NFC 缓冲区改为显式 NFC 请求时按需申请，内存不足返回 BUSY。保留 Type 4/NDEF、IRQ 和触碰命令，但每次 MCU 上电后须先经 BLE 查询/初始化 NFC 才能使用手机读取。自定义 NDEF 与序号仍仅在 RAM。**

刷写文件及步骤见 [release/刷写与验证.md](release/刷写与验证.md)。

实现以用户已验证 BLE 正常的 `ihopebleepd-2IN13-Factory-Preserved.hex` 为二进制基线。保留其启动、TI BLE 栈、RCOSC 配置、连接参数和 FFF0/FFF1 服务；添加 Ink-Tag 的 128 位 GATT 服务及协议适配。v0.1.1 改用每颗芯片的 TI 出厂 BLE 地址，并自动命名为 `InkTag_XXXX`。原厂 `CC2640Backup.bin` 用作哈希与保护区域核对输入。这里没有使用旧 BUG-Tags BLE 工程重新链接整个系统。

| 项目 | 当前范围 |
|---|---|
| Ink-Tag 连接 | 版本 0x10、release-v1 请求标记、HELLO、能力与身份读取 |
| 图片 | 黑白、黑白红直接传图；每平面 2,756 字节；偏移、CRC32、提交与完成事件 |
| 页面 | 简化 ASCII 设备信息、日历、分钟时钟、清屏 |
| 原 ihope 网页 | FFF0/FFF1 命令路径保留 |
| 持久设置与图槽 | 未实现；屏幕配置和校时保存在 RAM |
| RGB LED | 共阳极：红 DIO1、绿 DIO14、蓝 DIO0（按用户实测颜色修正）；支持颜色测试、RGB 扫描、30 秒定位闪烁、刷新提示开关 |
| NFC | FM11NC08S SPI mode 1；真实 7 字节 UID、Type 4 文件与 ISO-DEP 分块、192 字节 RAM NDEF 读写、IRQ_N 事件、8 个 IKNC1 命令。首次写入 NDEF 才配置 RF 页；不声明无电池被动工作、场检测或关机唤醒 |
| 其他 Ink-Tag 扩展 | OTA、Find 网络、按键配置、温度/电压遥测、原生二维码、资源包、压缩上传未声明支持 |

默认屏幕 profile 为 controller `0x20`、recipe `0`、104×212、黑白红、transform `11`（修正实机左右镜像）；逻辑画布为 212×104。`0x20` 是为满足当前网页屏幕规则使用的兼容标识（网页显示 SSD1619），不代表重新认定面板芯片。面板 GPIO、SPI、LUT、BUSY 判定和休眠继续使用原 ihope 驱动；NFC 就绪时将原屏幕毫秒等待拆为不超过 10 ms 的 Task_sleep 片段，以处理到来的 NFC IRQ。修改为其他控制器或尺寸会被固件拒绝。

名称为 `InkTag_` + BLE 地址最后四个十六进制字符，例如地址 `A4:DA:32:E8:54:E4` 会得到 `InkTag_54E4`（仅为测试示例，不是固件写死地址）。原网页“仅显示 InkTag”识别此下划线前缀，默认筛选可保留。请重新选择设备并读取新屏幕设置，不要回写旧版 transform `3`。

v0.1.4 文件：`release/InkTag-CC2640-StellarM3N-v0.1.4-candidate.hex`；连接回归证据、NFC 启动变化与验收步骤见 [docs/CHANGES-v0.1.4.md](docs/CHANGES-v0.1.4.md)。Type 4 功能背景仍见 [docs/CHANGES-v0.1.3.md](docs/CHANGES-v0.1.3.md)。旧版文档与报告保留在 `archive/`，旧 ZIP 保留在 `dist/`。首次写入 NDEF 前，请用 [tools/nfc-config-backup.html](tools/nfc-config-backup.html) 保存原 RF 配置；该页同时提供默认网页 NDEF 初始化和同 UID 的 RF 恢复功能，在线 Ink-Tag 网页无需修改。

## 文件

- `firmware/`：适配层 C、Thumb 挂钩和链接脚本。
- `tools/build.py`：校验原始输入、使用 TI ARM 编译器构建扩展、生成保留页 HEX 与审计记录。
- `tools/validate.py`：运行离线验证。
- `tools/verify_readback.py`：只读检查烧录器导出的完整 128 KiB BIN。
- `tools/nfc-config-backup.html`：离线运行的 Web Bluetooth RF 备份/恢复与默认 NDEF 初始化助手，不上传数据。
- `tests/`：编译后指令模拟、原网页方法联调和镜像审计。
- `upstream/`：研究与验证用上游源码快照；[SNAPSHOT.json](upstream/SNAPSHOT.json) 记录实际文件哈希。
- `docs/IMPLEMENTATION.md`：地址、ABI、资源使用与验证边界。
- `release/`：候选固件、ihope 回退镜像及测试报告。

## 本机重建

```powershell
python -m pip install --target tools/deps -r tools/requirements.txt
python tools/build.py --compiler E:/ti/ti-cgt-arm_18.12.2.LTS
python tools/validate.py --node E:/nodejs/node.exe
```

构建需要 TI ARM CGT 18.12.2.LTS；联调需要 Node.js 22.18+ 的 TypeScript 类型擦除支持和 Python 3.9+。两个原始输入必须与脚本内的 SHA-256 完全匹配。修改其他版本的 ihope HEX 前必须重新确认 ABI 和地址，不能沿用本项目的固定地址挂钩。链接器提示入口不是 `_c_int00` 是预期的：这里只链接由原程序调用的扩展，原 Reset 向量保持原样。

新增适配源码采用 AGPL-3.0-only；上游及 TI 代码的来源和许可边界见 [THIRD-PARTY.md](THIRD-PARTY.md)。
