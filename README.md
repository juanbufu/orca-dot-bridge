# orca-dot-bridge

**在 [Orca](https://github.com/stablyai/orca) 里直接和你的 ChatGPT dot 聊天。**

中文 · [English](README.en.md)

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

- 手机上聊到一半，回到 Orca 还能看到刚才的内容，接着聊。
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

## 用之前要知道

- 这不是 OpenAI 或 Orca 的官方项目。它走的是 Codex 访问 dot 的内部接口，也用 Codex 客户端的标识发请求，接口一变就可能失效。请只用在自己的账号上，并自行确认是否符合 OpenAI 的使用条款。
- 其他设备发来的纯文字不会再贴成「你在别处说」引用；发来的图片/文件或手机语音通话摘要会单独标清楚（通话摘要不会再伪装成 📎 文件）。回合进行中不同步贴这些消息，不会混进 dot 正在回复的内容上方。
- 引用回复、点表情和「正在输入」在 Orca 里暂时用不了。

## 欢迎分享

用着顺手的话，点个 Star 支持一下，或者转给身边也在用 dot 的朋友。想写文章、录视频、做教程介绍它，直接发就行，不用提前问我，带上仓库链接就好。

遇到问题请提 [Issue](https://github.com/juanbufu/orca-dot-bridge/issues)，想一起改也欢迎直接提 PR。改代码前先看下 [AGENTS.md](AGENTS.md)，人和 agent 都适用。

[MIT 许可](LICENSE)
