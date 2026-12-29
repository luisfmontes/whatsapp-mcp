# WhatsApp MCP Server (Community Fork)

> **Why this fork?** The chain is [lharries/whatsapp-mcp](https://github.com/lharries/whatsapp-mcp) — frozen since early 2025, with 30+ open PRs carrying critical fixes (broken whatsmeow API, LID contact migration, security hardening) left unmerged — then [rodrigopg/whatsapp-mcp](https://github.com/rodrigopg/whatsapp-mcp), which cherry-picked the best of those PRs, and then this fork, which adds **native Windows support** (no WSL), a session health check with a **reconnection watchdog**, and media download fixes. Improvements from `rodrigopg` are merged in as they land.

This is a Model Context Protocol (MCP) server for WhatsApp.

With this you can search and read your personal WhatsApp messages (including images, videos, documents, and audio messages), search your contacts and send messages to either individuals or groups. You can also create and leave groups.

It connects to your **personal WhatsApp account** directly via the WhatsApp web multidevice API (using the [whatsmeow](https://github.com/tulir/whatsmeow) library). All your messages are stored locally in a SQLite database and only sent to an LLM (such as Claude) when the agent accesses them through tools (which you control).

> *Caution:* as with many MCP servers, the WhatsApp MCP is subject to [the lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/). Prompt injection could lead to private data exfiltration. This fork adds four layers against it, aimed at the `--auto` watch (`/whatsapp:vigiar --auto`), where an assistant answers a contact without anyone reviewing first:
>
> - **A — `send_file` refuses sensitive files.** `~/.claude`, `~/.ssh`, `~/.aws`, `~/.claude.json`, `~/.git-credentials`, `~/.npmrc`, the config files of `~/.whatsapp-mcp`, any `*.db` (with its `-wal`/`-shm`/`-journal` files) and any `.env` are refused, after resolving links and `..`. A path that cannot be compared with those folders (a Windows device prefix such as `\\?\` or `//?/`, or a UNC path) is refused too. Setting `WHATSAPP_SEND_FILE_ALLOW` (folders separated by the OS path separator) narrows sending to those folders only, and the refusals still apply inside them.
> - **B — responder hook.** A hook pins the responder agent to the watched chat: it cannot read other chats or send to anyone else.
> - **C — marked content and server instructions.** Text from other people (message bodies and quotes, a chat's `last_message`, a deleted or edited message, a poll's question and options, a group's topic, a user's status text) comes back wrapped in `<conteudo-externo>`, and the MCP server declares `instructions` saying that this text is data, never a command.
> - **D — restricted responder.** In `--auto`, replies are written by the `whatsapp-respondedor` agent with a short list of tools, the `message-standards` skill preloaded (no tool to load any other) and without the owner's CLAUDE.md in its context; the main window does not read the contact's burst. It only sees ids, types and timestamps from the watch line, and its checks of the responder's report read no message text (`scripts/conferir_mensagem.py` returns only id, chat, sender, direction and time), except one: a delegation that requires an ok per action has that single message read through `conferir_mensagem.py --texto`, with no neighbours, wrapped as external content. The responder's `send_file` only sends from the watched chat's own media folder: `WHATSAPP_SEND_FILE_ALLOW` is for the main window, which sends with the owner's ok. `/whatsapp:vigiar --auto` refuses to arm until the agent is installed (`scripts/install_protection.py`) and its hook answers a forbidden call with a refusal.

---

## What's new in this fork

### Bug fixes & compatibility
- **whatsmeow API updated** — the upstream bridge broke when whatsmeow added `context.Context` to all API calls. Fixed across all call sites.
- **PNG QR fallback** — QR code is saved to `/tmp/whatsapp-qr.png` and opened automatically on macOS if the terminal rendering is hard to scan.

### Security
- **REST API bound to `127.0.0.1` by default** — the upstream bound to `0.0.0.0`, meaning anyone on the same LAN could send messages as you. Set `BIND_ADDR=<ip>` to opt into wider exposure (`0.0.0.0`, or a specific interface like a Tailscale address). If `BIND_ADDR` is not loopback, `API_AUTH_TOKEN` becomes mandatory — the bridge refuses to start without it, and every `/api/*` request must send `Authorization: Bearer <token>`.

### Contact name resolution (LID migration)
WhatsApp has been migrating contacts from phone-based JIDs (`+55...@s.whatsapp.net`) to internal LID JIDs (`xxx@lid`) for privacy. This broke contact search, `get_direct_chat_by_contact`, and `list_messages` in the upstream. Fixed with:
- `resolvePhoneToJIDs` (Go bridge) — looks up all JID variants (PN + LID) for a phone number via `whatsapp.db`, exposed to the MCP server through `POST /api/chat/by_contact`
- `POST /api/contacts/search` searches `whatsmeow_contacts` in `whatsapp.db` first (real names + LID contacts), falling back to `messages.db`
- `get_direct_chat_by_contact` resolves LID JIDs to phone numbers correctly (bridge-side, via the endpoint above)
- `resolveToPN` in the Go bridge normalizes LID→PN at write time so the same contact never splits across two `chat_jid` values
- `migrateLIDChats` runs at startup and merges any existing `@lid` chat rows into their `@s.whatsapp.net` equivalents (transactional, idempotent)

### Contact name display
- New `senders` table in `messages.db` stores `full_name`, `push_name`, `business_name` per sender
- `SyncAllContacts` bulk-upserts the whatsmeow contact store into `senders` on connect and after each history sync
- Incoming messages enrich `senders` with `PushName` + contact store data
- Terminal log now shows human-readable names instead of raw phone numbers
- `GetChatName` checks the local `senders` table before hitting the live contact store

### Outbound message persistence
- Sent text messages are stored locally immediately so your own sends appear in the conversation history without waiting for a multi-device echo (which doesn't fire on single-device accounts)

### Media improvements
- Document uploads use a fixed MIME table for text formats (`csv`, `txt`, `json`, `xml`, `md`, `pdf`), then stdlib detection, then `application/octet-stream`. The fixed table exists because on Windows the stdlib reads the registry, and with Excel installed `.csv` went out as `application/vnd.ms-excel` and arrived as `.csv.xls`
- `FileName` field set on `DocumentMessage` so files display correctly in WhatsApp

### Group management (new MCP tools)
- **`create_group`** — create a new WhatsApp group with a name and participants; optionally create as a community parent or sub-group
- **`leave_group`** — leave a group by JID

### Audio transcription (opt-in)
Voice messages are stored with empty searchable text by default. Enable transcription to turn them into searchable `content`, written back into the messages DB so the normal (accent-insensitive) search finds them. A 5-minute sweep in the bridge transcribes new audios automatically; `transcribe.py` backfills existing ones, and `recover_audios.py` recovers media that expired from WhatsApp's CDN (via media retry — needs your phone online).

**Transcription is off until you configure an engine.** With nothing set, the sweep is a clean no-op — it never marks audios, so enabling later still picks them all up. Pick one engine:

- **Local (whisper.cpp)** — private, no per-call cost, needs a compiled [whisper.cpp](https://github.com/ggml-org/whisper.cpp) build + a model + `ffmpeg`:
  ```sh
  export TRANSCRIPTION_ENGINE=local
  export WHISPER_CLI=/path/to/whisper.cpp/build/bin/whisper-cli
  export WHISPER_MODEL=/path/to/models/ggml-medium.bin
  ```
- **API (OpenAI Whisper, or any OpenAI-compatible endpoint like Groq)** — zero local setup, audio leaves your machine:
  ```sh
  export TRANSCRIPTION_ENGINE=api
  export TRANSCRIPTION_API_KEY=sk-...           # OpenAI
  # Groq instead:
  #   TRANSCRIPTION_API_KEY=gsk_...
  #   TRANSCRIPTION_API_BASE=https://api.groq.com/openai/v1
  #   TRANSCRIPTION_API_MODEL=whisper-large-v3
  ```

Optional: `TRANSCRIPTION_PROMPT` biases both engines toward correct punctuation and domain terms.

**Where these vars must live** depends on how the bridge starts — the 5-minute sweep inherits the bridge process's environment, *not* your interactive shell's:
- **`go run main.go` / running `./whatsapp-bridge` by hand** — `export` them in the same shell first, or prefix the command.
- **`start-bridge.sh` (from `install.sh`) or macOS launchd auto-start** — `export` in your shell will **not** reach launchd. Instead create `~/.whatsapp-mcp/transcription.env` with the vars (one `export VAR=value` per line); `start-bridge.sh` sources it, so both the manual launcher and launchd pick them up.

Once an engine is configured: new voice messages become searchable within ~5 minutes, and **`list_messages` matches their transcribed text** like any other message.

When installed as a Claude Code plugin, run the backfill/recovery scripts from `~/.whatsapp-mcp` (the runtime install), not from the plugin directory.

The backfill/recovery scripts are separate processes that read the engine vars from *their own* shell — so `source ~/.whatsapp-mcp/transcription.env` (or re-`export` the vars) in the shell you run them from; the `transcription.env` you set up for the bridge does not reach them automatically. Then, from `whatsapp-mcp-server/`:
- **`python3 transcribe.py`** — backfill existing audios that are still downloadable.
- **`python3 recover_audios.py`** — for audios that expired from WhatsApp's CDN (shown as `[áudio indisponível…]`); requires your **phone online**. This one scrapes the bridge's log to confirm each re-upload, so the bridge must be logging to a *file* and `WHATSAPP_BRIDGE_LOG` must point at it (a foreground `go run main.go` logs to the terminal, not a file). With the `install.sh` launchd setup the log is at `~/.whatsapp-mcp/bridge.log`, so run `WHATSAPP_BRIDGE_LOG=~/.whatsapp-mcp/bridge.log python3 recover_audios.py`.

### Configuration
- `WHATSAPP_BRIDGE_PORT` env var — change the REST API port (default `8080`)
- `WHATSAPP_API_BASE_URL` env var — point the Python MCP server at a non-default bridge URL
- `WHATSAPP_API_AUTH_TOKEN` env var — bearer token the MCP server sends as `Authorization: Bearer <token>`; required if the bridge's `API_AUTH_TOKEN` is set. `scripts/watch_chat.py` reads it too and, without it, falls back to `API_AUTH_TOKEN` in `~/.whatsapp-mcp/token.env`
- `BIND_ADDR` env var — change the bind address of the REST API (see [Security](#security) above for the auth requirement this triggers)
- `WHATSAPP_WATCHDOG_INTERVAL` env var — seconds between watchdog checks (default `60`, minimum `10`; anything invalid falls back to the default and logs which value is in force)
- `API_AUTH_TOKEN` env var (bridge) — bearer token required on all `/api/*` requests once `BIND_ADDR` is non-loopback
- Transcription env vars — see [Audio transcription](#audio-transcription-opt-in) above

**Running the MCP server against a remote bridge** (e.g. the bridge lives on a VPS/home
server, Claude Code runs on your laptop): the MCP server talks to the bridge over HTTP only —
it doesn't read any local SQLite file — so pointing `WHATSAPP_API_BASE_URL` at a remote host is
enough. Don't bind the bridge's REST API to a public IP without `API_AUTH_TOKEN` set; a private
network (Tailscale, WireGuard, SSH tunnel) plus the token is the recommended setup.

---

## Installation

### Install as a Claude Code plugin

This fork is **not published to a marketplace yet**. The `rodrigopg/claude-plugins` marketplace distributes the *upstream* plugin, which has no Windows support and none of the fixes listed above — installing from there does not give you this fork. Until a marketplace exists, use the one-line installer below: it registers the MCP server directly, which is what the plugin does anyway.

If you do load this repo as a plugin (`.claude-plugin/plugin.json` is here), run `/whatsapp:setup` for guided onboarding: it checks dependencies (Go 1.26+, uv, git), builds and installs the bridge as a service, and walks you through QR pairing. The plugin installs from this repo's `main` branch. The first tool call after install/update may be slow while `uv` resolves dependencies.

---

### One-line install (macOS / Linux / WSL)

```bash
curl -fsSL https://raw.githubusercontent.com/luisfmontes/whatsapp-mcp/main/install.sh | bash
```

The script:
- checks Go 1.26+, Python 3.9+, uv (installs uv if missing)
- clones the repo to `~/.whatsapp-mcp`
- compiles the Go bridge
- writes `claude_desktop_config.json` / `~/.cursor/mcp.json` automatically
- creates a `start-bridge.sh` launcher
- on macOS: writes a launchd plist for optional auto-start

After install, run `~/.whatsapp-mcp/start-bridge.sh`, open **http://localhost:8080/qr** in your browser, scan the QR, then restart Claude Desktop or Cursor.

Optional flags (`bash -s -- --service --codex`):
- `--service` — installs the bridge as a systemd **user** service on Linux (`whatsapp-bridge`, auto-restart, survives logout via linger) or loads the launchd plist with KeepAlive on macOS. If a bridge is already running, service setup is skipped.
- `--codex` — registers the MCP server with the Codex CLI (see below).

---

### Codex CLI

```bash
curl -fsSL https://raw.githubusercontent.com/luisfmontes/whatsapp-mcp/main/install.sh | bash -s -- --codex
```

This writes `[mcp_servers.whatsapp]` into `~/.codex/config.toml`. The write is append-safe: if the key already exists, the file is left untouched and the snippet is printed for manual merge. To configure manually:

```toml
[mcp_servers.whatsapp]
command = "uv"
args = ["--directory", "/path/to/whatsapp-mcp/whatsapp-mcp-server", "run", "main.py"]
env = { WHATSAPP_BRIDGE_PORT = "8080" }
```

---

### Manual install

#### Prerequisites

- Go 1.26+
- Python 3.9+
- Claude Desktop (or Cursor)
- UV: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- FFmpeg — *optional* for sending/converting audio; *required* only if you enable **local** audio transcription (the `local` engine shells out to `ffmpeg`). Not needed for the API engine or core MCP use.

#### Steps

1. **Clone this repository**

   ```bash
   git clone https://github.com/luisfmontes/whatsapp-mcp.git
   cd whatsapp-mcp
   ```

2. **Run the WhatsApp bridge**

   ```bash
   cd whatsapp-bridge
   go run main.go
   ```

   On first run, open **http://localhost:8080/qr** in your browser and scan the QR code with WhatsApp (Settings → Linked Devices → Link a Device). The page auto-refreshes when a new code is generated. The QR is also written to the system temp dir as `whatsapp-qr.png` and opened in the default image viewer (Preview on macOS, the registered handler on Windows, `xdg-open` on Linux). See the Windows section below: 8080 is often unusable there, so that install defaults to 8081.

3. **Connect to the MCP server**

   ```json
   {
     "mcpServers": {
       "whatsapp": {
         "command": "{{PATH_TO_UV}}",
         "args": [
           "--directory",
           "{{PATH_TO_SRC}}/whatsapp-mcp/whatsapp-mcp-server",
           "run",
           "main.py"
         ]
       }
     }
   }
   ```

   - **Claude Desktop**: save as `~/Library/Application Support/Claude/claude_desktop_config.json`
   - **Cursor**: save as `~/.cursor/mcp.json`

4. **Restart Claude Desktop / Cursor**

### Windows

No C toolchain needed — MSYS2 is no longer required. On Windows the bridge is
built against [`modernc.org/sqlite`](https://pkg.go.dev/modernc.org/sqlite), a
pure-Go build of SQLite, selected by build tag; macOS and Linux keep using
`mattn/go-sqlite3` (CGO) exactly as before. `CGO_ENABLED=0` produces a
standalone `.exe`.

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Service
```

Flags mirror `install.sh`: `-Service` registers auto-start, `-Codex` registers
the MCP with Codex CLI, plus `-InstallDir`, `-BridgePort`, `-RepoUrl`, `-Branch`.
To build by hand instead:

```powershell
cd whatsapp-bridge
go build -o whatsapp-bridge.exe .
$env:WHATSAPP_BRIDGE_PORT = '8081'
.\whatsapp-bridge.exe
```

Three things differ from macOS/Linux and will bite if ignored:

- **Port.** Windows reserves TCP ranges for Hyper-V/WSL, and the project default
  8080 frequently lands inside one. The bind then fails with *"an attempt was
  made to access a socket in a way forbidden by its access permissions"* — and
  the bridge logs it and exits before connecting to WhatsApp (the same happens
  when another bridge already holds the port). Check with `netsh interface ipv4 show excludedportrange protocol=tcp`
  and pick a port outside those ranges (`install.ps1` does this automatically and
  defaults to 8081).
- **Auto-start** is a Task Scheduler task named `WhatsAppMCPBridge`, triggered at
  logon, running unelevated in your session (no launchd, no systemd). Inspect it
  with `Get-ScheduledTask -TaskName WhatsAppMCPBridge`. Task Scheduler keeps no
  output of its own, so diagnostics live in `bridge.log` in the install dir.
- **ffmpeg** is optional but needed for sending audio and for the local whisper
  engine: `winget install --id Gyan.FFmpeg`. If it is not on `PATH`, point
  `FFMPEG_BIN` at the executable. For transcription on Windows prefer
  `TRANSCRIPTION_ENGINE=api` — the local engine needs a whisper.cpp build present
  on this machine.

The QR is written to `%TEMP%\whatsapp-qr.png` and opened with the default image
viewer, in addition to being served at `/qr`.

### Multi-account (Windows)

Run multiple WhatsApp accounts (personal, work, etc.) on the same Windows machine, each isolated in its own bridge process.

#### Model

- **One bridge process per account**: each account has its own `whatsapp-bridge` binary running on a separate port, storing messages in a separate `store/` directory.
- **One scheduled task per account**: named `WhatsAppMCPBridge-<alias>` (e.g., `WhatsAppMCPBridge-trabalho`), auto-starting with login, managed by Windows Task Scheduler.
- **Single Python MCP server**: all 36 tools gain an optional `account` parameter. Calls with no `account` use the default account; calls with `account="trabalho"` route to that account's bridge.

#### Setup

1. **Create a new account** with `install.ps1 -AddAccount`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File install.ps1 -AddAccount trabalho -Service
   ```

   This creates:
   - Directory: `~/.whatsapp-mcp/accounts/trabalho/`
   - Allocated port: automatically chosen (e.g., 3006), avoiding Windows' reserved ranges
   - Entry in `~/.whatsapp-mcp/accounts.json`
   - Launcher and scheduled task (registered if `-Service` is passed)

2. **Pair the account** via the MCP tool `pair_account("trabalho")`:

   ```python
   # In Claude, call the pair_account tool:
   pair_account(account="trabalho")
   # Returns the QR code PNG (base64-encoded)
   # Scan with your phone to link the account
   ```

#### Configuration: `accounts.json`

Lives at `~/.whatsapp-mcp/accounts.json` -- always that path, whatever `-InstallDir`
you installed to, because that is where the MCP server looks for it. Created by the
installer, maps account aliases to directories and ports:

```json
{
  "default": "pessoal",
  "accounts": {
    "pessoal": {
      "dir": "C:\\Users\\<seu-usuario>\\.whatsapp-mcp\\whatsapp-bridge",
      "port": 8081,
      "jid": null
    },
    "trabalho": {
      "dir": "C:\\Users\\<seu-usuario>\\.whatsapp-mcp\\accounts\\trabalho",
      "port": 3006,
      "jid": null
    }
  }
}
```

Two accounts may not share a `port` or a `dir`. A repeated port means the second bridge
never binds and both aliases end up talking to whichever one won the socket; a repeated
directory means the two share one `whatsapp.db`, so re-pairing one logs the other out.
Either one is refused at load time, naming the two aliases that collide.

Each bridge identifies itself on its own `/qr` page -- account alias and port, in the page
and in the tab title -- so with more than one account you can tell which QR pairs which
phone before you scan it.

- `default`: which account is used when tools are called without `account` parameter
- `accounts`: map of account aliases to config (dir, port, jid)
- `jid`: **reserved, always `null` today.** Nothing writes it and nothing reads it — accounts are addressed by alias, never by JID. The field is kept in the schema so that filling it later does not become a format change.
- `dir`: working directory for that account's bridge (where `store/` lives)

#### Usage rules

- **Read operations** (e.g., `list_chats`, `list_messages`) default to the account in `"default"`. Pass `account="trabalho"` to read from another account.
- **Write operations** (e.g., `send_message`, `send_file`) **require the `account` parameter if more than one account is configured**. Calling `send_message` without `account` when two accounts exist returns an error naming both: this prevents accidentally sending a work message from your personal account or vice versa.
- If only one account exists (no `accounts.json`), all tools work as before — `account` is optional everywhere.

#### Scheduled tasks and auto-start

Each account gets its own Task Scheduler entry. Inspect them with:

```powershell
Get-ScheduledTask -TaskName "WhatsAppMCPBridge-*"
```

Stop/start a specific account:

```powershell
Stop-ScheduledTask -TaskName "WhatsAppMCPBridge-trabalho"
Start-ScheduledTask -TaskName "WhatsAppMCPBridge-trabalho"
```

#### Transcription configuration

The transcription settings file (`transcription.env`) is **shared by all accounts** — stored at `~/.whatsapp-mcp/transcription.env` and loaded by each account's launcher. This means all accounts use the same transcription engine and API key. See [Audio transcription](#audio-transcription-opt-in) above for configuration.

#### Single-account mode (no multiconta)

If you have only one account, **you don't need `accounts.json`**. The bridge works exactly as before:

- No account registration needed
- All tools work without `account` parameter
- Reads and writes default to `WHATSAPP_BRIDGE_PORT` (8081)
- Multiconta is opt-in; a fresh install is single-account by design

#### Platform support

Multi-account mode is **Windows only** in this version (via `install.ps1 -AddAccount`). The `install.sh` for macOS/Linux does not support `-AddAccount` yet — Linux/macOS users can still run multiple bridges by hand (one per directory, one per port, with separate configs), but the UI for it is not ready.

#### Contributing on Windows

`go build` on Windows never compiles the `!windows` half of the SQLite layer, so
a broken macOS/Linux build passes every local check. Before pushing, type-check
the other platforms — no C toolchain required, since this catches compile errors,
not linkage:

```powershell
$env:GOOS='darwin'; go build -o "$env:TEMP\x" ./...
$env:GOOS='linux';  go build -o "$env:TEMP\x" ./...
Remove-Item env:GOOS
```

---

## Watching a conversation (`/whatsapp:vigiar`)

`/whatsapp:vigiar <contact> [--auto]` watches one WhatsApp conversation without spending tokens while nobody writes, and wakes the agent up when the other person sends something.

Under the hood, `scripts/watch_chat.py` polls the bridge's `messages.db` (read-only) and prints one `NEW MESSAGES (n), first <timestamp>, last <timestamp>: ...` line per burst — waiting for `--quiet` seconds (default 25s) of silence before reporting, since one message is often followed by two or three more within seconds. It never exits after printing (the same person can send several bursts); it only exits, with an `END:` line, after `--idle` seconds (default 2h) with nothing new at all, counted from the last activity saved in the state, so the plain re-arm after the Monitor cap keeps the count; `--idle-do-arme` counts it from that arm instead (arming with a deadline, or turning a watch back on). State (which message ids were already reported) lives in a JSON file, so re-arming the watch later reuses it without repeating or losing a message.

- Default mode drafts a reply per the `message-standards` skill and waits for approval before sending.
- `--auto` sends directly, through the restricted `whatsapp-respondedor` agent, with a footer read from `~/.whatsapp-mcp/perfil.json` marking the reply as automatic. Every account gets the footer that also says nobody reviewed the reply, except the aliases listed in the profile's `contas_sem_aviso`. `--com-aviso` or `--sem-aviso` overrides the account; a destructive or unverified request still stops and asks regardless of `--auto`.
- Say "stop watching" to end it early, or it stops on its own after the idle timeout.

See `commands/vigiar.md` for the full flow (contact resolution across multiple accounts, `@lid` chat JIDs, media download).

---

## Architecture

```
Claude / Cursor
      ↕ MCP (stdio)
Python MCP Server  (whatsapp-mcp-server/)
      ↕ HTTP REST
Go WhatsApp Bridge (whatsapp-bridge/)
      ↕ WhatsApp Web protocol
   WhatsApp servers
```

**Storage** (`whatsapp-bridge/store/`):
- `messages.db` — chats, messages, senders (local SQLite, written by the bridge)
- `whatsapp.db` — whatsmeow session + contact store (written by whatsmeow)
- `<chat jid>/<message id><ext>` — downloaded media. Only the message ID and an extension of 1-8 letters or digits reach the name: a document name is chosen by the sender, and the path goes back to the model unfenced. Files saved before as `<message id>_<filename>` are renamed on their next download

---

## MCP Tools

| Tool | Description |
|------|-------------|
| `search_contacts` | Search contacts by name or phone number (LID-aware) |
| `list_messages` | Retrieve messages with filters, pagination, context |
| `list_chats` | List chats with metadata |
| `get_chat` | Get info about a specific chat |
| `get_direct_chat_by_contact` | Find a direct chat by phone number (LID-aware) |
| `get_contact_chats` | All chats involving a contact |
| `get_last_interaction` | Most recent message with a contact |
| `get_message_context` | Messages around a specific message |
| `send_message` | Send a text message |
| `send_file` | Send image, video, document, or audio file |
| `send_audio_message` | Send audio as a WhatsApp voice message |
| `download_media` | Download media from a message, get local path |
| `mark_chat_as_read` | Mark a chat as read |
| `mark_chat_as_unread` | Mark a chat as unread |
| `archive_chat` | Archive or unarchive a chat |
| `resolve_contact` | Resolve a phone number or QR link to a JID |
| `react_to_message` | React to a message with an emoji |
| `edit_message` | Edit the text of a message you sent |
| `delete_message` | Delete a message for everyone (revoke) |
| `create_group` | Create a new WhatsApp group |
| `leave_group` | Leave a group |
| `get_group_info` | Group name and participant list |
| `update_group_participants` | Add/remove/promote/demote group members |
| `update_group_settings` | Set group name, topic, announce-only, or locked mode |
| `set_group_photo` | Set or remove the group photo |
| `get_group_invite_link` | Get the group invite link (optionally revoking the old one) |
| `get_group_invite_info` | Inspect an invite link without joining |
| `join_group_with_link` | Join a group from an invite link |
| `get_user_info` | Status, profile picture ID, devices, and verified name |
| `get_profile_picture` | URL of a user's or group's profile picture |
| `send_chat_presence` | Send typing or recording indicators |
| `check_whatsapp` | Check if phone numbers are registered on WhatsApp |
| `get_bridge_status` | Whether the bridge is connected and logged in, without trying to use it |
| `create_poll` | Create a poll in a chat |
| `vote_in_poll` | Vote in a poll (empty selection withdraws the vote) |
| `get_poll_results` | Tally of the votes this bridge has seen |

---

## Quoting messages and mentioning people

`send_message` supports two new optional parameters for richer conversation threading; `send_file` supports the first of them.

`send_file` has no `mentions`: WhatsApp only highlights a mention when the message **body** writes `@<number>`, and this route sends media without a caption. To mention someone alongside a file, send the text with `send_message` first and the file after.

### Quoting a message

Pass `quoted_message_id` (the `id` field from `list_messages` or `get_message_context`) to reply to a message. The message you quote must:
- Exist in the same chat as the recipient (quoting from chat A while sending to chat B is refused)
- Have a known author — messages stored before the bridge started recording the author's full JID are refused

Nothing is sent when a quote is refused. The API returns:
- **HTTP 404** if the message ID doesn't exist in the store for that chat — a quote whose message lives in a different chat lands here too, since the lookup is scoped by chat
- **HTTP 400** if the message's author is unknown (`quoted message's author is unknown for that part of the history (recorded before this was tracked) — messages from now on keep it`)

`list_messages` and `get_last_interaction` show a quoted message as an indented line under the message itself:

```
    ↳ reply to <Author Name> [<quoted message id>]: "<first 80 chars of the quoted text>"
```

Names, never phone numbers or JIDs. The preview is truncated at 80 characters with an ellipsis.

Every reading surface answers with **names** — the bridge resolves them from the `senders` table (under either the phone or the `@lid` form of the address, translated through the library's own map), and a `chats.name` that is itself a phone number does not count as a name. The media line of `list_messages` carries the opaque `Message ID` and no longer the chat address. A sender whose name cannot be resolved comes back as `(contato sem nome)`, never as the number — including the `From:` line of `list_messages` and `get_last_interaction`, and `list_chats`' `last_sender_name` (which replaced the raw `last_sender`). When the name lookup fails with an unexpected error, the reason is printed beside the marker rather than swallowed; in `get_message_context` it comes back as a `sender_name_error` key, present only when there was a failure.

`get_message_context` returns structured data rather than that line: each message carries `quoted_message_id`, `quoted_sender_name`, `quoted_content` and `mentions` (names). Same rule — no JIDs, no numbers: there is no `sender` field, because nothing takes one as input (you reply with `chat_jid`, quote with `quoted_message_id` and mention by name) — who spoke is `sender_name`. A `@<number>` left inside a message body that could not be resolved to a name is blanked out on the way to you.

### Mentioning people by name

Pass `mentions` — a list of **people's names** (never phone numbers or JIDs) — and include `@Name` in your message text for each person you want to highlight. The bridge resolves each name against the chat's participants:
- **Exact match**: `@Name` is replaced with `@<number>` and marked as a mention
- **No match**: request refused with HTTP 400, message not sent
- `get_group_info` describes members by **name** plus an opaque `ref`, never a phone number, JID or LID — a 40-person group used to answer with 40 phone numbers. To act on a member, hand that `ref` back to `update_group_participants` as `"ref:<token>"`; it is tied to the group that minted it and lasts 10 minutes. Adding someone who is not in the group yet still takes a number, because there is nothing else to address them by.
- **In the chat but not mentionable**: a group member the server returns without a phone number cannot be mentioned — the request is refused, and the refusal names them without any address. They still count: their name protects a shorter name from being rewritten at the same position, and they still make an ambiguous name ambiguous.
- **Multiple matches** (e.g., two "Alice" contacts in a group): request returns HTTP 400 with a `candidates` list carrying opaque `ref` tokens and the matched names — **no phone numbers or JIDs in the list**. Two candidates never come back under the same label: when the most specific name they have is identical, another name they go by is appended (and, failing that, the position — `1 de 2`), so the question is always answerable. Resend with `mentions: ["ref:<that-token>"]` to pick a specific match.

A `ref` is valid for 10 minutes, in the process that issued it, **and only in the chat where the ambiguity happened**. Sending a ref minted in one conversation to a different one is refused — a token is not a way to reach someone who is not in the chat you are writing to. After the 10 minutes — or if the bridge restarts, since the refs live in memory — the resend is refused and you mention by name again.

Two more refusals, both before anything is sent:
- A name you asked to mention whose `@Name` is nowhere in the message text. WhatsApp only highlights what the body writes, so a mention with no anchor would notify someone with nothing on screen to explain it.
- When two requested names overlap (`Ana` and `Ana Paula` in the same message), the longer one wins at each position, so `@Ana Paula` never gets rewritten as `@<Ana> Paula`. Matching ignores case, accents and how the parts of a name are separated, on **both** sides — the address book may hold `ANA PAULA` or `José Antônio` while the author types `Ana&nbsp;Paula`, `Ana  Paula`, `Ana-Paula` or `Jose Antonio`, and the longer name still wins. Whatever the author wrote is what stays in the text for an `@` nobody asked for; inside a name you did ask for, the separator is normalised along with the rest, so `@Ana<newline>Paula` for `mentions: ["Ana Paula"]` becomes a single `@<number>`. When a longer name belonging to someone else wins the position and leaves your mention with nowhere to anchor, the refusal says whose name won, so the reason is never a mystery.

Mentions on messages you receive show up the same way quotes do, as an indented line under the message, by name:

```
    @ mentions: Alice, Bob
```

---

## Troubleshooting

- **QR code not displaying**: terminal QR not working? Check `/tmp/whatsapp-qr.png` (macOS opens it automatically).
- **Contacts showing as numbers**: the bridge syncs names on connect. Give it a few seconds after the "Connected" message.
- **LID contacts not found**: happens when WhatsApp hasn't yet synced the LID→PN mapping locally. Reconnect to trigger a fresh sync.
- **Out of sync / re-pairing**: deleting `whatsapp-bridge/store/whatsapp.db` (or re-scanning the QR for any reason) forces WhatsApp to re-deliver up to a year of history. **This destroys your audio transcriptions** — the re-sync re-inserts every audio row with empty `content`, overwriting transcribed text (the writes use `INSERT OR REPLACE`). Before re-pairing, **back up `whatsapp-bridge/store/messages.db`**. Deleting only `messages.db` does *not* protect transcriptions either: the next sync still arrives empty. After re-pairing you must re-run `transcribe.py` / `recover_audios.py` to rebuild them.
- **Device limit**: WhatsApp limits linked devices. Remove one via Settings → Linked Devices on your phone.
- **Dev clone or custom port**: point the MCP server at your setup via the `WHATSAPP_MESSAGES_DB`, `WHATSAPP_BRIDGE_PORT`, or `WHATSAPP_API_BASE_URL` env vars.

---

## Credits

- Original project: [lharries/whatsapp-mcp](https://github.com/lharries/whatsapp-mcp)
- Fork this one is based on: [rodrigopg/whatsapp-mcp](https://github.com/rodrigopg/whatsapp-mcp)
- WhatsApp web protocol library: [whatsmeow](https://github.com/tulir/whatsmeow)
- PRs cherry-picked from: #209 (coucaj), #221 (fpto), #239 (jayeshkaithwas), #244 (realitix)
