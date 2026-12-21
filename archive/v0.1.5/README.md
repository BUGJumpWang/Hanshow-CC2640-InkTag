# Stellar-M3N@ E31A / CC2640R2F → Ink-Tag

> 本公共仓库保留此版本源码，但不分发其旧 HEX/BIN、构建目录、ZIP 或校验清单。文中下载路径及 SHA 仅作历史记录；详情见 [archive/README.md](../README.md)。

当前交付 **v0.1.5 候选版**：为汉朔 Stellar-M3N@ E31A、2.13 寸 104×212 价签增加供电电压、MCU 温度，以及按参考图绘制的默认时钟和月历。连接原版 https://solar2ain.github.io/ink-tag/ ，无需修改在线网页。固件与预览来自本地构建及指令模拟，仍需实际刷写验收。

[刷写与验证](release/刷写与验证.md) · [v0.1.5 变更](docs/CHANGES-v0.1.5.md) · [时钟预览](docs/previews/clock.png) · [日历预览](docs/previews/calendar.png)

默认是时钟模式。上电保留电子纸原画面，首次经网页校时后自动显示当前时钟；断开 BLE 后继续依靠原 RTC 运行。时钟每分钟完整刷新，日历跨日换页并每小时更新传感数据。掉电或 MCU 复位后需重新校时。传图后可在网页重新选择时钟或日历，避免覆盖用户图片。

两页均有中文日期、星期、农历、设备尾号、电池图标和芯片温度。电压来自 CC2640R2F BATMON 的 VDDS，温度来自带出厂补偿的内部传感器。电池图标按电压分档；剩余容量百分比保持未知。若 VDDS 经过稳压，图标反映稳压后的供电电压。预览中的日期、24°C、3.000 V 和 54E4 是模拟测试数据，实机内容按校时、BATMON 与本芯片地址生成。

保留 v0.1.4 的低内存连接修正：核心启动状态仍为 720 字节；996 字节 NFC 状态在显式 NFC 查询/操作时按需申请，内存不足返回 BUSY（5）。普通启动与 BLE 握手不初始化 NFC；每次 MCU 复位后，须先经 BLE NFC 查询或本地助手初始化，才能使用手机读取 NFC。历史原因及验证范围见 [v0.1.4 变更](docs/CHANGES-v0.1.4.md)。

以用户验证 BLE 正常的 ihopebleepd-2IN13-Factory-Preserved.hex 为二进制基线，通过八处 BL 和一处 B.W 扩展 Ink-Tag 服务。原 Reset、TI BLE/RTOS、RCOSC、连接参数、FFF0/FFF1、屏幕 GPIO/SPI/LUT、末页及 CCFG 保持黄金实现。没有整体重链旧 BUG-Tags 工程。原厂 CC2640Backup.bin 作为固定哈希与保护页核对输入。

| 项目 | 当前范围 |
|---|---|
| Ink-Tag | 版本 0.1.5.1；HELLO、能力、身份、状态、校时、屏幕配置 |
| 图片 | 黑白、黑白红直接传图；每平面 2,756 字节；顺序、CRC32、重复块/提交、取消和超时 |
| 原生页面 | 默认大数字时钟；周末红色、当天高亮的月历；中文星期/农历；设备信息和清屏 |
| 电压与温度 | BATMON VDDS 毫伏值和带出厂补偿的 MCU 温度；原网页 GET_STATUS 可读取 |
| RGB | 共阳极，红 DIO1、绿 DIO14、蓝 DIO0；颜色/扫描/定位与刷新提示策略 |
| NFC | FM11NC08S 真 UID、Type 4/ISO-DEP、192 字节 RAM NDEF、IRQ 与 8 个 IKNC1 命令；首次有效 NDEF 写入才配置三页 RF EEPROM |
| 持久化 | 时间基准、模式、屏幕设置、NDEF、序号仅在 RAM；图片只写屏幕 RAM |
| 其他 | 图槽、OTA、Find 网络、按键、改名、压缩上传、完整中文字体库、部分刷新和电池容量模型尚未实现 |

默认 profile 为 controller 0x20、recipe 0、104×212、黑白红、transform 11，逻辑画布 212×104。0x20 是网页屏幕注册表的兼容别名，实际屏幕继续使用原 ihope 驱动。NFC 就绪时，原屏幕等待分片处理 IRQ；原生绘制每八列额外让出约 1 ms，不增加整屏 framebuffer 或新任务/栈。完整刷新时长、颜色、功耗及实际 BLE/RF 互通仍需实测。

名称 InkTag_XXXX 取本芯片 TI 出厂 BLE 地址尾四位，原网页默认“仅显示 InkTag”可保留。请重新读取屏幕设置，避免回写旧 transform 3。身份响应需要 ATT MTU 至少 60；完整 192 字节 NDEF 需要 ATT MTU 至少 201。

候选和回退 HEX 都排除工厂页 0x1D000 与 SNV 页 0x1E000。刷写前保存同设备完整 128 KiB BIN，并按镜像覆盖扇区擦写；HEX 空洞不能阻止烧录器整片擦除。外接 NFC RF EEPROM 独立保留，刷回 MCU HEX 不会还原它；首次 NDEF 写入前用 [NFC 配置助手](tools/nfc-config-backup.html) 保存同 UID JSON。

## 文件与重建

- firmware/：C、Thumb 挂钩、链接脚本、只读字形与农历表。
- tools/build.py、validate.py、package_release.py：构建、完整离线验证与带校验包。
- tools/verify_readback.py：检查刷后完整 BIN、原 CCFG、工厂页和 SNV 差异。
- tools/render_native_preview.py：从候选 ARM 指令输出生成两页 PNG，无需 Pillow。
- tests/native_pages.py：BATMON 编码、时间变化、3,267 处公历边界、1,390 条天文台农历日期、颜色/方向、栈和协作让出检查。
- upstream/：原协议、参考源码、字体和日期数据；SNAPSHOT.json 固定实际文件哈希。
- archive/ 与 dist/：保留历史文档、源码及发布 ZIP；当前 ZIP 只含当前候选和 ihope 回退。

~~~powershell
python -m pip install --target tools/deps -r tools/requirements.txt
python tools/build.py --compiler E:/ti/ti-cgt-arm_18.12.2.LTS
python tools/validate.py --node E:/nodejs/node.exe
python tools/package_release.py
python tools/verify_release.py
~~~

构建使用 TI ARM CGT 18.12.2.LTS，客户端验证使用 Node.js 22.18+，Python 3.9+。原始 HEX/BIN 必须匹配构建器固定 SHA-256。这里只链接扩展，入口符号不是 _c_int00 的链接警告为预期，原 Reset 未替换。

日常构建直接使用已提交的字形和农历表。重新生成字体时，按 tools/page-assets-requirements.txt 安装到 build/visual-deps，再运行 tools/generate_page_assets.py；原 WOFF2 与 OFL 保存在 upstream/page-font/。农历生成器 tools/generate_lunar_table.mjs 的固定数据环境为 Node.js 22.20.0 / ICU 77.1，覆盖农历 1969–2106 年。tools/fetch_calendar_reference.py 可重新获取天文台对照事实，网络更新需重新审计。

新增适配代码为 AGPL-3.0-only；page_font.inc 中的字体派生位图保持 OFL-1.1。TI、原黄金镜像及其他上游的原有许可见 [THIRD-PARTY.md](THIRD-PARTY.md)。
