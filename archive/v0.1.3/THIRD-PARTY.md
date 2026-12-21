# 来源与许可记录

新增 firmware/ 适配代码按 AGPL-3.0-only 提供，完整许可证在 LICENSE。这不改变用户黄金镜像、TI 代码及其他上游文件原有的权利与许可。

- **Ink-Tag**：https://github.com/solar2ain/ink-tag 。研究和测试引用 upstream/ink-tag/ 内原始协议与 TypeScript，原 LICENSE 已保留。26 个客户端方法仅在本地测试中原样提取，界面存储与外设为测试替身；未修改在线 WebUI。
- **ihopebleepd**：https://github.com/ihopenot/ihopebleepd 。基线是用户提供的黄金 HEX；参考提交为 9b1e5c8e4f2fa1b6761d3ff0c8f7907e7eb5a2be。本机参考 checkout 已含 BUG-Tags 修改。upstream/ihope/dithering.js 从该 checkout 原样复制，只用于排列比较；哈希在快照清单。该 checkout 根目录未找到独立 LICENSE，未替原作者新增许可声明。
- **TI ARM CGT 18.12.2.LTS**：构建扩展，链接 rtsv7M3_T_le_eabi.lib 的 memcpy_t2.asm.obj 与 memset_t2.asm.obj。安装包 ARM RTS manifest、逐文件 SPDX 信息复制到 licenses/，保留原版权和许可记录。黄金中的 BLE/RTOS/驱动保持原来源。
- **SoloKeys Solo 2 FM11NC08S 驱动**：https://github.com/solokeys/solo2 ，参考提交 94db473776071e6027588c2b9b42596f167de7d7 的 components/fm11nc08/src/chip.rs。用于核对 SPI mode、寄存器/FIFO/EEPROM 命令和 9 字节 UID/BCC 布局。另参考提交 45311f0b6761187d409ea3e7ea34f896810eb156 的 runners/lpc55/board/src/nfc.rs，确认持续 VCC 下应屏蔽 Active/RxStart、等 RxDone 后再访问接触侧的约束。本适配独立实现 Type 4/NDEF 与命令处理，没有导入其电源配置或智能卡应用。参考源码、SOURCE 记录及对应 Apache-2.0 许可证保存在 upstream/solokeys-fm11nc08/，文件哈希纳入 SNAPSHOT.json。
- **CanoKeys NFC 协议实现**：https://github.com/canokeys/canokey-core ，参考提交 8b1681468ec29fd90990efa4b37f61699e83699a 的 interfaces/NFC/nfc.c，用于核对 32 字节 FIFO、I/R-block 分块、重传与块序号。本项目为独立、限长的 NDEF-only 实现，没有移植其 APDU 智能卡应用。原参考源码、SOURCE.json 和 Apache-2.0 LICENSE 保存在 upstream/canokeys-nfc/。
- **Capstone、pyelftools、Unicorn**：仅用于本地检查，版本在 tools/requirements.txt，不进入设备固件；原包元数据保留在 tools/deps/。

release/ 是指定黄金镜像的兼容构建与回退文件，附源码、地址和输入哈希记录。
