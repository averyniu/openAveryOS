# Avery OS 快捷键

| 组合键 | 功能 |
|---|---|
| Super + A | Avery AI 助手 |
| Super + S | 搜索框 |
| Super + W | 白板 |
| Super + B | 本地工具箱 |
| Super + T | 终端 |
| Super + E | 文件管理器 |
| Super + , | 系统设置 |
| Super + D | 全部应用 |
| Super + L | 锁屏 |
| Shift + Super + S | 区域截图 |
| Super + Print | 截图 |
| Ctrl + Alt + Delete | 注销 / 关机菜单 |

白板内：Ctrl+Z 撤销、Ctrl+Y 重做、F11 全屏、PageUp/PageDown 翻页、Esc 退出全屏。

实现：`src/usr/local/bin/avery-shortcuts`，登录时由 `src/etc/xdg/autostart/zz-avery-shortcuts.desktop` 注册，幂等可重跑。
