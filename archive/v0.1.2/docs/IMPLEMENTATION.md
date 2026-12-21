# 实施记录与验证边界

本项目交付基于已知可用 ihope 二进制的 Ink-Tag 兼容候选。固件已构建并通过离线检查；没有连接烧录器写入任何设备，也没有声称实际射频、面板或功耗合格。

## 固定输入

| 输入 | SHA-256 |
|---|---|
| `ihopebleepd-2IN13-Factory-Preserved.hex` | `f3cf3ff5f23d0be98b13a03964f11f50d90af9d989d289557031b9d8389b60d1` |
| `CC2640Backup.bin` | `795d57f6ee42045283f793512ad34a38ca6b8e8e24959a8a40f866532170c4f8` |
| 黄金 CCFG `0x1FFA8–0x1FFFF` | `523d42b9277c0e7e8ca7c23ea688562c3c9ca04197a33c559f65ab11629bd81b` |

设备交接资料给出 CC2640R2F、128 KiB Flash、HS-EL5102-0、原厂 V1.9.4。本机参考 ihope checkout 已含 BUG-Tags 修改，只用于交叉理解函数。机器码地址与黄金 HEX 反汇编共同决定本适配 ABI，未用旧 BUG-Tags BLE 工程整体重新链接。

## 镜像与挂钩

扩展从 `0x17000` 链接。构建器先断言 `0x17000–0x1CFFF` 在指定黄金镜像中全是零填充，并保证扩展没有可写段、BSS 或运行时初始化表。v0.1.2 扩展尺寸与末地址（不含）以当前审计报告为准；段与源文件哈希见 `release/audit.json`。

| 原地址 | 原行为 | 兼容入口 |
|---|---|---|
| `0xACDE` | 设置固定示例 BLE 地址 | `ink_factory_bdaddr` 改用当前芯片 FCFG1 出厂地址 |
| `0xAE08` | 注册原串口服务 | `ink_register` 先调用原注册，再注册 Ink-Tag |
| `0xB026` | 发送原 FFF1 通知 | `ink_notify` 区分内部适配帧，其余走原函数 |
| `0xB840` | EPD `Event_pend` | `ink_event_pend` 增加适配事件位及必要的超时 |
| `0xB844` | 测试原 EPD 事件位 | `ink_epd_hook` 分发新命令，原事件返回原任务路径 |
| `0xBC88` | 原屏幕 PIN_open | `ink_pin_open` 保留原引脚配置，追加红 DIO1、绿 DIO14；原 DIO0 为蓝灯，初始为高电平 |
| `0xBD0C` | 屏幕初始化时 DIO0 拉低 | `ink_refresh_led` 按 LED 策略操作 RGB 通道 |
| `0xBEF4` | 屏幕休眠时 DIO0 拉高 | `ink_refresh_led` 结束刷新提示 |

八处挂钩各占 4 字节。Reset 向量、原始广播模板、TI BLE 栈、RCOSC CCFG、屏幕 LUT 及 `0x1F000–0x1FFFF` 整页保持黄金字节；运行时更新扫描响应与 GAP 名称，屏幕驱动仅重定向上述两处 LED 调用。末页有真实应用机器码，不能当作空闲区。

两份发布 HEX 都只含 `0x00000–0x1CFFF` 和 `0x1F000–0x1FFFF`。工厂页 `0x1D000` 与 SNV 页 `0x1E000` 无记录；原 CCFG erase 禁止位、工厂扇区保护位未改。HEX 排除地址不能控制烧录器的整片擦除或范围擦除行为。

## GATT 与任务 ABI

服务/命令/版本 UUID 为：

```text
62750001-d828-918d-fb46-b6c11c675aec
62750002-d828-918d-fb46-b6c11c675aec
62750003-d828-918d-fb46-b6c11c675aec
```

命令特征为 Write / Write Without Response / Notify，版本为 Read；六个 TI GATT attribute，结构大小 16、value 偏移 12。CCCD 使用原 TI 4 字节 CharCfg 布局和原助手。服务注册通过原 ICall_directAPI 到 `0x160BD`，沿用黄金注册参数，包括 key size 16。

原 BLE 应用任务继续排队并重试通知。内部帧以 F8/session 标记，传输到 GATT 前剥除；原两字节响应仍走 FFF1。重订阅增加 session，过期通知丢弃。新命令以短期堆节点进入最多四项 FIFO，再由原 EPD 任务处理并释放节点；临界区仅更新指针，保留/恢复 PRIMASK。

原 EPD 位 0（值 1）由 FFF1 独占，适配用位 1（值 2）。第一次 pend 起即等待新位，因为 EPD 优先级 2 可能早于 BLE 优先级 1 注册服务。剩余队列重新 post，周期唤醒不误执行原接收缓冲。

RAM 锚点 `0x200021D0` 是原 256 字节接收缓冲 `0x200020D4` 的末四字节。黄金 FFF1 拒绝长度 ≥252，最大写 251 字节。测试通过原回调写入最大帧后确认指针未覆盖。该空间复用仅适用于哈希匹配的黄金二进制。

适配状态占原堆 728 字节（含独立 NFC PIN state、handle 和 UID），最多四个请求节点；244 字节帧的节点分配 256 字节。没有完整 framebuffer。模拟中的 992 字节堆高水位包括原 FFF1 的 8 字节 CCCD、适配状态和单帧请求；它不是 BLE 全系统堆余量。真实堆余量、并发压力与调度仍需实测。

## 协议和屏幕

实现必要的握手、状态、校时、显示命令和直接图片 `0x10–0x14`。GET_SETTINGS 仅返回 incomplete 的四字节基础显示设置。能力掩码为 `0x8C07`，声明 TIME、SCREEN_PROFILE、DIRECT_TRANSFER、INDICATOR、TEST 和 NFC SPI 探测/UID 接口；模式声明设备信息、日历、时钟、清屏、直接图片。其余扩展返回 UNSUPPORTED。

请求接受当前 encodeReleaseRequestFlags(0) 生成的第三字节 `0x10`，也接受旧零标记；拒绝非零语义 flags。响应为 opcode/transaction/status，屏幕工作先 ACK 再发 E2/00/status/origin_opcode/origin_transaction。未实现的授权、激活和高级功能不声明支持。

版本读取 maxLen-2 推导 ATT payload，最高 244；图片块上限 frame-7。MTU 不足以承载身份时报告不支持。默认 `0x20:0`、104×212、BWR、transform=11，画布 212×104。用户照片显示旧默认 transform=3 导致逻辑 X 镜像；新版在原数据平面加入对应反射，全 22,048 像素与经过逻辑 X 反射的旧 canvas2bytes 结果交叉验证。原生时钟也检验为旧版精确的逻辑 X 反射；最终物理方向仍需新版实机确认。

`0x20` 是网页允许此尺寸的 SSD1619 协议别名，不用于重新认定物理芯片。网页 SSD1675 profile 固定 152×152。适配调用原 `0xBF3C` 初始化、`0xBE3E/0xBE64` 选平面、`0xBE8A/0xBCC2` 写像素、`0xBF30` 刷新/休眠，保留原 LUT 与 IO。

每平面 2,756 字节，单色先清旧红 RAM；红平面从 0=红转换为原驱动的 1=红。偏移严格顺序且不跨平面，重复末块按 offset/长度/CRC 去重；提交检查完整 CRC32，错误不刷新，重复提交不重复刷新。新 CCCD session 清旧传输/队列，休眠由 EPD 任务完成。120 秒无写入会取消传输并休眠。

校时用 AON RTC SEC `0x40092008`；LF RCOSC 沿用原镜像，精度未测。原生时钟按分钟完整刷新，日历按本地日期刷新；这些模式及传输超时使用每秒任务唤醒。掉电不持久化。ASCII 页面是简化实现，未宣称复刻完整 Ink-Tag UI、字体、缩放或功耗。

## FM11NC08S 只读接入（v0.1.2）

用户确认接线为 SSN=DIO4、MOSI=DIO5、SCLK=DIO6、MISO=DIO16、IRQ_N=DIO13。使用独立原 PIN_open handle，不改变 EPD 的 SPI 实例、PIN 所有权和 IRQ callback；只在 NFC 查询时打开引脚并访问总线，不添加周期轮询或 IRQ 唤醒。输出通过黄金 PIN_setOutputValue 0x9260，输入通过 PIN_getInputValue 0x9226，SPI 为软件 mode 1/MSB first；实际边沿时序仍需逻辑分析仪验收。

EEPROM 0x000 起 9 字节按 sn0/sn1/sn2/bcc0/sn3/sn4/sn5/sn6/bcc1 读取两次，要求一致且满足 bcc0=0x88^sn0^sn1^sn2、bcc1=sn3^sn4^sn5^sn6；排除全 0、全 FF，再确认 regulator 寄存器 0x0E 不为 FF。成功才声明 PRESENT|UID（0x09），返回真实 7 字节 UID；失败清除旧 UID，不再将型号声明当作探测成功。

仅发 EEPROM READ 0x60/地址和 register READ 0x2E；不发 EEPROM 解锁/写入、寄存器写入或 FIFO 操作。NFC 查询不会修改 UID、EEPROM 用户区、RF 模式、ATQA/SAK/ATS 或能量采集参数。IRQ_N 低只设置 LOW_SAMPLED=0x04，不推断 FIELD_ACTIVE。NDEF、COMMAND、FIELD_DETECT、WAKE、PASSIVE_RF 均不声明。

完整 Type4/NDEF 与触碰驱动仍未实现。首先需要确认 PIN1 VCC 供电来源/电压与可能的使能、PIN2 VOUT 去向及与 CC2640 的供电关系，再结合现有芯片配置决定 RF 初始化与唤醒方案。详见 CHANGES-v0.1.2.md。

## 离线验证

运行 tools/validate.py：

1. HEX 校验、八处 Thumb BL 目标、原字节/保护区比较、回退一致性，以及读回检查工具正反例。
2. Unicorn 执行编译后 Thumb：13 组握手、时间、队列、传输、CRC、会话、超时、旧 FFF1 和通知重试检查。
3. 执行实际上游 TypeScript 编解码及屏幕规则，生成 5,512 字节帧、24 分块，校验排列和 CRC。
4. 从实际上游 client.ts 原样提取 25 个方法，与编译后固件桥接；61 次请求覆盖原有显示/传图流程及颜色测试、定位、LED 策略和 NFC 状态。未知板卡的 LED 类型采用实际上游解析函数验证为 RGB。
5. 运行带两处 LED 调用挂钩的原黄金 EPD 驱动直到 GPIO/SPI 边界，核对像素、初始化/刷新/休眠、清屏和时钟。模拟最低 EPD SP 为 `0x20001EE8`，高于原任务底部 `0x20001D50` 408 字节。底层驱动/RTOS 内部仍可能增加实际栈需求。

6. hardware_features.py 核对两组 FCFG 地址、名称/扫描响应一致性、无效地址保护、引脚表、修正后的全部 RGB mask、自动熄灯、定位超时/重连及原生页面镜像；逐位模拟 FM11NC08S SPI mode 1、两次稳定 UID 读取、两级 BCC、全零/全 FF/错误 BCC/两次不一致/芯片或 PIN 不可用、UID 失效清除与恢复。NFC 路径观测最低 SP 为 0x20001F80，距原 EPD 栈底 560 字节。

报告在 release/。BLE 调度、射频、真实堆、外设、BUSY 引脚、时延和 UI store/板卡查询由测试替身替代或未完整模拟；PASS 不证明真机连接、画面、耗电或长时稳定性。

上游来自 main 的读取快照，GitHub API 限流使 commit SHA 未确认；实际文件哈希在 upstream/SNAPSHOT.json，测试不依赖网络。线上入口快照记载协议 16、client build web-af17b4064a2ebd261b74；未来线上更新和未逐文件比对的部署资产不在本验证范围。
