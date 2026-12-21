# 实施记录与验证边界

本项目交付基于已知可用 ihope 二进制的 Ink-Tag 兼容候选。当前为 v0.1.10 一像素擦除边带测试候选；本会话没有连接烧录器写入设备。用户照片确认 v0.1.9 在自动 21:09→21:10 后仍有旧笔画痕迹。本版保持其波形，合成旧参考中额外覆盖消失笔画周围一像素白底，并排除目标黑色，默认连续策略不变。照片不证明具体邻接电场成因，历史观察也不能代替 v0.1.10 物理验收。

## 固定输入

| 输入 | SHA-256 |
|---|---|
| `ihopebleepd-2IN13-Factory-Preserved.hex` | `f3cf3ff5f23d0be98b13a03964f11f50d90af9d989d289557031b9d8389b60d1` |
| `CC2640Backup.bin` | `795d57f6ee42045283f793512ad34a38ca6b8e8e24959a8a40f866532170c4f8` |
| 黄金 CCFG `0x1FFA8–0x1FFFF` | `523d42b9277c0e7e8ca7c23ea688562c3c9ca04197a33c559f65ab11629bd81b` |

设备交接资料给出 CC2640R2F、128 KiB Flash、HS-EL5102-0、原厂 V1.9.4。本机参考 ihope checkout 已含 BUG-Tags 修改，只用于交叉理解函数。机器码地址与黄金 HEX 反汇编共同决定本适配 ABI，未用旧 BUG-Tags BLE 工程整体重新链接。

## 镜像与挂钩

扩展从 `0x17000` 链接。构建器先断言 `0x17000–0x1CFFF` 在指定黄金镜像中全是零填充，并保证扩展没有可写段、BSS 或运行时初始化表。v0.1.10 扩展实际段数据为 19,049 字节，含对齐跨度为 19,051 字节，结束地址不含为 0x1BA6B，距保护区 0x1D000 尚余 5,525 字节；段与源文件哈希见 `release/audit.json`。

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
| `0xBC42` | 屏幕毫秒延时函数入口 | `ink_epd_delay` 通过 B.W 尾跳转保留调用者 LR，以原 Task_sleep 分片等待并处理 NFC IRQ |

八处 BL 加一处 B.W，各占 4 字节，原代码改变字节数见 release/audit.json（地址位移编码不同，挂钩仍为九处）。Reset 向量、原始广播模板、TI BLE 栈、RCOSC CCFG、原屏幕 LUT 存储字节及 `0x1F000–0x1FFFF` 整页保持黄金字节。实验时钟从黄金 0x1459C 的黑白 ROM LUT 生成 70 字节差分流，保留原输出码与写黑有效时序，相对 v0.1.8 仅将 TP[0B] 从 3 改为 6、TP[2B] 从 12 改为 15，擦除行正反编码时长增量相等，但这不证明实际电荷平衡；不变像素源行仍被屏蔽至 VSS，未证明电气无驱动，并经原 SPI 入口发送；其他显示仍使用黄金 LUT。延时入口的六个直接调用位于原 EPD 驱动；延时仍调用原 Task_sleep 0xBC2C，tick 常量从黄金地址 0x16B60 读取。NFC 服务与 5 ms RF 发送间隔可能延长一次刷新，原全刷的 BUSY 判定和波形保持；实验差分另有有界 BUSY 检查与派生 LUT，仍调用原 SPI 入口。末页有真实应用机器码，不能当作空闲区。

两份发布 HEX 都只含 `0x00000–0x1CFFF` 和 `0x1F000–0x1FFFF`。工厂页 `0x1D000` 与 SNV 页 `0x1E000` 无记录；原 CCFG erase 禁止位、工厂扇区保护位未改。HEX 排除地址不能控制烧录器的整片擦除或范围擦除行为。

## GATT 与任务 ABI

服务/命令/版本 UUID 为：

```text
62750001-d828-918d-fb46-b6c11c675aec
62750002-d828-918d-fb46-b6c11c675aec
62750003-d828-918d-fb46-b6c11c675aec
```

命令特征为 Write / Write Without Response / Notify，版本为 Read；六个 TI GATT attribute，结构大小 16、value 偏移 12。CCCD 使用原 TI 4 字节 CharCfg 布局和原助手。服务注册通过原 ICall_directAPI 到 `0x160BD`，沿用黄金注册参数，包括 key size 16。

原 BLE 应用任务继续排队并重试通知。内部帧以 F8/session 标记，传输到 GATT 前剥除；原两字节响应仍走 FFF1。重订阅增加 session，过期通知丢弃。通常以短期堆节点进入最多四项 FIFO，再由原 EPD 任务处理并释放节点；临界区仅更新指针，保留/恢复 PRIMASK。v0.1.7 在显示忙时直接生成 GET_STATUS 响应，经原 BLE 通知队列发出；校时、屏幕配置、模式、动作与开始传图请求及时返回 BUSY，不加入 EPD FIFO，不覆盖已排队请求，仍绑定当前 CCCD session。

原 EPD 位 0（值 1）由 FFF1 独占，适配用位 1（值 2）。第一次 pend 起即等待新位，因为 EPD 优先级 2 可能早于 BLE 优先级 1 注册服务。剩余队列重新 post，周期唤醒不误执行原接收缓冲。

RAM 锚点 `0x200021D0` 是原 256 字节接收缓冲 `0x200020D4` 的末四字节。黄金 FFF1 拒绝长度 ≥252，最大写 251 字节。测试通过原回调写入最大帧后确认指针未覆盖。该空间复用仅适用于哈希匹配的黄金二进制。

v0.1.10 核心状态为 724 字节，编译断言不超过用户已验证 v0.1.2 的 728 字节预算；NFC 状态和 PIN state 另为 996 字节，仅在显式 NFC 请求时申请。启动注册与普通握手没有 NFC 探测、分配或 PIN 操作。原 heapmgr 统计入口 0x7412 返回总量/空闲/最大块；申请前要求空闲至少 sizeof(NfcState)+1024+8 且最大块足够。余量不足或实际申请失败时返回 BUSY，保持核心服务；该余量是保守检查，不是 BLE 全系统峰值保证。注册失败沿用原先清空锚点并保留属性存储的行为，避免假定底层注册错误一定没有保留属性指针。

最多四个请求节点，244 字节帧的节点分配 256 字节。没有屏幕完整 framebuffer。基础请求模拟堆高水位为 992 字节，启用 NFC 的测试峰值为 2,136 字节；具体路径见 nfc-type4-report.json 与 hardware-features-report.json，含原 FFF1 的 8 字节 CCCD；模拟器按 8 字节向上取整，不等同原堆 4 字节头部。大 NFC 响应采用短期堆缓冲，不扩大原 EPD 栈上的通用响应数组。原黄金堆分配器机器码已另行用于受限内存回归测试；真实 BLE 调度和峰值占用仍需实测。

## 协议和屏幕

实现必要的握手、状态、校时、显示命令和直接图片 `0x10–0x14`。GET_SETTINGS 仅返回 incomplete 的四字节基础显示设置。能力掩码为 `0x8C07`，声明 TIME、SCREEN_PROFILE、DIRECT_TRANSFER、INDICATOR、TEST 和 NFC UID/Type 4/NDEF 接口；模式声明设备信息、日历、时钟、清屏、直接图片。其余扩展返回 UNSUPPORTED。

请求接受当前 encodeReleaseRequestFlags(0) 生成的第三字节 `0x10`，也接受旧零标记；拒绝非零语义 flags。响应为 opcode/transaction/status，屏幕工作先 ACK 再发 E2/00/status/origin_opcode/origin_transaction。未实现的授权、激活和高级功能不声明支持。

版本读取 maxLen-2 推导 ATT payload，最高 244；图片块上限 frame-7。MTU 不足以承载身份时报告不支持。默认 `0x20:0`、104×212、BWR、transform=11，画布 212×104。用户照片显示旧默认 transform=3 导致逻辑 X 镜像；新版在原数据平面加入对应反射，全 22,048 像素与经过逻辑 X 反射的旧 canvas2bytes 结果交叉验证。原生时钟也检验为旧版精确的逻辑 X 反射；最终物理方向仍需新版实机确认。

`0x20` 是网页允许此尺寸的 SSD1619 协议别名，不用于重新认定物理芯片。网页 SSD1675 profile 固定 152×152。全刷适配调用原 `0xBF3C` 初始化、`0xBE3E/0xBE64` 选平面、`0xBE8A/0xBCC2` 写像素、`0xBF30` 刷新/休眠，保留原 LUT 与 IO。实验时钟差分独立编排复位、70 字节表、旧/新 RAM 与有界等待，本版保持 v0.1.9 LUT，但 0x26 是带一像素白底擦除边带的合成旧参考，不再是原样旧图；目标 0x24 不变。参数及边界见 CHANGES-v0.1.10.md；CHANGES-v0.1.6.md 保留历史短表实验的含义。

每平面 2,756 字节，单色先清旧红 RAM；红平面从 0=红转换为原驱动的 1=红。偏移严格顺序且不跨平面，重复末块按 offset/长度/CRC 去重；提交检查完整 CRC32，错误不刷新，重复提交不重复刷新。新 CCCD session 清旧传输/队列，休眠由 EPD 任务完成。120 秒无写入会取消传输并休眠。

校时用 AON RTC SEC `0x40092008`，以 UTC 基准加 RTC 无符号差计算经过秒数；LF RCOSC 沿用原镜像，精度未测。默认时钟模式，但未校时时不自动改写屏幕；网页 SET_TIME 先记录 CLOCK_SYNC_PENDING，约两秒内由后续模式命令优先绘制目标页；没有后续命令时再自动全刷建立基准。原客户端的 syncTime(mode) 按 SET_TIME→SET_DISPLAY_MODE 发送，旧版会先刷旧页，现已合并。默认每个连续同日分钟进行时分差分，不按次数插入全刷；跨日、漏分钟、重新校时、页面/profile 改变或温度资格不满足时仍走原全刷；日历在本地小时切换/跨日时全刷。正常任务等待到下一分钟/小时，有 BLE/NFC 事件提前唤醒；LED/传图仍最多每秒检查。没有额外定时器或任务。掉电后时间基准和模式不持久化；用户图片传输完成后保持图片，需主动切回时钟/日历。

v0.1.5 的 212×104 原生布局按参考图实现中文年月日/星期、农历、时钟大数字和月历，默认周一，也接受周日起始。月历按五/六行容纳整月。字形和农历表只读，逐像素写两平面，不使用 framebuffer。默认 transform 11 同时应用于两平面；BW 模式将红色并入黑色、清空红 RAM。每八列通过 ink_epd_delay(1) 让出约 1 ms，处理已就绪 NFC IRQ；Task_sleep 使用原 tick 配置。全刷保留原驱动/LUT/BUSY；差分阶段使用黄金多相擦写派生 LUT 和 BUSY 超时锁定；不变像素的零源输出行并未被证明为电气无驱动。实际波形适配、红色保持和功耗仍须实测。

农历通过 Node.js 22.20.0 / ICU 77.1 生成农历 1969–2106 年月大小与闰月表，按本地日期查表；原始事实/来源环境在 upstream/calendar/。页脚真实尾号来自当前设备地址。未校时及本地秒超出无符号 Unix 范围时绘制占位和“未校时”；UTC 到达协议上限后饱和，避免回绕为 1970。

## BATMON 遥测（v0.1.5）

firmware/telemetry.inc 只读取 AON BATMON（基地址 0x40095000）的 BAT 0x28、TEMP 0x30 与 FCFG1 0x5000130C 有符号斜率。VDDS 格式为原始值/256 V，四舍五入到毫伏并接受 1,800–3,800 mV；温度符号扩展 17 位，经 TI 电压斜率补偿后接受 -40–85°C。若控制计算/测量位未启用，仅置 CTL 低两位并在后续访问读数；无忙等、状态位清除、外部引脚/稳压/校准写入。

GET_STATUS 基础 16 字节设置有效 flags 0x04/0x08，毫伏于字节 8–9，温度为字节 7 的 int8；余量允许时附加 9 字节 ITT v1 尾部，指明温度为 MCU，panel 未提供。frame_size<28 时保持 16 字节基础格式。原 core 解码器及网页温度来源函数已参与联调；本版不改在线网页。

电池图标以 3,000/2,800/2,500/2,200 mV 为四档阈值，低电压红框；百分比仍为未知 0xFF。VDDS 稳压时不能据此推断电池原端电压或剩余容量。温度表示 MCU 芯片温度。函数和页面不增加核心状态或持续堆对象；实际精度、芯片发热与电池曲线未在设备测量。

## FM11NC08S Type 4/NDEF（v0.1.3）

用户确认 PIN1 VCC 常供电 3 V，PIN2 VOUT 接 CC2640R2F PIN22 VDDS3；SSN=DIO4、MOSI=DIO5、SCLK=DIO6、MISO=DIO16、IRQ_N=DIO13。不将 VDDS3 当作 GPIO，不改稳压寄存器 0x0E 或能量采集 EEPROM。

独立 PIN handle 使用原 PIN_open 0x90DE、PIN_setOutputValue 0x9260、PIN_getInputValue 0x9226；软件 SPI mode 1/MSB first。PIN_registerIntCb 0x92C6 与 PIN_setInterrupt 0x9296 仅作用于该 handle。IRQ 回调只 post 事件，SPI/FIFO/APDU 与页面动作由原 EPD 任务执行，不新建任务或栈。

v0.1.4 只在显式 NFC 查询/操作分配扩展并进行 UID 探测：EEPROM 0x000 起 9 字节读两次，一致、非全 0/FF，并满足两级 BCC 和 regulator 非 FF 才保留 UID。RF 就绪后返回缓存 UID/状态/快照，避免在接收期间访问接触侧。缺少芯片或内存不足时可在后续显式查询重试，不进行启动探测或后台轮询；每次 MCU 复位后须先经 BLE NFC 请求初始化，预配置 RF 页本身不会自动启用 Type 4。

RF EEPROM 对本次启动的原 12 字节保留 RAM 快照；只读查询不编程。首次有效 SET_NFC_NDEF 才按需更新 0x3A0、0x3B0、0x3B4：ATQA/SAK、ATS 和 NFC_CFG 的 ISO-DEP 模式位，保留其他位、I2C 地址和相邻字节。写页白名单在 C 中再次检查；解锁后每页等 15 ms、检查 AUX DONE/禁止地址错误、读回比较。UID、用户 EEPROM 与其他页全部不写。现有 RF 字节已匹配时可直接启动驱动，不重复编程。

RF 接收仅由 RxDone/接收错误触发接触访问；Active/RxStart/TxDone/FIFO 中断屏蔽。TxDone 可能在下一次有效接收开始后仍被锁存，因此不让它单独触发 MainIrq 读取。每帧最多 32 字节含 CRC、仅 106 kbit/s；发送后 Task_sleep 5 ms，不读寄存器来轮询发送完成。IRQ_N 高时不访问总线。实际 RF、SPI 时序和接触/非接触仲裁仍需实测。

ISO-DEP 实现限长 I/R-block 链式收发、重复帧重传、DESELECT；ATS 不声明 NAD/CID。尊重读卡器 FSDI，最小 16 字节帧也可读出 192 字节 NDEF。APDU 实现 NDEF AID、E103 CC、E104 NDEF 的 SELECT/READ BINARY/UPDATE BINARY；零 NLEN 开始暂存，覆盖范围与完整 NDEF 结构检查成功后才提交，错误/未完成写入不破坏旧记录。

NFC flags=0x79、commandMask=0x1B1E；支持 PING、设备信息、日历、时钟、暂停、BLE 传图显示状态、清屏、SET_TIME。IKNC1 单个 UTF-8 Text record 校验格式、CRC32 和序号，序号 0 每次 RF 激活只消费一次，非零序号按有符号模差判新旧。页面动作在 RF 响应处理后排队执行，忙时拒绝。CRC/序号不代表身份认证。

NDEF/命令序号均只保存在 RAM；MCU 复位后恢复通用 Ink-Tag 网页 URI，序号去重重新开始。三页 RF 配置则留在外接 EEPROM，MCU HEX 回退不恢复它。私有维护命令 0x7D（空载荷读取 51 字节快照；RFv1+7 字节 UID+12 字节 RF 页用于恢复）仅处理 RF 白名单页。快照的原/当前 RF 与电源字节为缓存值，不是接收中现场读寄存器。tools/nfc-config-backup.html 可在首次 NDEF 写入前导出 JSON，并在 MCU 重启后按相同 UID 恢复旧 RF 页。

正常空闲无新增定时扫描；NFC 动作待执行时使用短暂的事件超时。RF 会话空闲 10 秒后可清理未完成事务，此门限大于 ATS FWI=14 的单次等待窗口。IRQ 电平/历史事件与 FIELD_ACTIVE、FIELD_CONFIRMED 分开，不声明 FIELD_DETECT、PASSIVE_RF 或关机 WAKE。Type 4 背景见 CHANGES-v0.1.3.md，当前启动与内存修正见 CHANGES-v0.1.4.md。

## 离线验证

运行 tools/validate.py，输出十一份绑定当前候选 SHA-256 的 PASS 报告：

1. image-audit-report：HEX、八处 BL/一处 B.W、保护区/末页/CCFG、回退一致性，以及读回工具正反例。
2. emulation-report：编译后的握手、时间、四节点 FIFO、图像流/CRC/超时/会话、原 FFF1 和通知资源重试。
3. hardware-features-report：逐芯片地址/名称、RGB 共阳映射、测试/扫描/定位/策略、默认 transform=11 与实际 SPI UID。
4. nfc-type4-report：RF 页白名单、未授权地址保持、写入等待/读回、UID 故障、APDU、双向分块、192 字节 NDEF、原子提交、CRC/序号/会话、接收中禁用 SPI 访问、原延时入口处理中断，以及 RF 备份/跨 MCU 重启恢复。最低 EPD SP=0x20001EC8，观测余量 376 字节。
5. webui-contract-report：实际上游 TypeScript 编解码、屏幕规则、能力、身份及电压/MCU 温度来源。
6. webui-image-emulation-report：实际编码 5,512 字节图片、24 分块、排列与 CRC。
7. webui-client-integration-report：原样提取 26 个客户端方法完成 70 次请求，包含 NFC 读写；每次线上请求后插入真实 EPD 空闲分发，验证两个方向的时钟/日历切换只有一次目标刷新。实际备份助手脚本另完成 9 次维护请求，验证 JSON 下载、默认 NDEF 初始化、错误 UID 拒绝、RF 恢复。未知板卡的 RGB 类型由上游实际函数判断。另以当前固件的 1 次身份请求验证主控显示脚本与单行源码补丁；模拟 DOM 重绘、其他板卡及断开恢复，脚本自身不发蓝牙请求。
8. golden-epd-report：原黄金屏幕驱动直到 GPIO/SPI 边界，核对 BWR、清屏和时钟，并在真实机器码刷新延时中完成 192 字节 NFC 分块读取。最低 EPD SP=0x20001EA8，距栈底 0x20001D50 为 344 字节。

9. ble-startup-report：执行原 heapmgr 初始化、分配、释放和统计机器码；在预留 4,560 字节的合成压力下，对照旧版服务注册行为，并验证新版服务、版本、CCCD、HELLO、低内存 NFC BUSY、分配失败和注册失败行为。该预留量不是设备 BLE 占用实测；GATT 注册调用仍为替身。

10. native-pages-report：BATMON 转换/有符号温度/斜率补偿/无效值/小 MTU；3,267 处公历月初/月末、1,390 条天文台农历事实；分钟、午夜、月末、新年、RTC 回绕；五/六行日历、两平面方向与无颜料重叠；绘制让出时模拟 BLE 回调入队后处理。预览来自候选指令输出。集成 display_scheduling.py 检查模式 0–3 的全部 16 种有向转换、跨分钟校时、单独校时两秒合并、小 MTU 状态、忙时无排队拒绝与既有队列保留。独立首次原生绘制记录 SP=0x20001EB0，观测余量 352 字节；使用新模拟器避免已翻译代码缓存遗漏块监控。日期批量夹具的 Thumb 调用循环及输入/输出位于额外模拟 RAM，不属于设备镜像或状态分配。

11. clock-partial-report：十组数字目标/合成旧掩码与原生完整页面对照、仅新增笔画时不生成边带、白底邻域不覆盖目标黑色或可见红色、全 RAM 重建、黄金黑白多相派生的 70 字节表和原电压/几何参数、相对 v0.1.9 波形完全不变、默认连续局刷十二分钟、合成旧参考逐次由真实上一分钟重建、255 计数饱和不回绕、不按次数插入全刷，以及显式一次/五次对照上限、基准失效、自动低压暂停、四个 BUSY 卡住阶段、期限/RTC 回绕，以及差分期间 192 字节 NFC 与 BLE 状态及时回复。本版差分+NFC 模型最低 SP=0x20001F28，观测余量 472 字节；统计仅覆盖所测路径。client-integration 另运行局刷 HTML 的实际脚本，完成 6 次维护请求。

历史 v0.1.5 的局刷研究记录继续绑定其旧 SHA，NOT_IMPLEMENTED 仅指该历史基线；新版实现状态为 EXPERIMENTAL_CLOCK_DIFFERENTIAL，v0.1.10 硬件仍为 NOT_TESTED；v0.1.9 在自动 21:09→21:10 后的照片反馈与数字轨迹已记录于本版变更文档。连续模式的芯温/电压图标保留最近全刷的值，实时遥测仍可经 GET_STATUS 查询。

报告中的栈/堆只覆盖模拟路径。BLE/RTOS 抢占、真实外设、RF 物理层、供电、BUSY、时延、长时稳定性仍未完成实机验证；UI DOM/store、蓝牙和外设模型不是实际浏览器及设备。PASS 不能代替实机连接、手机识别、面板、耗电或时序验收。

上游来自 main 的内容快照，Ink-Tag commit SHA 因 API 限流未确认；实际文件固定在 upstream/SNAPSHOT.json。线上入口快照为协议 16、client build web-af17b4064a2ebd261b74。SoloKeys/CanoKeys 参考源码按具体提交保留，并附 Apache-2.0 许可证；本版未复制其电源参数。未来线上更新与未逐文件比对的部署资产不在当前离线验证范围。
