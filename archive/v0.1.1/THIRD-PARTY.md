# 来源与许可记录

新增 firmware/ 适配代码按 AGPL-3.0-only 提供，完整许可证在 LICENSE。这不改变用户黄金镜像、TI 代码及其他上游文件原有的权利与许可。

- **Ink-Tag**：https://github.com/solar2ain/ink-tag 。研究和测试引用 upstream/ink-tag/ 内原始协议与 TypeScript，原 LICENSE 已保留。25 个客户端方法仅在本地测试中原样提取，界面存储与外设为测试替身；未修改在线 WebUI。
- **ihopebleepd**：https://github.com/ihopenot/ihopebleepd 。基线是用户提供的黄金 HEX；参考提交为 9b1e5c8e4f2fa1b6761d3ff0c8f7907e7eb5a2be。本机参考 checkout 已含 BUG-Tags 修改。upstream/ihope/dithering.js 从该 checkout 原样复制，只用于排列比较；哈希在快照清单。该 checkout 根目录未找到独立 LICENSE，未替原作者新增许可声明。
- **TI ARM CGT 18.12.2.LTS**：构建扩展，链接 rtsv7M3_T_le_eabi.lib 的 memcpy_t2.asm.obj 与 memset_t2.asm.obj。安装包 ARM RTS manifest、逐文件 SPDX 信息复制到 licenses/，保留原版权和许可记录。黄金中的 BLE/RTOS/驱动保持原来源。
- **Capstone、pyelftools、Unicorn**：仅用于本地检查，版本在 tools/requirements.txt，不进入设备固件；原包元数据保留在 tools/deps/。

release/ 是指定黄金镜像的兼容构建与回退文件，附源码、地址和输入哈希记录。
