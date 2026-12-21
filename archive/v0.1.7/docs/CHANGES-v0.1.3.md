# v0.1.3：FM11NC08S Type 4/NDEF 候选版

本版继承 v0.1.2 的 BLE、面板方向、逐芯片地址、InkTag_XXXX 名称和 RGB 映射。新增 NFC 协议功能已经通过离线指令与总线模拟，**尚未实机刷写，也未验证手机识别、真实 RF、SPI 边沿、供电稳定性或功耗。**

候选：`release/InkTag-CC2640-StellarM3N-v0.1.3-candidate.hex`。
SHA-256：`c80407768ba7f63f29ae58e72da71ab8c5e9b91f9b85484d2b12ef2793d42098`。

## 已确认接线与电源边界

用户确认 FM11NC08S PIN1 VCC 直接常供电 3 V，PIN2 VOUT 接 CC2640R2F PIN22 VDDS3。信号线仍为 SSN=DIO4、MOSI=DIO5、SCLK=DIO6、MISO=DIO16、IRQ_N=DIO13。

VOUT 按供电路径处理，不当作 GPIO 触碰输入。固件不写稳压寄存器 0x0E、不编程能量采集/稳压 EEPROM，不猜测其他电源使能脚。IRQ_N 使用独立 PIN handle 的下降沿回调，将事件交给原 EPD 任务；不改屏幕 SPI 或其他 handle 的 callback。没有据此声明无电池工作、场检测或关机唤醒。

## 新增软件范围

- 重复读取 UID、两级 BCC 与 regulator 非 FF 检查仍保留。RF 驱动就绪后使用已验证的 UID 缓存，不在每次查询中读 EEPROM，以免干扰 RF 接收。
- ISO14443-4 I-block、R-block、链式收发、重复帧重传与 DESELECT；卡侧帧上限 32 字节，发送还遵守读卡器 FSDI。ATS 不声明 NAD/CID 或更高比特率。
- Type 4 NDEF AID D2760000850101、CC 文件 E103、NDEF 文件 E104；SELECT、READ BINARY、UPDATE BINARY。
- NDEF 上限 192 字节。支持网页 GET/SET_NFC_NDEF，支持手机清零 NLEN、分块写入、覆盖范围校验后提交；未完成写入不会覆盖已提交记录。
- NFC capabilities 为 0x79：PRESENT、UID、NDEF_READ、NDEF_WRITE、COMMAND；命令 mask 为 0x1B1E。
- IKNC1 单个 UTF-8 Text record 支持 PING、设备信息、日历、时钟、暂停、进入 BLE 传图显示状态、清屏、校时。序号 0 每个 RF 激活会话执行一次；非零序号使用 CRC32 和模 32 位的新旧比较。图槽、上一张/下一张和轮播不支持。

CRC32 与序号不是身份认证。命令仅作用于本版已支持的 LED、页面、时间和显示状态；没有增加 OTA 或 Flash 写入命令。

原 EPD 毫秒等待入口增加一处保留 LR 的 B.W 尾跳转。在 NFC 就绪时以不超过 10 ms 的原 Task_sleep 片段等待并处理已到来的 IRQ；不轮询寄存器。屏蔽 Active、RxStart、TxDone 和 FIFO 中断，仅让 RxDone/接收错误唤起接触侧处理，避免持续 VCC 下接触访问打断有效 RF 接收。每次短 RF 发送后用 5 ms Task_sleep 保留发送间隔，不读取 TxDone 来触发下一次 SPI。RF 工作可能延长一次屏幕刷新的墙钟时间；空闲无新增周期扫描。

## RF 配置何时改变

首次有效 SET_NFC_NDEF 才允许编程三页：0x3A0、0x3B0、0x3B4。目的为 ATQA/SAK、ATS 和 ISO-DEP 模式；I2C 地址/相邻保留字节以及 NFC_CFG 其他位原样保留。每页只在不同于目标值时写入，等待 15 ms，检查 DONE/禁止地址错误并读回校验。全部其余 EEPROM 地址与稳压寄存器均不写。

只读 UID/能力/状态/备份请求不编程 EEPROM。已满足本版 RF 配置的设备在启动时直接接入 IRQ 驱动。配置失败返回 IO_ERROR，不宣称初始化成功。

**这三页 RF 配置会跨 MCU 复位保留；CC2640 的 HEX 回退不会还原外接 NFC EEPROM。** 固件在 RAM 保存本次启动读到的原 RF 页，并提供维护命令和备份助手。先完成备份，再第一次写入 NDEF；如果先配置、再断电，旧 RF 页无法从 MCU 备份或本版 RAM 重新找回。

## 首次使用

1. 按 release/刷写与验证.md 保存本设备完整 128 KiB 刷前备份，使用按覆盖扇区擦写，禁止整片擦除。
2. 刷入 v0.1.3 后，先用 Chrome/Edge 打开 tools/nfc-config-backup.html。手机暂时远离 NFC 天线；在线 Ink-Tag 网页先保持断开。
3. 在助手中连接 InkTag_XXXX，保存 RF 配置 JSON。文件含 NFC UID、原/当前 RF 页和只读电源快照；页面不上传数据。也可点击“备份并启用默认网页 NDEF”，先导出 JSON，再写入默认 URI 并完成首次 RF 配置；请保留下载文件，然后断开。
4. 连接未修改的原版在线 Ink-Tag WebUI，读取 NFC UID/状态，然后使用其 NFC 写入网页地址或 NDEF 功能。若未在助手中启用，该操作会首次完成必要 RF 配置。最大 192 字节 NDEF 需要 BLE 帧 198 字节，对应 ATT MTU 至少 201；常规身份信息仍要求至少 60。
5. 移开手机后再重新触碰，用 NFC Tools/TagInfo 保存 UID、技术、ATQA/SAK/ATS 和 NDEF。预期可识别 Type 4/IsoDep、读出所写 URI；这是待实机确认的预期，不是已经完成的验收。
6. 验证手机写入 URI/Text、小消息和 192 字节消息、移开重试、屏幕刷新期间读取，以及支持的 IKNC1 触碰命令。BLE 传图/屏幕忙时触碰命令可能返回 BUSY。需要通过 BLE 替换 NDEF 时，结束 RF 会话并等待约 10 秒。
7. 需要恢复旧 RF 配置时，先连接本地助手，选择相同 UID 的 JSON 并恢复；只恢复三页 RF，不恢复电源和用户数据。然后断开，按刷写说明回退 MCU HEX。不要同时用两个网页控制设备。

如果本地 file 页面被浏览器限制，可在项目根目录运行 python -m http.server 8000，再打开 http://localhost:8000/tools/nfc-config-backup.html 。蓝牙设备选择和 JSON 保存由用户浏览器执行。

## 持久性和实现限制

NDEF 和命令序号记录均在 MCU RAM。MCU 复位后，NDEF 恢复为 https://solar2ain.github.io/ink-tag/ ，自定义链接/Text 需要重写；非零命令序号的去重也重新开始。本版不占用 NFC 用户 EEPROM 来持久化 NDEF，不修改 CC2640 factory/SNV 页。

未提供完整智能卡/APDU 应用、NAD/CID、图槽命令、RF 场检测、无电池被动运行资格、关机唤醒或已经验证的低功耗指标。VCC/VOUT 接线信息解决了软件设计的供电假设，不能替代测量 VDDS3 实际电压、其他电源域关系及手机场下的稳定性。

## 构建与离线证据

扩展 12,275 字节，结束地址不含为 0x19FF3；原有八处 BL 挂钩外新增一处 EPD 延时入口 B.W，原代码实际改变 32 字节。Reset、末页和 CCFG 保持黄金字节，factory/SNV 页仍从候选和回退 HEX 排除。

适配状态为 1,720 字节；基础请求模拟堆高水位 1,984 字节，192 字节 NFC 查询路径为 2,128 字节。NFC 模型最低 EPD SP 为 0x20001EC8（距原栈底 376 字节）；屏幕原驱动与 NFC 分块并行模拟最低为 0x20001E90（余量 320 字节）。这些数值不包含完整 BLE/RTOS 抢占，不是实机资源保证。

八份报告均为 PASS，并绑定上述候选 SHA-256：镜像审计、基础固件模拟、RGB/硬件特征、NFC Type 4、网页协议、网页图片、真实客户端方法、原黄金 EPD 路径。26 个实际客户端方法完成 67 次请求，本地备份助手脚本另完成 9 次维护请求；DOM、蓝牙、模拟外设和射频仍有替身。

新增的 nfc-type4-report.json 覆盖 RF 页写入白名单、全 EEPROM 对比、UID/BCC/缺失芯片、APDU、双向分块、192 字节数据、NDEF 原子提交、CRC/序号、RF 接收中不得访问 SPI、屏幕等待期间处理 RF、无空闲轮询、备份/恢复和跨 MCU 重启恢复。真实手机、射频、电源和时序没有在本机验证。

来源与许可见 THIRD-PARTY.md；旧 v0.1.2 文档和报告保留在 archive/v0.1.2/。
