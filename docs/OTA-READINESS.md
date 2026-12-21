# CC2640R2F / Ink-Tag OTA 核查

> 历史说明：本文容量数字记录 v0.1.5。v0.1.6 增加时钟局刷实验后仍未实现 OTA；当前容量以重新运行脚本生成、绑定当前 HEX SHA 的报告为准，不沿用旧版 7,653 字节余量。

结论：CC2640R2F 可以开发无线升级，但当前 v0.1.5 没有实现 OTA。要在这份固定 ihope 底层的兼容固件上加入可恢复的 OTA，需要独立验证常驻升级路径、Flash 擦写及网页适配；不能通过设置 OTA 能力位直接完成。本次没有修改任何 firmware/ 文件、HEX、ZIP、CCFG 或设备。

## 可复现证据

~~~powershell
python tools/audit_ota_readiness.py --report build/ota-research/current-readiness.json
~~~

这个工具只读本地镜像和源码，仅按明确参数输出本地 JSON。PASS_READ_ONLY_ASSESSMENT 表示核查脚本完成，不表示 OTA 实现或实机测试通过。

当前核查对象：

- v0.1.5 HEX：1c5d267b557f92f3fba1b98c1087cfcff1c29ee2c14a10dc7d6aad186862b537。
- MCU Flash 128 KiB；擦除页 4 KiB。
- 黄金预留扩展区：0x17000–0x1CFFF，共 24,576 字节。
- 当前扩展 16,923 字节，结束地址不含 0x1B21B；剩余尾部 7,653 字节，完整未用页只有 0x1C000 一页。
- 同等当前扩展按页暂存需要 5 页，即 20,480 字节；现有尾部不能容纳第二份。
- 0x1D000 为工厂页、0x1E000 为运行 SNV，均不能作为免费升级暂存空间。
- 0x1F000–0x1FFFF 包含原黄金真实代码和 CCFG，不能直接覆盖为标准 TI BIM。

尾部不能容纳第二份，只能排除“直接在现有尾部增加等大双槽”这一做法；不能据此证明 CC2640 所有架构都不能 OTA。分块原地更新、压缩/差分和常驻恢复也需要各自的可恢复性证明，当前未实现。

## 1. 原版 WebUI 的升级入口

本地固定快照的 client.ts 按 OTA_RECOVERY 能力位和板卡注册表选择升级类型，未知板卡的现有回退值为 goodix。这不构成 CC2640 支持。

另外取得上游 main 的 webui/src/types.ts 和 webui/src/protocol/ota.ts：OTA 类型列出 nordic、goodix、onmicro、dialog、telink，未提供 TI CC2640 类型；ota.ts 按对应驱动解析固件包，并做目标系列等检查。研究副本及 SHA 在 build/ota-research/ 下，仅用于核查，未更改当前验证快照。

- https://github.com/solar2ain/ink-tag/blob/main/webui/src/types.ts
- https://github.com/solar2ain/ink-tag/blob/main/webui/src/protocol/ota.ts
- 固定客户端：upstream/ink-tag/webui/src/protocol/client.ts。
- 固定板卡表：upstream/ink-tag/webui/src/protocol/boards.ts。

上游 main 不等于已部署网站的完整内容承诺；本次没有验证每一个线上部署资产，也没有声称将来的上游不会支持 TI。现有已核查的支持路径不能通过固件一个能力位变成原生 CC2640 OTA。

接入选择：

| 入口 | 需要做的工作 | 限制 |
|---|---|---|
| 独立本地 OTA 助手 | 本项目维护 CC2640 升级协议、包格式和 Web Bluetooth 助手 | 日常控制仍可用原 Ink-Tag，OTA 需打开专用页面 |
| 自建 Ink-Tag 网页分支 | 新增 TI 类型、板卡/包校验、驱动及升级后核验 | 维护自己部署的网页，原版网址不会因此自动变化 |
| 原版在线 Ink-Tag | 将新类型、驱动、包规范等纳入上游并由其部署 | 本地发布固件不能保证上游接受和上线 |

不把 CC2640 改报成 Nordic/Goodix 等平台以绕过目标校验。

## 2. 启动和恢复

当前黄金启动向量：SP=0x20004400，Reset=0x16945。CCFG：

| 字段 | 当前值 |
|---|---|
| IMAGE_VALID_CONF（0x1FFEC） | 0x00000000 |
| BL_CONFIG（0x1FFD8） | 0x00FFFFFF |
| ERASE_CONF（0x1FFDC） | 0xFFFFFEFE |
| CCFG_PROT_31_0（0x1FFF0） | 0xDFFFFFFF |

原厂备份的 IMAGE_VALID_CONF 为 0x1E000，与当前镜像不同。早期资料关于原厂 BIM 的线索不能直接套用到现在的 ihope 兼容镜像；原厂 BIM 是否接受某种自定义 OTA 包仍未证明。

当前九处挂钩的目标全部位于可更新扩展区。如果直接擦掉扩展，下次启动的地址设置、服务注册及 EPD 事件等挂钩仍会指向被擦除/不完整代码。现有镜像没有与该扩展独立的恢复路径。

因此，首次启用可恢复 OTA 的版本仍应通过有线烧录安装常驻升级部分和固定入口。将来哪些区可无线升级，须由该首次布局明确限定；常驻升级器自身和固定 BLE 底座不自动包含在“可升级”范围内。

## 3. Flash 写入不能照搬传图

TI cc26x0r2 flash.h 说明：Flash 编程/擦除期间不能执行 Flash 内代码，相关 Flash ISR 必须禁用；编程输入不能直接指向 Flash，并须正确处理 VIMS 缓存/line buffer。OTA 因而还要核实原 BLE 调度和 ROM 写入流程，不能用屏幕传图的分块 ACK 代替真正 Flash 写入、读回和启动校验。

参考本机：

- E:/ti/simplelink_cc2640r2_sdk_5_30_01_11/source/ti/devices/cc26x0r2/driverlib/flash.h。
- 对应芯片官方 API 文档：https://software-dl.ti.com/simplelink/esd/simplelink_cc2640r2_sdk/4.30.00.08/exports/docs/driverlib_cc13xx_cc26xx/cc26x0r2/driverlib/group__flash__api.html。

未来实现需明确定义目标白名单、页对齐、包与固定底座匹配、内容完整性、发布授权/签名策略、掉电状态、错误包拒绝、重试和恢复后的身份核验。CRC 本身只能校验完整性，不能当作发布者认证。低电压下是否允许写入还需符合芯片规格和实际供电路径。

## 4. TI OAD 的参考价值与边界

TI 的 BLE-Stack 3.x 片内 OAD 分离布局包含 BIM、常驻升级应用、BLE 栈与用户应用；用户应用需足够小，升级时由常驻应用工作。说明“不加外部 Flash”并非原则上不可能，但必须符合相应内存/启动布局，不能把标准工程直接与固定黄金镜像拼接。

- https://software-dl.ti.com/simplelink/esd/simplelink_cc2640r2_sdk/5.30.00.03/exports/docs/blestack/ble_user_guide/html/oad-secure/flash-layout-on-chip-split-image.html

TI 的片外 OAD 则需要可容纳镜像和元数据的 SPI Flash，以及 BIM 所需空间。其标准例子的末 1–2 页 BIM 布局与本项目 SNV/高地址代码冲突，不能直接使用。

- https://software-dl.ti.com/simplelink/esd/simplelink_cc2640r2_sdk/5.30.00.03/exports/docs/blestack/ble_user_guide/html/oad-secure/flash-layout-off-chip.html
- 本机 blestack/common/cc26xx/ccs/cc26xx_bim_r2.cmd 将 BIM 从 0x1E000 起放置，需独立重规划。

没有把不同年代/不同无线协议 OAD 文档中的 17 页、60 KiB 等限制混用为这份黄金镜像的已验证预算。

## 5. 板上外部 Flash 仍未知

没有连接实物进行 JEDEC ID、容量或接线探测。当前已知 FM11NC08S 是 NFC 芯片，其 EEPROM 不能据此当成足够容纳固件的 SPI Flash。

独立 Stellar 参考工程的 Board.md 沿用了 LaunchPad 内容；CC2640R2_STELLAR_M3_fxns.c 的外部 Flash 唤醒/休眠主体均被注释，部分 NVS 亦被注释。因此参考文件名和宏不是用户这块板已装 Flash 的证据。参考照片属于该独立项目，也不能证明用户相同版号或器件。

如果已确认有独立 Flash，还需型号、容量、供电、CS/SCLK/MOSI/MISO 连接及其与现有 EPD/NFC 的冲突关系。在这些事实确认之前，不猜 GPIO、不发写使能或擦除命令。

## 可继续的实施范围

优先评估“固定黄金 BLE 底座 + 常驻恢复服务 + 可更新 Ink-Tag 扩展 + 独立升级页”。它可能避免整片镜像暂存，但必须先证明常驻代码/元数据放得下、所有挂钩在扩展无效时安全、Flash 操作不破坏 BLE，以及每个断电点都能重新连接恢复。当前只有一页完整余量，是否能完成尚未验证。

这种方案即使成功，也只是固定底座上特定扩展/ABI 的升级；不能承诺无线更换 BLE 栈、原底层、CCFG 或任意现有 HEX。若需要更大范围升级，则另行确认外部存储或重构片内 OAD 架构。

实施前需要明确两个事实/选择：是否接受专用升级页（或必须原版在线入口），以及板上独立 SPI Flash 的情况。当前研究没有生成新的候选固件，也没有改变已交付 v0.1.5 发布包。
