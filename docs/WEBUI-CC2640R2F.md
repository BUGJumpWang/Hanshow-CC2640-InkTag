# 网页主控名称：CC2640R2F

固件身份保持 `cc2640r2_stellar_m3n`，当前版本为 `0.1.10.1`。原 Ink-Tag 网页的 `mcuDisplayName()` 使用固定映射，当前参考版本没有此板卡，所以“主控”显示 `--`。该名称不能仅靠改 MCU 固件变成 CC2640R2F；公开网站未由本项目部署更新。

## 浏览器本地显示脚本

文件：`tools/inktag-cc2640-label.user.js`，适用原网站 `https://solar2ain.github.io/ink-tag/`。

- 已有用户脚本管理器时，将文件导入并启用，然后刷新 Ink-Tag 网页并重新连接设备。
- 单次测试可先断开设备，在网页开发者工具 Console 中运行该文件全文，再连接设备。刷新网页后需重新运行。
- 脚本必须在连接前加载，才能看到网页原有的设备身份通知；已经连接时请先断开再重连。

脚本只旁听网页原有命令特征的 `GET_DEVICE_INFO` 成功通知。当身份精确等于 `cc2640r2_stellar_m3n` 且该设备仍连接时，将“主控”或“设备主控”对应的 `--` 显示为 **CC2640R2F**。它同时覆盖概览和设备详情的 `dt/dd` 字段，不改变原身份、屏幕 controller、GPIO、OTA 平台或网页存储，也不发起蓝牙读写、配对、网络请求。断开连接或识别到其他板卡时恢复原显示。

脚本对当前参考页面结构生效。网站将来改用其他 DOM 结构或通知格式时需重新检查。它不会自动修复公开网站的源代码。

## 提供给站点维护者的源码补丁

文件：`tools/webui-cc2640r2f.patch`。在完整 Ink-Tag 仓库根目录应用该补丁，目标为 `webui/src/protocol/boards.ts` 的 `mcuDisplayName()`，仅增加：

```typescript
if (identity === 'cc2640r2_stellar_m3n') return 'CC2640R2F'
```

随后按该仓库的原构建和部署流程发布网页。不要把固件身份改成 Nordic/Goodix 板型来套用现有名称。当前项目只是保存补丁，未向上游提交或部署。

参考源文件与哈希在 `upstream/webui-label/SOURCE.json`。`DashboardPage.tsx` 与 `DevicePage.tsx` 均调用该映射；它们仅供检查页面结构，没有替换已固定的协议/客户端快照。

## 已完成的离线检查

`tests/mcu_label_harness.mjs` 在客户端集成报告中验证：源码补丁只增加一条显示规则，其他已测主控名称保持一致；运行实际用户脚本，用当前编译固件的身份回复测试名称显示、DOM 重绘、其他板卡和断开恢复、原网页事件监听器保留，以及脚本不产生任何蓝牙请求。`git apply --check --directory=upstream/ink-tag tools/webui-cc2640r2f.patch` 对本地参考源码通过。

DOM 和 Web Bluetooth 为测试替身，尚无实际浏览器/设备的本脚本验收结果。
