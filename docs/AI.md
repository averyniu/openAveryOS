# Avery AI

## 能做什么
- 对话、写文档、改代码、解释报错。
- **真操作电脑**：读写文件、执行命令、模拟鼠标点击和键盘输入（可后台执行）。
- **生成专属软件**：应用工坊（`avery-forge`）把你的需求变成可运行的 GTK 小程序。
- 所有危险动作（删文件、装软件、改系统设置）执行前会请你确认，命令全程写审计日志。

## 接哪些模型
| 预设 | 接口地址 | 需要 Key |
|---|---|---|
| 豆包（火山方舟） | `https://ark.cn-beijing.volces.com/api/v3` | 是 |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | 是 |
| DeepSeek | `https://api.deepseek.com/v1` | 是 |
| Kimi | `https://api.moonshot.cn/v1` | 是 |
| 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | 是 |
| **Ollama 本地** | `http://127.0.0.1:11434/v1` | 否 |
| LM Studio / vLLM | `http://127.0.0.1:1234/v1` | 否 |

三种入口都一样：图形界面「AI 接入向导」（`avery-ai-wizard`）、设置里的 AI 页、命令行 `avery-ai-setup`。

## 关于 WorkBuddy / 豆包工作 / 千问办公
这三类是**订阅制桌面客户端**，它们不对外提供可供第三方程序调用的本地 API，
系统登录态也是加密的。本项目**不做**"借用客户端登录态"这类变通——那属于绕过服务条款，
也会在客户端更新后立刻失效。

可行且合法的三条路：
1. 你的套餐若附带开放接口（企业版常见），在「AI 接入向导 → 自定义」里填 Base / Key / 模型即可，
   之后手机端订阅、电脑端 Avery AI 都能用同一份额度。
2. 用**本地大模型**顶替日常问答与代码：`ollama pull qwen2.5:3b` 之后完全离线、零费用。
3. 大厂客户端照常在系统里安装使用（它们本身就是 Linux 可用的），Avery AI 与它们并存，各管一段。

## 本地模型最低要求
| 模型 | 体积 | 内存 | 体验 |
|---|---|---|---|
| qwen2.5:0.5b | ~400MB | 2GB | 极快，只能简单问答 |
| qwen2.5:3b | ~2GB | 4GB | 日常问答/改代码够用（推荐） |
| qwen2.5:7b | ~4.7GB | 8GB | 明显更聪明 |

## 配置文件
`~/.config/avery/ai.json`：`base` / `key` / `model` / `temperature` / `allow_shell` / `allow_mouse` 等。
不想让 AI 动鼠标就把 `allow_mouse` 设 `false`。
