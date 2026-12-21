# Stellar-M3N@ E31A / CC2640R2F → Ink-Tag

> 本公共仓库保留此版本源码，但不分发其旧 HEX/BIN、构建目录、ZIP 或校验清单。文中下载路径及 SHA 仅作历史记录；详情见 [archive/README.md](../README.md)。

已生成用于汉朔 Stellar-M3N@ E31A 2.13 寸、104×212 面板的 Ink-Tag 协议兼容候选固件。目标是连接原版 https://solar2ain.github.io/ink-tag/ ，网页无需改代码。**当前为离线验证通过的候选版，尚未烧入实机；真实 BLE、屏幕显示和耗电仍待验收。**

刷写文件及步骤见 [release/刷写与验证.md](release/刷写与验证.md)。

实现以用户已验证 BLE 正常的 `ihopebleepd-2IN13-Factory-Preserved.hex` 为二进制基线。保留其启动、TI BLE 栈、RCOSC 配置、广播名、连接参数和 FFF0/FFF1 服务；添加 Ink-Tag 的 128 位 GATT 服务及协议适配。原厂 `CC2640Backup.bin` 用作哈希与保护区域核对输入。这里没有使用旧 BUG-Tags BLE 工程重新链接整个系统。

| 项目 | 当前范围 |
|---|---|
| Ink-Tag 连接 | 版本 0x10、release-v1 请求标记、HELLO、能力与身份读取 |
| 图片 | 黑白、黑白红直接传图；每平面 2,756 字节；偏移、CRC32、提交与完成事件 |
| 页面 | 简化 ASCII 设备信息、日历、分钟时钟、清屏 |
| 原 ihope 网页 | FFF0/FFF1 命令路径保留 |
| 持久设置与图槽 | 未实现；屏幕配置和校时保存在 RAM |
| 其他 Ink-Tag 扩展 | OTA、Find、NFC、按键配置、温度/电压遥测、原生二维码、资源包、压缩上传未声明支持 |

默认屏幕 profile 为 controller `0x20`、recipe `0`、104×212、黑白红、transform `3`；逻辑画布为 212×104。`0x20` 是为满足当前网页屏幕规则使用的兼容标识（网页显示 SSD1619），不代表重新认定面板芯片。物理 GPIO、SPI、LUT、BUSY 等待和断电继续运行原 ihope 驱动。修改为其他控制器或尺寸会被固件拒绝。

广播名仍是 `Ihopeseral_uarttrans`。网页的设备菜单默认勾选“仅显示 InkTag”，连接前需取消勾选；见刷写说明。

## 文件

- `firmware/`：适配层 C、Thumb 挂钩和链接脚本。
- `tools/build.py`：校验原始输入、使用 TI ARM 编译器构建扩展、生成保留页 HEX 与审计记录。
- `tools/validate.py`：运行离线验证。
- `tools/verify_readback.py`：只读检查烧录器导出的完整 128 KiB BIN。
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
