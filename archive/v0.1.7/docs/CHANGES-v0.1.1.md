# v0.1.1：方向、设备身份、RGB 与 NFC 识别边界

本次修改依据用户提供的实机镜像照片和 RGB 引脚。v0.1.0 保存在 archive/v0.1.0/；本次 v0.1.1 尚未实机测试。

## 显示方向

默认 transform 从 3 改为 11，加入对旋转后逻辑 X 的镜像修正。原生日历/时钟与网页图片使用同一 profile。黑白/黑白红的两个平面均沿用网页编码，未在固件内部再重复翻转。网页重新连接后读取新配置，避免把旧 transform=3 缓存回写。

## 蓝牙地址与名称

原初始化把地址设置成固定示例 `05:04:03:02:01:00`。现挂钩该调用，从本颗 CC2640R2F 的只读 FCFG1 `MAC_BLE_0`、`MAC_BLE_1`（0x500012E8 起）取低 48 位并传给原 HCI 设置接口。没有把备份设备的地址写死给所有设备，也没有改写 FCFG 或 CCFG。无效的全 0/全 FF 数据不会传入 HCI。

扫描响应 Complete Local Name、GAP Device Name 和协议设备名称统一为 `InkTag_XXXX`，XXXX 是通常显示顺序的 BLE 地址末两字节大写十六进制。`A4:DA:32:E8:54:E4 → InkTag_54E4` 仅是模拟示例。原网页支持 InkTag_ 前缀，不需取消默认筛选。身份响应仍从原 GAPRole 地址缓存读取，便于对照实际生效的地址。

这里恢复的是 TI 芯片出厂硬件 BLE 地址。原 128 KiB Flash 备份不包含只读 FCFG；汉朔原固件是否额外采用自定义地址策略没有确认。

## RGB LED

按用户指定映射：红 DIO0/物理脚5，绿 DIO1/物理脚6，蓝 DIO14/物理脚20，共阳极，低电平亮。原屏幕 PIN 表保留，新增两通道初始化为高电平；通过原 PIN 驱动和相同 handle 操作，不直接写裸 GPIO 寄存器。

原网页的状态灯设置、测试清单、颜色测试与定位命令可用：

- `GET_INDICATOR_CONFIG 0x24` / `SET_INDICATOR_CONFIG 0x25`：off=0、all=1、critical=3；设置只在 RAM。
- `LIST_TESTS 0x70`：LED_CHANNEL=1、LED_SCAN=2、DEVICE_LOCATE=5。
- `RUN_TEST 0x71`：RGB mask 位 0/1/2 对应红/绿/蓝；颜色测试约 2 秒后熄灭，RGB 扫描每色约 1 秒。
- 定位为蓝色每秒交替，最长 30 秒；可停止，重新订阅新会话会取消。正常屏幕刷新使用蓝色提示，off/critical 策略关闭正常刷新提示；显式测试和定位可覆盖策略。

灯光计时以 RTC 秒为单位；请求落在秒边界附近时持续时间会有约一秒偏差。未执行实物颜色、亮度或电池耗电验收。

## NFC：已完成识别接口，完整驱动仍未完成

汉朔 Stellar-M3N@ 型号手册列有 NFC，但现有项目资料没有确认本板 NFC 芯片、总线、场检测引脚、接线或受保护存储结构。CC2640 的 BLE 地址不能当作 NFC UID。

本版声明型号带 NFC，提供原网页 `GET_NFC_CAPABILITIES 0x28` 和 `GET_NFC_STATUS 0x29` 所需的响应格式。网页可显示型号声明的 NFC 存在；此声明不是成功探测到实物。能力仅 PRESENT，不声明 UID、NDEF_READ/WRITE、COMMAND、FIELD_DETECT、WAKE 或 PASSIVE_RF；UID 长度、NDEF 容量、命令 mask 均为 0。NDEF 请求返回 UNSUPPORTED，不伪造空内容或成功写入。

因此，本版**没有修复或验证手机物理 NFC 识别，也没有完成碰一碰控制/UID/NDEF 读写**。继续实现需要 NFC 芯片型号、芯片丝印或手机扫描出的标签技术信息，并确认 NFC 与主控是否相连。没有根据猜测配置或扫描未知 GPIO/I²C，也没有重写 NFC 存储。

## 验证与范围

七份离线报告绑定当前 candidate SHA-256；运行 `python tools/validate.py --node E:/nodejs/node.exe`。其中原网页 25 个方法联调完成 61 次请求。固定基线、工厂页/SNV 排除、原 CCFG 和末页保护继续保留。真实射频、硬件 NFC、面板方向、LED 颜色和耗电需实机验收。

参考资料（型号支持不等于板级接线证据）：

- TI CC2640R2 SDK FCFG1 寄存器说明：https://software-dl.ti.com/simplelink/esd/simplelink_cc2640r2_sdk/5.30.00.03/exports/docs/driverlib_cc13xx_cc26xx/cc26x0r2/register_descriptions/CPU_MMAP/FCFG1.html
- TI 对 CC2640R2F 出厂 BLE 地址的答复：https://e2e.ti.com/support/wireless-connectivity/bluetooth-group/bluetooth/f/bluetooth-forum/752455/ccs-cc2640r2f-access-to-fcfg-mac-address-isn-t-working
- 汉朔提交的 Stellar-M3N@ 使用手册（FCC 2AHB5-M3N，文档3985653）：https://fccid.io/2AHB5-M3N/User-Manual/user-manual-3985653
