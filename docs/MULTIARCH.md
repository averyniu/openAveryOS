# 多架构适配说明（x86_64 / ARM64）

## 运行时自动识别

| 位置 | 作用 |
|---|---|
| `avery-arch`（/usr/local/bin） | 输出规范化架构名（`--name`）、Debian 架构（`--deb`）、JSON（`--json`）、受支持检查（`--check`） |
| `averylib.arch_info()` | Python 面板/适配脚本共用：`arch / deb / bits / family / supported / wine / waydroid` |
| `avery-hwdetect` → `hw.json` | 写入 `arch`、`arch_norm`、`arch_deb`、`arch_supported`，供开机适配使用 |
| `avery-adapt` → `capabilities.json` | `wine_exe` 在非 x86_64 标为 `unsupported`；`waydroid_apk` 仅在 x86_64/aarch64 标为可用 |
| `avery-compat` 兼容层面板 | 运行时读 `platform.machine()`：非 x86_64 禁用 Wine 安装按钮并说明原因；非 x86_64/arm64 禁用 Waydroid |

## 支持矩阵

| 架构 | 桌面/系统脚本 | Wine | Waydroid | 说明 |
|---|---|---|---|---|
| x86_64 / amd64 | ✅ | ✅（Wine 9 实测） | ✅（需 binder） | 当前完整支持；源码与补丁在 Releases |
| aarch64 / arm64 | ✅ 代码级适配 | ❌（未集成 box64/FEX） | ✅（需 binder） | 需在 arm64 Ubuntu 24.04 构建机产出镜像 |
| x86（32 位） | ⚠️ 未适配 | ❌ | ❌ | 不提供 |
| armhf | ⚠️ 未适配 | ❌ | ❌ | 不提供 |

## 构建对应架构镜像

仓库不包含 Ubuntu 24.04 根文件系统基座（每套约 2–4 GB），因此在任何架构上都需要一台该架构的
Ubuntu 24.04 构建机，按 `docs/BUILD.md` 执行同样步骤：

```bash
# 在目标架构的 Ubuntu 24.04 上
avery-hwdetect | grep arch_deb      # 确认 amd64 / arm64
bash scripts/inject.sh build/part30.img src
bash scripts/assemble.sh build/part30.img build/AveryOS.img
bash scripts/make-iso.sh            # 或按 scripts/iso7.sh
```

产物命名建议：`openAveryOS-7.3.0-x86_64.iso` / `openAveryOS-7.3.0-arm64.iso`，
以便在同一个 Release 页面按架构区分下载。
