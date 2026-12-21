# Hanshow CC2640 InkTag

汉朔 Stellar-M3N@ E31A 电子价签的 Ink-Tag 兼容固件与构建源码。当前候选为 v0.1.10，目标芯片 CC2640R2F、104×212 黑白红面板。它仍是实验候选，局部刷新效果需要目标设备实测。

- 当前改动与边界：[v0.1.10 说明](docs/CHANGES-v0.1.10.md)
- 完整刷写与回退要求：[刷写说明](release/刷写与验证.md)
- 源码结构与 ABI：[实现说明](docs/IMPLEMENTATION.md)
- 第三方源码及许可：[THIRD-PARTY.md](THIRD-PARTY.md)
- 版本历史源码：[archive/](archive/README.md)

## 构建

此项目通过九处固定机器码挂钩扩展用户验证过的黄金固件，不是可从空白工程独立链接的 BLE 固件。构建需要：

1. Windows 与 TI ARM Code Generation Tools 18.12.2.LTS。
2. `python -m pip install -r tools/requirements.txt`。
3. Node.js 22.18 或更新版本。
4. 本地自行提供固定黄金 HEX `ihopebleepd-2IN13-Factory-Preserved.hex`（SHA-256 `f3cf3ff5f23d0be98b13a03964f11f50d90af9d989d289557031b9d8389b60d1`）和 `CC2640Backup.bin`（SHA-256 `795d57f6ee42045283f793512ad34a38ca6b8e8e24959a8a40f866532170c4f8`）。把文件放在项目根目录；它们因属于原厂/用户设备基线而不随本源码仓库分发。

随后运行：

```powershell
python tools/build.py --compiler E:/ti/ti-cgt-arm_18.12.2.LTS
python tools/validate.py --node E:/nodejs/node.exe
python tools/package_release.py
python tools/verify_release.py
```

构建产物写入 `build/`，发布 ZIP 写入 `dist/`；两处均在 `.gitignore` 中。仅提交源码与许可证，不要提交个人完整设备 BIN、黄金输入文件、编译缓存、发布 ZIP 或本机依赖。当前仓库保留候选 HEX 和绑定它的报告；实物烧写仍须先完整备份并遵守刷写说明。

## 版本归档

`archive/v0.1.0` 至 `archive/v0.1.9` 保留历史源码、测试、文档和展开的上游参考。历史对象文件、旧版 HEX/BIN、旧校验清单和重复上游 ZIP 不纳入 Git；版本报告 JSON 与源码仍保留。历史审计文字中的旧 SHA 只作记录，不表示对应二进制仍在仓库内。

原版 Ink-Tag WebUI：https://solar2ain.github.io/ink-tag/
