# Guidelines for agents

`orca-dot-bridge` is one Python script. Orca runs it as an ACP agent to relay messages between an Orca chat and the user's ChatGPT dot.

- Installing: read [Install](#install).
- Changing code: read [How a message travels](#how-a-message-travels), then [Rules](#rules).

## Install

1. Check that Python is 3.9 or later and `~/.codex/auth.json` exists. Never read, print, or copy that file. If missing, ask the user to sign in to Codex with ChatGPT.
2. Install the script:

   ```sh
   git clone https://github.com/juanbufu/orca-dot-bridge.git
   mkdir -p ~/.local/bin
   install -m 755 orca-dot-bridge/orca-dot-bridge ~/.local/bin/orca-dot-bridge
   ~/.local/bin/orca-dot-bridge --version
   ```

3. Ask the user which unused Orca agent to replace. This affects every chat with that agent. Qoder CLI China is tested. Some agents ignore the custom command in chats.
4. Ask the user to open Settings → Agents in Orca, expand that agent, and set its command to the script's absolute path. Do not modify Orca's files.
5. Have the user create an Orca bot: click `+` next to Bots in the sidebar, create a new bot, name it `Dot`, and pick the agent from step 3. Dot then appears under Bots.
6. Have the user open that bot and send the first message. Anything you send reaches their real dot in their name.

To update: pull, run `install` again, and stop the old bridge process while the chat is idle. Orca starts the new version on the next message. If something fails, check `~/.local/share/orca-dot-bridge/bridge.log`.

## How a message travels

```mermaid
sequenceDiagram
    participant O as Orca
    participant B as Bridge
    participant R as Dot's room
    O->>B: session/prompt
    B->>R: Fetch anything missed
    B->>B: Remove Orca's own context, find attachments
    B->>R: Upload files, then post the message
    loop Until the dot has been quiet for 6 seconds
        B->>R: Fetch new messages
        B-->>O: agent_message_chunk, one messageId per message
    end
    B-->>O: end_turn
    Note over B,R: Between turns, keep checking every 3 to 20 seconds
```

| Where in `orca-dot-bridge` | What it does |
| --- | --- |
| `http`, `authed`, `api` | Requests and auth |
| `Room` | Dot room: read, send, upload, download |
| `read_prompt` | Parses an Orca prompt into text and files |
| `Session.sync` | Shows new messages in Orca (capped catch-up outside turns, with local timestamps) |
| `Session.take_turn` | Holds pre-turn backlog aside, sends one message, waits for reply, then flushes backlog out-of-turn |
| `handle` | Handles Orca's ACP calls (`initialize`, `session/new`, `session/load`, `session/resume`, `session/prompt`, `/sync`) |
| `run_wake_check` | Optional `--wake-check` one-shot monitor for `launchd` (read-only room poll + `orca agent send`) |

The room API has no public documentation. Reference the open-source Codex client: [`codex-rs/tui/src/dot`](https://github.com/openai/codex/tree/main/codex-rs/tui/src/dot).

## Rules

**Protect the user**

- Send credentials only to `chatgpt.com`; never follow redirects with them.
- Never refresh the Codex login. Codex owns it, and refreshing here could sign the user out.
- Never log message text, file names, or credentials.
- Never test against a real dot without asking the user. Tests use a fake room.

**Keep the chat correct**

- Set `messageId` on every `agent_message_chunk`, and emit offline catch-up outside active `session/prompt` turns so Orca never merges backlog into a turn's reply block.
- Advertise `loadSession: true` and handle `session/load` / `session/resume` without replaying old history, starting `follow()` only after responding.
- Reuse the same `request_id` on retry. A new ID can deliver the message twice.
- On first run, start from now; do not replay old messages.
- Mark messages as read only around a turn. Otherwise the user's phone stops showing them as unread.
- If `MEMORY.md` cannot be read during Orca's memory tidy-up, reply with nothing. Orca overwrites the user's file with the reply.
- Write only JSON-RPC to stdout.

**Keep it small**

- One file, standard library only, Python 3.9 compatible.
- Fix the cause and add a test that fails without the fix.

## Before you open a pull request

```sh
python3 -m unittest discover tests
```

Tests need no network or login. Check your diff for tokens, room IDs, email addresses, and home folder paths. If you change what users see, update both READMEs.
