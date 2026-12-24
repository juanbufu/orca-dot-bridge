# orca-dot-bridge

在 [Orca](https://github.com/stablyai/orca) 的聊天里直接和你的 ChatGPT dot 对话。

Chat with your ChatGPT dot from an Orca chat. One Python file, no dependencies, no other model in between.

```
Orca 聊天  <- ACP / stdio ->  orca-dot-bridge  <- HTTPS ->  ChatGPT 里 dot 的聊天室
```

> **非官方项目。** 它用的是 Codex 客户端访问 dot 的同一组内部接口，没有公开文档，随时可能变动或失效。
> 桥会以 Codex 客户端的标识发请求，只应在你自己的账号上使用，并自行确认是否符合 OpenAI 的使用条款。
> 与 OpenAI、Orca 均无关联。

## 能做什么

- **双向同步**：在手机、网页或 Codex 里和 dot 聊的内容，会自动出现在打开着的 Orca 聊天里；下次新开聊天，会从上次看到的地方接着补（最多显示最近 20 条）。
- **发文件和图片**：拖进来、粘贴，或者写 `@/路径/文件` 都行，带空格的路径也支持。每条消息最多 10 个，单个不超过 30 MB。
- **收文件和图片**：dot 发来的文件存到 `~/Downloads/dot`，聊天里给出图片或链接。
- **不重发**：网络中断时用同一个编号确认或重试，避免 dot 收到两遍。
- **只点表情也算回复**：dot 只回一个 👍 时，聊天里也会显示。
- Orca 自己的后台提示（夜间记忆整理、机器人之间的邮件等）留在本机，不会发给 dot。

## 安装

需要 macOS（Linux 没有测试过）、Python 3.9+、已用 ChatGPT 账号登录的 Codex，以及一个已经开通的 dot。

```sh
git clone https://github.com/XingjianTian/orca-dot-bridge.git
install -m 755 orca-dot-bridge/orca-dot-bridge ~/.local/bin/orca-dot-bridge
```

然后在 Orca 里挑一个你不用的 ACP 智能体，把它的启动命令改成 `~/.local/bin/orca-dot-bridge` 的完整路径，再用这个智能体新建聊天或 Bot。

更新后，已经打开的聊天要等桥进程重启才会用上新版。

## 设置

都是可选的环境变量：

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `CODEX_HOME` | `~/.codex` | 从这里的 `auth.json` 读取登录信息 |
| `ORCA_DOT_FILES_DIR` | `~/Downloads/dot` | dot 发来的文件存放位置 |
| `ORCA_DOT_STATE_DIR` | `~/.local/share/orca-dot-bridge` | 日志和同步进度 |

## 隐私与安全

- 登录信息只从 Codex 的 `auth.json` 读取，不复制、不写日志，也只发给 `chatgpt.com`。下载跳转到存储服务器时不带登录信息。
- 日志只记运行状态，不记聊天内容和文件名。
- 看起来像密钥或凭据的文件（`.ssh/`、`.env`、`*.pem`、`auth.json` 等）不会上传，聊天里会提示。这只是防手滑，不能代替你自己检查。

## 和 Codex 里相比还差什么

- 你在别处发的消息会以引用形式显示，不是你自己的气泡，因为 Orca 不接受智能体代发的用户消息。
- dot 改写已经发出的消息时，会另起一条显示。
- 不能在 Orca 里引用回复或给 dot 点表情，也看不到「正在输入」。
- dot 发来的自动化等卡片只有文字提示，要到 ChatGPT 或 Codex 里看。

## 测试

```sh
python3 -m unittest discover tests
```

测试用假的聊天室，不联网、不需要登录。

## 许可

[MIT](LICENSE)
