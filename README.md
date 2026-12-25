# orca-dot-bridge

**在 [Orca](https://github.com/stablyai/orca) 里直接和你的 ChatGPT dot 聊天。**

中文 · [English](README.en.md)

> **说明**：这个项目只是我用 Vibe Coding 随手做出来自用的小工具，目前还不算完善，也不保证会持续维护或兼容后续版本变动。不过整体思路和桥接结构还挺清晰的，欢迎直接把这个仓库和思路丢给你自己的 AI Agent，让它按你的环境和需求去改、去定制。

就一个 Python 文件，不用装别的依赖。中间也没有别的模型传话，消息直接发给 dot。

<p align="center">
  <img src="assets/screenshot.png" width="640" alt="在 Orca 里和 dot 聊天，右上角同时弹出 ChatGPT 通知"><br>
  <sub>右上角是 ChatGPT 通知，下面是 Orca 里的回复，两边收到的是同一句话。</sub>
</p>

## 怎么连上的

![原理图：Orca 通过桥连进 dot 的聊天室，和手机、网页、Codex 连的是同一间](assets/how-it-works.svg)

dot 在 ChatGPT 里有自己的聊天室，手机、网页和 Codex 连的都是这一间，这个桥让 Orca 也连进去：

1. Orca 把桥当智能体启动，两边用 ACP 协议传消息。
2. 桥借用你电脑上 Codex 的登录进聊天室，把你的话和文件发过去。
3. 聊天时每隔一两秒到几秒看一眼聊天室，闲久了最长 20 秒，有新消息就带回 Orca，一条一个气泡。

## 能做什么

- 手机上聊到一半，回到 Orca 还能看到刚才的内容，接着聊；支持 ACP `session/load` 静默恢复会话，不再弹出「无法重新打开旧会话」提示。
- 离线积压消息会在回合外按独立气泡补发，附带简短本地时间（如 `[15:12]`），与当前回合的新回复严格分开；默认最多展开最近 5 条（可通过 `ORCA_DOT_MAX_CATCH_UP` 调整），更早的消息仅显示 1 条提示并记录已同步状态防重复。
- 支持本地 `/sync`（或 `/dot-sync`）按需补同步（不转发给 dot、不标已读），并提供可选的 macOS `launchd` 模板，用于在 Orca 回收空闲进程后收到新消息时自动唤醒。
- 图片和文件拖进来就能发，单个不超过 30 MB；dot 发来的文件存在 `~/Downloads/dot`。
- 发送失败会用同一个编号重试，尽量避免断网时 dot 收到两遍。
- 日志不记聊天内容，`.env`、`.ssh` 里的文件和 `*.pem` 这类密钥文件也不会上传。

## 安装

需要准备：macOS、Python 3.9 以上、已登录 ChatGPT 账号的 Codex，还有一个开通好的 dot。

**让 agent 帮你装**，把这句话发给它就行：

> 按照 https://github.com/juanbufu/orca-dot-bridge/blob/main/AGENTS.md 帮我装好 orca-dot-bridge。

**自己装**，在终端里运行：

```sh
git clone https://github.com/juanbufu/orca-dot-bridge.git
mkdir -p ~/.local/bin
install -m 755 orca-dot-bridge/orca-dot-bridge ~/.local/bin/orca-dot-bridge
```

装好后，还要在 Orca 里做两步。

**第一步：让一个智能体改用这个桥**

1. 打开「设置 → 智能体」，找一个平时不用的智能体展开。目前实测可用的是「Qoder CLI 中国版」（Qoder CLI China）。
2. 把「命令」改成 `/Users/你的用户名/.local/bin/orca-dot-bridge`。

改完以后，所有用这个智能体的聊天都会连到 dot，所以别选你平时在用的。

**第二步：新建一个 Orca Bot**

1. 在左侧边栏的「Bots」旁边点 `+`，选「新建 bot」。
2. 名称填 `Dot`，头像和简介随意。
3. 「智能体」选第一步改过的那个，比如「Qoder CLI 中国版」。
4. 点「创建」，Dot 就会出现在 Bots 里。

点开 Dot 打个招呼，它回你就说明连上了。消息会以你的名义发给你真正的 dot，手机上也能看到。

### 可选：Orca 休眠/重启后自动唤醒同步（macOS `launchd`）

Orca 会在聊天空闲约 30 分钟后自动回收后台智能体进程。如果希望手机上聊完后无需手动发消息也能自动拉起同步，可启用仓库里的模板 [contrib/com.juanbufu.orca-dot-bridge.watch.plist.example](contrib/com.juanbufu.orca-dot-bridge.watch.plist.example)：

```sh
sed "s|YOUR_USERNAME|$USER|g" contrib/com.juanbufu.orca-dot-bridge.watch.plist.example \
  > ~/Library/LaunchAgents/com.juanbufu.orca-dot-bridge.watch.plist
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.juanbufu.orca-dot-bridge.watch.plist
```

监控只在「桥进程未运行 + Orca 正在运行 + 聊天室确有新消息」时调用官方 `orca agent send` 发送本地 `/dot-sync` 指令唤醒会话，不会给 dot 发消息，也不会提前标已读。停用可执行 `launchctl bootout "gui/$(id -u)/com.juanbufu.orca-dot-bridge.watch"`。

## 用之前要知道

- 这不是 OpenAI 或 Orca 的官方项目。它走的是 Codex 访问 dot 的内部接口，也用 Codex 客户端的标识发请求，接口一变就可能失效。请只用在自己的账号上，并自行确认是否符合 OpenAI 的使用条款。
- 聊天等待时会看到「正在等待 Qoder CLI 中国版…」之类的字样，这是因为 Orca 目前还没开放新建自定义 ACP 智能体或自定义显示名的官方入口，这个桥是通过命令覆写（`agentCmdOverrides`）借用一个闲置的内置 ACP 槽位（示例用的 `qoder-cn`）接进来的。在 Orca 官方支持自定义 ACP 通道之前，这个显示名暂时没有官方办法改掉，但你可以换成其他平时不用的闲置槽位（不限于 `qoder-cn`）。如果你有强迫症、很介意界面显示别的名字，建议提前知道这点；不推荐去改 Orca 安装包（会破坏应用签名），仓库也不会提供改包脚本。
- 其他设备发来的纯文字不会再贴成「你在别处说」引用；发来的图片/文件或手机语音通话摘要会单独标清楚（通话摘要不会再伪装成 📎 文件）。回合进行中不同步贴这些消息，不会混进 dot 正在回复的内容上方。
- 引用回复、点表情和「正在输入」在 Orca 里暂时用不了。

## 欢迎分享

用着顺手的话，点个 Star 支持一下，或者转给身边也在用 dot 的朋友。想写文章、录视频、做教程介绍它，直接发就行，不用提前问我，带上仓库链接就好。

遇到问题请提 [Issue](https://github.com/juanbufu/orca-dot-bridge/issues)，想一起改也欢迎直接提 PR。改代码前先看下 [AGENTS.md](AGENTS.md)，人和 agent 都适用。

[MIT 许可](LICENSE)
