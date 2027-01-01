# PR 自检清单

提交前请确认（CI 会自动复核，全绿后才会进入人工审查）：

## 变更说明
- 改了什么 / 为什么改 / 如何验证（一句话各写清）
- 影响范围：`src/opt/avery/`（GUI 应用）/ `src/usr/local/bin/`（入口与 CLI）/ `src/etc/`（系统配置）/ `scripts/`（构建与工具）/ 文档

## 审查要点自查
- [ ] **正确性**：错误路径有处理（IO/子进程/GTK 回调），不吞异常
- [ ] **安全**：新增 shell 调用用列表参数（`subprocess.run([...])`），含用户输入的路径经 `shlex.quote`；`avery-patch` 的路径校验逻辑未绕过
- [ ] **兼容**：改动 `.desktop`/图标/快捷键时同步了 `scripts/audit.sh` 白名单（如适用）
- [ ] **测试**：修复类 PR 在 `scripts/selfcheck/smoke2b.py` 加了对应断言；新功能有冒烟覆盖
- [ ] **许可**：新文件保留 SPDX 头（见 CONTRIBUTING.md 第 1 节）

## 指标影响（可选，涉及性能/开机时长时填）
- 开机时长 / 内存 / 白板绘制延迟的变化与测量方法

## 证据（粘贴命令输出）
```
# 请粘贴：bash scripts/selfcheck/verify.sh 2>&1 | tail -5
```
