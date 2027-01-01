# 参与贡献

## 1. 流程
1. Fork 本仓库，从 `main` 拉分支。
2. 每个源文件必须保留头部两行：
   ```
   Copyright (c) 2026 牛宗瀚Avery
   SPDX-License-Identifier: GPL-3.0-or-later
   ```
   新增文件请把版权行改成你自己的名字 + 同一 SPDX 标识。
3. 提交信息写清"改了什么、为什么"（约定见 docs/CODE-REVIEW.md 第 5 节）。
4. **变更必须走 Pull Request**（纯文档小改除外）。CI 会在 push/PR 时自动跑
   编译、pyflakes、shellcheck、audit.sh 7 项与 smoke2b 断言；全绿后才进入人工审查。
5. 本地兜底（强烈建议，秒级完成）：
   ```
   git config core.hooksPath scripts/git-hooks
   ```
   之后每次 commit 自动检查改动过的文件（编译/pyflakes/shellcheck/SPDX 头）。

## 2. 代码审查

- 审查标准、优先级（🔴🟡💭）、本仓库特有高危区与意见写法：见
  [docs/CODE-REVIEW.md](docs/CODE-REVIEW.md)；
- PR 请按模板自检并粘贴 `verify.sh` 输出；修复类 PR 必须在
  `scripts/selfcheck/smoke2b.py` 加回归断言。

## 3. 贡献者许可（CLA，必须）

本项目实行 **GPL + 商业授权双许可**。为了让商业授权在法律上成立，
提交 PR 即表示你同意以下条款：

1. 你保留自己贡献部分的著作权；
2. 你授予项目作者 **永久、全球范围、非独占、免版税、不可撤销** 的许可，
   允许其以 **GPL-3.0-or-later 及任何其他许可（含商业专有许可）** 使用、修改、再许可、分发你的贡献；
3. 你保证贡献为你原创，或你已取得足够授权提交；
4. 你理解你的贡献会同时以 GPL-3.0-or-later 向公众提供。

不接受以上条款的贡献无法合并（这是双许可项目的通行做法，不是针对个人）。
