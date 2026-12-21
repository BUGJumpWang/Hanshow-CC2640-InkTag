# 来源与许可记录

新增 firmware/ 适配代码按 AGPL-3.0-only 提供，完整许可证在 LICENSE；其中 page_font.inc 的字体派生位图保持 OFL-1.1，clock_partial.inc 的历史参考与 MIT 声明继续保留，v0.1.7 起的擦写时序取自固定黄金黑白 ROM，v0.1.8 延长末段擦除，v0.1.9 在此基础上配对延长擦除行时序，v0.1.10 保持该波形，仅增加自行编写的一像素擦除边带逻辑；不能被该总述改为 AGPL。这不改变用户黄金镜像、TI 代码及其他上游文件原有的权利与许可。

- **Ink-Tag**：https://github.com/solar2ain/ink-tag 。研究和测试引用 upstream/ink-tag/ 内原始协议与 TypeScript，原 LICENSE 已保留。26 个客户端方法仅在本地测试中原样提取，界面存储与外设为测试替身；未修改在线 WebUI。
- **ihopebleepd**：https://github.com/ihopenot/ihopebleepd 。基线是用户提供的黄金 HEX；参考提交为 9b1e5c8e4f2fa1b6761d3ff0c8f7907e7eb5a2be。本机参考 checkout 已含 BUG-Tags 修改。upstream/ihope/dithering.js 从该 checkout 原样复制，只用于排列比较；哈希在快照清单。该 checkout 根目录未找到独立 LICENSE，未替原作者新增许可声明。
- **TI ARM CGT 18.12.2.LTS**：构建扩展，链接 rtsv7M3_T_le_eabi.lib 的 memcpy_t2.asm.obj 与 memset_t2.asm.obj。安装包 ARM RTS manifest、逐文件 SPDX 信息复制到 licenses/，保留原版权和许可记录。黄金中的 BLE/RTOS/驱动保持原来源。
- **SoloKeys Solo 2 FM11NC08S 驱动**：https://github.com/solokeys/solo2 ，参考提交 94db473776071e6027588c2b9b42596f167de7d7 的 components/fm11nc08/src/chip.rs。用于核对 SPI mode、寄存器/FIFO/EEPROM 命令和 9 字节 UID/BCC 布局。另参考提交 45311f0b6761187d409ea3e7ea34f896810eb156 的 runners/lpc55/board/src/nfc.rs，确认持续 VCC 下应屏蔽 Active/RxStart、等 RxDone 后再访问接触侧的约束。本适配独立实现 Type 4/NDEF 与命令处理，没有导入其电源配置或智能卡应用。参考源码、SOURCE 记录及对应 Apache-2.0 许可证保存在 upstream/solokeys-fm11nc08/，文件哈希纳入 SNAPSHOT.json。
- **CanoKeys NFC 协议实现**：https://github.com/canokeys/canokey-core ，参考提交 8b1681468ec29fd90990efa4b37f61699e83699a 的 interfaces/NFC/nfc.c，用于核对 32 字节 FIFO、I/R-block 分块、重传与块序号。本项目为独立、限长的 NDEF-only 实现，没有移植其 APDU 智能卡应用。原参考源码、SOURCE.json 和 Apache-2.0 LICENSE 保存在 upstream/canokeys-nfc/。
- **Fusion Pixel Font**：https://github.com/TakWolf/fusion-pixel-font ，使用 2026.11.10 发布的 10px monospaced 简体中文 WOFF2，派生名称为 InkTag native page bitmap subset。page_font.inc 保持 SIL OFL-1.1。原 WOFF2、OFL、其继承字体的 LICENSES 及 SHA-256/SOURCE.json 保存在 upstream/page-font/。没有沿用原字体保留名称发布新的可安装字体。ASCII 5×7 笔画仍为本适配原有代码数据，独立标注 AGPL。
- **TI SimpleLink CC2640R2 SDK 5.30.01.11 BATMON**：寄存器格式、供电补偿和有符号温度公式参考 driverlib/aon_batmon.c/.h 与 inc/hw_aon_batmon.h。原 BSD 风格版权/许可文本随未修改参考文件保留于 upstream/ti-batmon/，不覆盖 TI 原授权。
- **农历日期事实**：tools/generate_lunar_table.mjs 用 Node.js 22.20.0 / ICU 77.1 的标准 Intl Chinese calendar 生成月大小与闰月数据，没有复制第三方转换实现。独立对照取香港天文台 2025/2026/2028/2033 年公历与农历表的日期事实，逐表来源 URL 保存在 upstream/calendar/hko-reference-dates.json。数据生成来源和环境在 lunar-years.json。
- **Pillow、fonttools、brotli**：仅重新生成字体时使用，版本在 tools/page-assets-requirements.txt；不进入固件或日常验证依赖，源码字体与 OFL 足够复核派生字形。
- **Waveshare 70 字节实验差分表**：固定参考 eleree/depg0213rh 提交 4c6d36233751df2ace820333996b713e27e543fa 的 01.software/epd2in13/User/e-Paper/EPD_2in13_V2.c；文件内署名 Waveshare team，并含 MIT 许可文本。历史 v0.1.6 使用其中 EPD_2IN13_V2_lut_partial_update 的前 70 字节，用户报告可以差分更新但有残影和红色新笔画。v0.1.7 不再发送该短表，改从固定黄金镜像 0x1459C 读取黑白 LUT，保留擦写相位与 TP/RP，并屏蔽不变像素的源输出行；这仍未证明电气无驱动或红色保持。编排为本项目独立适配，未移植参考板的 250 行、0x37、其他 VCOM 或 ping-pong 配置。完整历史参考文件、原许可头、来源/哈希和 clock_partial.inc 的许可声明继续保留于包内；黄金镜像的原有权利不变。
- **SSD1619A Rev 0.10 数据手册**：Solomon Systech 编制，仅用第 6.6/6.7 节检查 70 字节 LUT 的相位/源电压码。来源和获取限制见 upstream/clock-waveform/SOURCE.json。它不是本板控制器型号的实读证明；没有复制第三方实现，也未在发布包中分发 PDF。
- **Capstone、pyelftools、Unicorn**：仅用于本地检查，版本在 tools/requirements.txt，不进入设备固件；原包元数据保留在 tools/deps/。

release/ 是指定黄金镜像的兼容构建与回退文件，附源码、地址和输入哈希记录。
