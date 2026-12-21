# v0.1.2：RGB 颜色修正与 FM11NC08S 只读接入

当前候选：release/InkTag-CC2640-StellarM3N-v0.1.2-candidate.hex。已编译并通过七份离线报告，尚未实机验收。v0.1.1 原包仍保存在 dist/；当时的文档与报告另存 archive/v0.1.1/。

## RGB 修正

用户实测旧版“红测试亮蓝、绿测试亮红、蓝测试亮绿”，因此旧通道对应关系整体轮换，得到：

| 逻辑颜色 | CC2640 DIO | CC2640 物理脚 | 电平 |
|---|---|---|---|
| 红 | DIO1 | PIN6 | 低电平亮 |
| 绿 | DIO14 | PIN20 | 低电平亮 |
| 蓝 | DIO0 | PIN5 | 低电平亮 |

保留共阳极、逻辑 mask R=1/G=2/B=4；颜色测试、RGB 扫描、定位、正常刷新提示全部通过同一映射。正常刷新与定位现应使用 DIO0 蓝灯；off/critical 策略和自动熄灭逻辑不变。物理脚编号沿用此前用户给定的 DIO/封装对应表，不是新测量结果。

## 已确认的 NFC 连线

芯片由用户确认是 FM11NC08S，接线如下：

| FM11NC08S 引脚 | 信号 | CC2640 |
|---|---|---|
| PIN10 | IRQ_N | DIO13 |
| PIN9 | MISO | DIO16 |
| PIN8 | MOSI | DIO5 |
| PIN7 | SCLK | DIO6 |
| PIN6 | SSN | DIO4 |

这些信息足够实现接触侧 SPI 读取。SPI mode 1、MSB first；使用独立 PIN handle，不改变原屏幕 SPI 和 PIN 表。NFC 引脚只在收到查询时配置，不在启动或后台周期扫描。前提是 NFC 接触侧已正确供电且与 CC2640 电平兼容；若 VCC 由未确认的开关或 GPIO 控制，驱动不会猜测使能该引脚。

## 本版实际实现

- 原网页 GET_NFC_CAPABILITIES（0x28）与 GET_NFC_STATUS（0x29）现在执行只读总线探测，不再仅凭型号报告存在。
- EEPROM 0x000 起 9 字节读取两次，要求完全一致、非全零/全 FF，且通过 ISO14443-A 两级 BCC；去掉两个 BCC 后返回该 NFC 芯片真实的 7 字节 UID。BLE 地址不参与 UID 生成。
- 成功时能力 PRESENT|UID=0x09、maxUidBytes=7；失败时 PRESENT=0、UID 长度=0，并清除先前 UID。响应中的 present=0 表示本次读取未验证成功，不能据此断言硬件没有焊接。
- IRQ_N 低只报告诊断位 LOW_SAMPLED=0x04。它不是射频场确认，也不证明触碰/中断处理已经实现。
- 只发送 EEPROM/寄存器读取命令，不发送解锁、写入、FIFO 操作，不改变 EEPROM 内容、UID、ATQA/SAK/ATS、RF 模式或能量采集参数。

网页完整日志成功时将出现 nfc:status present=1 uid=<14位十六进制UID> flags=0x9。05112233445566 仅是离线模拟器的测试值，没有写死进固件。

## 尚未完成及需要补充的信息

FM11NC08S 是 NFC 通道芯片；标准 Type4 Tag/NDEF 需要外部 MCU 参与协议处理。当前仅完成 SPI/UID 只读部分，**没有实现 NDEF 读写、ISO14443-4 FIFO/分块/APDU、触碰命令、场检测或低功耗唤醒，也没有修复或验证手机 NFC 识别**。网页 NDEF 操作仍明确返回 UNSUPPORTED。

继续做完整方案还需确认：

1. PIN1 VCC 接在哪里，正常工作电压多少，是否常供电；若有电源开关/使能，其接线和有效电平是什么。
2. PIN2 VOUT 接在哪里，是否连接到 CC2640 电源、GPIO、唤醒或其他负载；能量采集参数必须结合板上接线决定。
3. 现有 RF 配置和标签内容应先保存/读取：ATQA、SAK、ATS、NFC_CFG 及用户 EEPROM 的使用情况。若有厂家完整编程手册或相关资料，可用于核对模式配置与中断副作用。不能直接把其他开发板的初始化参数覆盖进本价签。

若手机能识别，补充 NFC Tools/TagInfo 的“技术信息”（标签技术、ATQA/SAK/ATS、UID）可交叉确认；若完全无法识别，说明实际现象即可，不把手机成功读取作为必要前提。

## 验证与刷写

七份报告与当前 HEX SHA-256 绑定。实际网页 25 个方法/61 次请求通过，NFC 总线以 mode 1 逐位模型验证；覆盖两次不一致、两组不同合法 UID、坏 BCC、全零/全 FF、无芯片、PIN 被占用、断开后清除旧 UID与恢复，以及仅出现只读命令。

状态占堆 728 字节，单请求场景模拟高水位 992 字节；不是整机 BLE 堆余量。NFC 路径观测 EPD 栈余量 560 字节，原屏幕路径为 408 字节；真实抢占和驱动内部仍需实测。

继续排除 factory 0x1D000–0x1DFFF 和 SNV 0x1E000–0x1EFFF，保持原 CCFG 和末页。只按 HEX 覆盖扇区擦写，禁止整片擦除。具体步骤与当前哈希见 ../release/刷写与验证.md。

## 资料

- 复旦微电子 FM11NC08 官方产品页：https://www.fm-chips.com/fm11nc08-15403638655782941.html
- 原厂产品说明书镜像（引脚、电源与 Type4/MCU 关系）：https://wiki.nfc.im/attachments/7
- SoloKeys 参考提交 94db473776071e6027588c2b9b42596f167de7d7，components/fm11nc08/src/chip.rs，尤其 uid()、read_eeprom()。本地副本及许可证在 upstream/solokeys-fm11nc08/。
