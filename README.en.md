# orca-dot-bridge

**Chat with your ChatGPT dot inside [Orca](https://github.com/stablyai/orca).**

[中文](README.md) · English

One Python file, no extra packages. No other model sits in between, so your messages go straight to your dot.

<p align="center">
  <img src="assets/screenshot.png" width="640" alt="Chatting with a dot in Orca as the same reply arrives in a ChatGPT notification"><br>
  <sub>ChatGPT notification at the top, Orca reply below. Same message, both places.</sub>
</p>

## How it works

![How it works: the bridge connects Orca to your dot's chat room, shared with your phone, the web and Codex](assets/how-it-works.en.svg)

Your dot has its own chat room in ChatGPT. Your phone, the web and Codex all join it. This bridge lets Orca join too.

1. Orca starts the bridge as an agent and talks to it over ACP.
2. The bridge joins with the Codex login already on your computer and sends your messages and files.
3. It checks the room every few seconds (up to 20 seconds when idle) and passes new messages back to Orca, one bubble per message.

## What you get

- **Pick up where you left off.** Start a chat on your phone, and it's waiting when you come back to Orca.
- **Files both ways.** Drop in images and files up to 30 MB each. Files from your dot go into `~/Downloads/dot`.
- **Safe retries.** Retries reuse the same ID, so a failed send shouldn't arrive twice.
- **Privacy.** Logs never store your messages. Files like `.env`, `*.pem` and anything in `.ssh` are not uploaded.

## Install

You need macOS, Python 3.9 or later, Codex signed in with your ChatGPT account, and a dot already set up.

**Let your agent do it.** Send it this:

> Install orca-dot-bridge for me by following https://github.com/juanbufu/orca-dot-bridge/blob/main/AGENTS.md

**Or do it yourself:**

```sh
git clone https://github.com/juanbufu/orca-dot-bridge.git
mkdir -p ~/.local/bin
install -m 755 orca-dot-bridge/orca-dot-bridge ~/.local/bin/orca-dot-bridge
```

Then open Settings → Agents in Orca, expand an agent you don't use, set its command to `/Users/<you>/.local/bin/orca-dot-bridge`, and start a new chat with it. We've tested it with Qoder CLI China.

## Good to know

- This is not an official OpenAI or Orca project. It uses the same internal endpoints as Codex to reach your dot and identifies itself as the Codex client. It can stop working whenever those change. Use it only with your own account, and check that this fits OpenAI's terms.
- Plain text you send from other apps is not quoted into Orca anymore. Files/images and phone call summaries from other devices get a clear label (call summaries no longer show up as a 📎 file), and are only synced between turns so they never land above dot's reply in an active turn.
- Quoted replies, reactions and typing indicators don't work from Orca yet.

## Spread the word

If you like it, leave a star or share it with a friend who uses a dot. Posts, videos and tutorials are welcome too. No need to ask; just link to this repo.

Found a problem? Open an [issue](https://github.com/juanbufu/orca-dot-bridge/issues) or send a pull request. Read [AGENTS.md](AGENTS.md) before changing code, whether you're a person or an agent.

[MIT License](LICENSE)
