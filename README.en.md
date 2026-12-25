# orca-dot-bridge

**Chat with your ChatGPT dot inside [Orca](https://github.com/stablyai/orca).**

[中文](README.md) · English

> **Note:** This is a small tool I vibe-coded for my own use. It's still a bit rough around the edges, and I can't promise ongoing maintenance or compatibility with future version changes. That said, the overall approach and bridge structure are pretty straightforward—feel free to hand this repo straight to your own AI agent and let it adapt and customize it for your setup and needs.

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

- **Pick up where you left off.** Start a chat on your phone, and it's waiting when you come back to Orca. Supports ACP `session/load` to silently resume sessions without triggering the "couldn't reopen its earlier session" warning.
- **Clean catch-up bubbles.** Offline backlog messages are replayed out-of-turn as separate bubbles with a short local timestamp (e.g. `[15:12]`), strictly separated from the current turn's new reply. Expands up to the 5 most recent messages by default (configurable via `ORCA_DOT_MAX_CATCH_UP`) and shows a single deduplicated notice for older ones.
- **On-demand & optional wake sync.** Send `/sync` (or `/dot-sync`) for on-demand catch-up sync without forwarding to your dot or marking messages as read, plus an optional macOS `launchd` template to auto-wake on new messages after Orca reclaims an idle process.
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

Then do two things in Orca.

**Step 1: Point an agent at the bridge**

1. Open Settings → Agents and expand an agent you don't use. We've tested it with Qoder CLI China.
2. Set its command to `/Users/<you>/.local/bin/orca-dot-bridge`.

Every chat that uses this agent will now go to your dot, so don't pick one you rely on.

**Step 2: Create an Orca bot**

1. In the left sidebar, click `+` next to Bots and choose to create a new bot.
2. Name it `Dot`. The avatar and description are up to you.
3. For its agent, pick the one you changed in step 1, such as Qoder CLI China.
4. Create it. Dot now appears under Bots.

Open Dot and say hi. If it replies, you're connected. Messages go to your real dot in your name, so you'll see them on your phone too.

### Optional: auto-wake after Orca idles or restarts (macOS `launchd`)

Orca evicts idle ACP agent processes after about 30 minutes of inactivity. If you want phone replies to sync into Orca automatically even after eviction, install the optional template [contrib/com.juanbufu.orca-dot-bridge.watch.plist.example](contrib/com.juanbufu.orca-dot-bridge.watch.plist.example):

```sh
sed "s|YOUR_USERNAME|$USER|g" contrib/com.juanbufu.orca-dot-bridge.watch.plist.example \
  > ~/Library/LaunchAgents/com.juanbufu.orca-dot-bridge.watch.plist
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.juanbufu.orca-dot-bridge.watch.plist
```

`--wake-check` only triggers when the bridge is not running, Orca is running, and new displayable messages exist in the room. It uses the official `orca agent send` CLI with a local `/dot-sync` command—it never posts to your dot's room and never marks messages read. Unload it anytime with `launchctl bootout "gui/$(id -u)/com.juanbufu.orca-dot-bridge.watch"`.

## Good to know

- This is not an official OpenAI or Orca project. It uses the same internal endpoints as Codex to reach your dot and identifies itself as the Codex client. It can stop working whenever those change. Use it only with your own account, and check that this fits OpenAI's terms.
- You'll see labels like "Waiting for Qoder CLI China…" while waiting for a reply. Orca doesn't have an official way to add a custom ACP agent or set a custom display name yet, so this bridge works by borrowing an unused built-in ACP slot (`qoder-cn` in the example) via command override (`agentCmdOverrides`). Until Orca officially supports custom ACP channels, there's no official way to change that display name—though you can switch to any other unused slot, not just `qoder-cn`. If seeing another name in the UI bothers you, it's worth knowing upfront: we don't recommend modifying the Orca app bundle (it breaks the app signature), and this repo won't provide any patching scripts.
- Plain text you send from other apps is not quoted into Orca anymore. Files/images and phone call summaries from other devices get a clear label (call summaries no longer show up as a 📎 file), and are only synced between turns so they never land above dot's reply in an active turn.
- Quoted replies, reactions and typing indicators don't work from Orca yet.

## Spread the word

If you like it, leave a star or share it with a friend who uses a dot. Posts, videos and tutorials are welcome too. No need to ask; just link to this repo.

Found a problem? Open an [issue](https://github.com/juanbufu/orca-dot-bridge/issues) or send a pull request. Read [AGENTS.md](AGENTS.md) before changing code, whether you're a person or an agent.

[MIT License](LICENSE)
