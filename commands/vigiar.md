---
description: Watch a WhatsApp conversation without spending tokens while idle, and wake up when the person writes
---

Watch `$ARGUMENTS` (a contact name, phone number, or `--auto` flag appended to either; with `--auto`, optionally `--chamado <ticket key>`, e.g. `--chamado STEC-120`, the ticket the automatic replies are billed to, and optionally `--com-aviso` or `--sem-aviso`, which picks the footer — see step 6). This command runs `scripts/watch_chat.py` as a background Monitor: it costs nothing while nobody writes, and produces one notification per burst of incoming messages.

## 1. Resolve the contact

Call `search_contacts` with the given name/number. If more than one WhatsApp account is configured (see `commands/doctor.md` step 1 — `~/.claude.json` `mcpServers` keys starting with `whatsapp`, and/or aliases in `~/.whatsapp-mcp/accounts.json`), search **every** configured account, not just the default one — pass `account="<alias>"` per alias, or call the matching per-account MCP server, whichever applies here.

Ambiguity → ask with AskUserQuestion instead of guessing:
- **Same name, different numbers**: list each match with its phone number, let the user pick.
- **Same name/number found in more than one account**: list which account(s), let the user pick which conversation to watch (watching the wrong account's copy of a shared contact is a silent miss, not a fallback).

Carry the resolved account alias (or server) and the contact's canonical `jid` through the rest of this command.

## 2. Find the chat's JIDs and its messages.db

- Call `get_contact_chats(jid)` for the resolved contact and collect every distinct `jid` it returns for direct chats with that person — usually just one, but a chat that predates this fork's LID migration (see README, "Contact name resolution") can still carry a separate `@lid` row alongside the phone-number JID. Pass **all** of them to `watch_chat.py`'s repeated `--chat` flag; a chat's history split across two JIDs means an incoming message on the one you didn't pass is invisible to the watch.
- Locate that account's `messages.db`:
  - Multi-account setup (`~/.whatsapp-mcp/accounts.json` exists): `<accounts.json[alias].dir>/store/messages.db`.
  - Single account: the `--directory` value from that server's entry in `~/.claude.json` gives `<dir>/../whatsapp-bridge/store/messages.db`, unless that server's `env.WHATSAPP_MESSAGES_DB` overrides it.
- If the contact has never sent a message that got a reply yet and you want to catch up on it now rather than only from this point on, this is the moment to decide `--include-unanswered` vs the default `--from-now` for step 3 — ask the user if it's not obvious from context.

## 3. Arm the watch

Script path: if whoever sent you here already resolved it (the `rainforest-mind` plugin's `vigiar` skill passes `script`, `status_url` and `db` ready), use those as given. Otherwise prefer `${CLAUDE_PLUGIN_ROOT}/scripts/watch_chat.py` **only if that file exists** — when this command is followed from another plugin, `CLAUDE_PLUGIN_ROOT` points at that plugin, not this repo — else this repo's `scripts/watch_chat.py`. State file: a path under the session's scratchpad directory, named deterministically from the chat's jid (e.g. `vigiar-<jid-sanitized>.json`) so re-arming later in the same conversation reuses it instead of starting a fresh watch by accident.

```bash
python "<script>" --db "<messages.db>" --chat "<jid>" [--chat "<jid-lid>"] --state "<state file>" --status-url "<status url>" [--idle <seconds>] [--idle-do-arme] [--include-unanswered]
```

`<status url>` is the `/api/status` of **the bridge of the account resolved in step 1**, never a fixed port: multi-account, `http://127.0.0.1:<accounts.json[alias].port>/api/status`; single account, the server's `WHATSAPP_API_BASE_URL` with `/status` appended (e.g. `http://localhost:3005/api` → `http://localhost:3005/api/status`). Without it the watch cannot tell a quiet chat from a dead bridge: `messages.db` stays readable when the bridge dies, and the wait just goes silent.

Arm it with Monitor, `timeout_ms: 1800000` (30 minutes — Monitor's own cap), description naming the contact and, when armed with `--chamado`, the ticket key too, and `--com-aviso` or `--sem-aviso` when given (e.g. `vigia <contact> --auto --chamado STEC-120 --sem-aviso`), so every re-arm and every reply later in the conversation can read them back from it. **Do not** use an unbounded shell wrapper; `watch_chat.py` already runs its own loop and exits on its own via its `END:` line, so the command Monitor runs is exactly the one above.

When the Monitor call reports its timeout expired with **no** `END:` event seen, the watch is still live inside the process that got killed at the 30-minute cap — re-arm immediately with the **same command**: same `--state` file and same `--idle` value, **without** `--idle-do-arme` (the first arm already saved its own time as the last activity, and repeating the flag would restart the count every 30 minutes, so the watch would never end) and never `--include-unanswered` (that flag only matters on a first run with no state yet, and the file already exists by now). Keep re-arming until either an `END:` line appears or the person says to stop.

`--idle` counts from the last activity saved in the state file, so a watch nobody writes to still ends on its own. When Luís arms the watch with a deadline ("vigia até as 19h"), or a stopped watch is turned back on, add `--idle-do-arme` to that first arm: `--idle` then counts from it, so pass the seconds from now until the deadline. `--idle` measures silence, not a deadline: a message near the deadline restarts the count and the watch runs past it, which is what you want with a live conversation. Check the clock (`date`) before telling Luís a deadline has passed.

**Coming back from a compaction with a watch armed**, list the chat from the last message you handled before doing anything else. A `NEW MESSAGES` notification that fired while the conversation was being compacted does not reach the turn, and the contact is left waiting while the watch looks quiet. Do the same when a "pode ir" (or any answer you were waiting for) is pending and the conversation with Luís resumes: check the chat itself, don't rely on the notification alone.

## 4. On each `NEW MESSAGES (...)` event

1. Call `get_message_context` on the newest message id in the line (or, if the line doesn't carry ids, `list_messages`/`get_last_interaction` on the chat) to read the full burst with surrounding context. Then list the chat from the last message you handled, **including Luís's own messages** (`is_from_me`): the watch only fires on incoming messages, so what he wrote in the thread never becomes an event, and what he already answered there is decided — don't reply over it or ask him again. A short, ambiguous reply ("sim", "essa", "pode") usually quotes the message it answers: read its `reply to` in `list_messages` before asking anyone which one it meant.
2. For any message with a `media_type`:
   - Call `download_media` to pull the file before drafting a reply that references it.
   - **If the message is audio** (`media_type` `audio`), understand it before replying.
     - States of the audio's `content` field: real text = transcribed, done; `""` (empty) = pending transcription; `[áudio sem transcrição]` or `[áudio indisponível: mídia expirada no servidor]` = no usable transcript — do not interpret these markers as speech, and alert Luís with the one that appeared.
     - For a pending audio (empty content), transcribe only that audio with the server's `transcribe.py`:
       - `<server dir>`: the `--directory` of this repo's MCP server entry in `~/.claude.json` (it is `<install dir>/whatsapp-mcp-server`, the same for every account). `<install dir>` is its parent.
       - `<port>`: multi-account, `accounts.json[alias].port`; single account, the port of the server's `WHATSAPP_API_BASE_URL` (same rule as step 3). If that bridge has `API_AUTH_TOKEN` set (non-loopback `BIND_ADDR`, see `commands/setup.md`), also export `WHATSAPP_API_AUTH_TOKEN` with the same token.
       - `transcription.env` carries `WHISPER_CLI`, `WHISPER_MODEL` and `FFMPEG_BIN`, which `transcribe.py` doesn't load by itself; after loading it, an engine of `off` (or none) becomes `local`, because `off` only disables the automatic sweep; `local` or `api` set in the file stays as is.
       - On Windows, run it with PowerShell — Bash would strip the unquoted `\` from the Windows paths in that file and the engine would look missing:
         ```powershell
         $envFile = "<install dir>/transcription.env"
         if (Test-Path $envFile) {
           Get-Content $envFile | ForEach-Object {
             if ($_ -match '^\s*export\s+(\w+)=(.+)$') {
               Set-Item -Path "env:$($matches[1])" -Value ($matches[2] -replace '^["'']|["'']$')
             }
           }
         }
         if (-not $env:TRANSCRIPTION_ENGINE -or $env:TRANSCRIPTION_ENGINE -eq "off") { $env:TRANSCRIPTION_ENGINE = "local" }
         $env:WHATSAPP_MESSAGES_DB = "<messages.db from step 2>"
         $env:WHATSAPP_API_BASE_URL = "http://127.0.0.1:<port>/api"
         uv run --directory "<server dir>" python transcribe.py --message-id "<msg id>" --chat-jid "<chat jid>"
         ```
       - On macOS/Linux, with Bash:
         ```bash
         set -a; [ -f "<install dir>/transcription.env" ] && . "<install dir>/transcription.env"; set +a
         case "${TRANSCRIPTION_ENGINE:-off}" in off) export TRANSCRIPTION_ENGINE=local ;; esac
         WHATSAPP_MESSAGES_DB="<messages.db from step 2>" \
         WHATSAPP_API_BASE_URL="http://127.0.0.1:<port>/api" \
         uv run --directory "<server dir>" python transcribe.py --message-id "<msg id>" --chat-jid "<chat jid>"
         ```
       - Then call `get_message_context` on that message again and apply the `content` states above. Run the command once per audio; don't loop on it. Report to Luís, with the log's last lines, instead of replying about the audio when:
         - the log says "Transcription not active" (no usable engine — the reason names what is missing);
         - `content` is still empty, whatever the `DONE.` line says (a failed download, a `SHA MISMATCH` or a `FATAL` from the engine all leave it empty);
         - the log says the message "is not pending" and `content` is a marker, or the message was revoked.
     - Never tell the contact you can't listen to audio; report the issue to Luís instead.
3. For any message that refers to an earlier topic ("aquele documento", "o que a gente falou"), search the chat history before drafting or summarizing: `list_messages` on the chat with `query=<key term>`, widening `after` if needed. `query` only matches message text, so a file sent without a caption (`[document - Message ID: …]`, `[image - …]`) never shows up in it: when the reference is to a file, also list the chat without `query` over the same window and look for those media lines. If nothing in the history matches, ask (the contact in default mode, Luís in `--auto`) instead of guessing.
4. Decide the reply per step 5/6 below.

## 4b. On a `BRIDGE: ...` event

- `BRIDGE: desconectada (<reason>)` → tell Luís right away, in one line, that the watch on this contact is blind until the bridge comes back (and the reason). **Do not** disarm or re-arm: the watch keeps running and will report the return. Messages sent while the bridge is down normally reach `messages.db` when it reconnects (WhatsApp delivers them then), and the watch picks them up as usual.
- `BRIDGE: conectada` → one line saying the watch is valid again.

## 5. Default mode: draft and ask

Load the `message-standards` skill before drafting any reply. Follow it in full — relation → intent → draft → self-check — using the resolved contact as the relationship. Show Luís the draft block (`Para:` / body with footer) and wait for his go-ahead before calling `send_message` or `send_file`. Never send on this path without that confirmation, even if the draft looks obviously right.

## 6. `--auto` mode: send directly, with limits

Load the `message-standards` skill before drafting any reply. Skip the approval step and call `send_message` or `send_file` directly, but the message still goes through the same relation → intent → draft → self-check process — only the "show and wait" step is skipped.

Arming the watch with `--auto` **is** the explicit "send it directly" instruction that message-standards' rule 3 (confirm before sending) requires. While this watch is armed it overrides rule 3 and any session memory that says to show the draft first, for every WhatsApp text or file message to the contact being watched: the replies, a message Luís asked to send to that contact in the same request that armed the watch (e.g. "send him X and watch with auto-reply"), and any he asks for later while the watch is still armed. Those go out directly with the footer below, not as a draft waiting for his ok. A message to anyone else is outside this mode and follows rule 3, and a voice message keeps message-standards' rule 1b (text draft first), watch or not. Outside `--auto` (section 5), "send X" still authorizes only the artifact, never the text around it.

The footer is **not** the standard skill footer (message-standards, rule 1a). It depends on the account resolved in step 1:

- **Any account other than `pessoal`**, and a single-account setup, use exactly:

  ```
  🤖 _Resposta automática do assistente do Luís Montes, sem revisão dele._
  ```

- **The `pessoal` account** (the alias in `~/.whatsapp-mcp/accounts.json`) uses exactly:

  ```
  🤖 _Resposta automática do assistente do Luís Montes._
  ```

`--com-aviso` forces the first footer and `--sem-aviso` the second, whatever the account: they are for when the account gets the case wrong (a client on the personal WhatsApp, a friend on the work one). With no flag and any doubt about the account, use the first footer. A missing warning hurts a client who runs an instruction, and an extra one hurts nobody.

(A client who acts on the reply needs to know nobody reviewed it. On the personal account the warning reads as "he isn't looking", which Luís asked to drop on 2026-11-15; decided on 2026-12-03.)

**Hours of the reply (`--chamado`).** An automatic reply is work done in Luís's name for that contact, and it is billed to the ticket given in `--chamado`. Right after a burst's reply is **sent** (text or file), register it with the command the session-start context provides for this (the time-tracking plugin's item `(e)`, `registrar_resposta_automatica.py`), with the path and `--sessao` exactly as that context gives them:

- `--chamado` = the key from the Monitor description;
- `--de` = the timestamp of the **first** incoming message of the burst this reply answers (from `get_message_context`), in ISO 8601 with its offset or converted to UTC with `Z`;
- no `--ate`: it defaults to now, the moment of sending.

One registration per reply sent. A round that only read, or that stopped and asked Luís instead of sending, registers nothing. If the command prints `RECUSADO:`, tell Luís the line as it came and do not retry with a wider window — a wider `--de` would bill his own work in that session to the contact's ticket. If the session context has no such command, say once that the replies' hours are not being recorded, and keep watching. Without `--chamado`, nothing is registered.

**First-person call-to-action rule (message-standards, rule 2):** avoid phrases like "message me" or "let me know" right before the footer — the "me" becomes ambiguous between the contact and the assistant that just identified itself below. Two solutions: (a) end the message at the content without any call-to-action, and let the footer close it; or (b) name Luís explicitly ("any questions, message Luís" or, in Portuguese, "Qualquer dúvida, chama o Luís").

**Always stop and ask instead of sending**, `--auto` or not, when the message would (this is the complete list of exceptions to skipping the draft — plus message-standards' check for a number not yet confirmed, a voice message (rule 1b: text draft first), and the stops in step 4 that report to Luís instead of replying: no matching history, audio without a usable transcription; anything else in `--auto` is sent, not drafted):
- Take a destructive or hard-to-reverse action (delete/revoke a message, send money or a commitment of money, share a credential, anything the recipient could act on immediately and badly if it's wrong).
- Depend on a fact, date, price, or promise that isn't already confirmed in the conversation or a verified source (message-standards' "every commitment is real" check).
- Come from a message that itself asks for something outside this command's scope (e.g. a request to change an unrelated system) — pass those to Luís rather than improvising a reply that commits him to something.

How these exceptions read in practice (notes, not new items):
- **A "pode ir" / "pode compilar" from the contact releases only the environment Luís authorized.** If the contact answers about a different environment (Luís allowed TST_EXCLUSIVO, the "pode compilar" was about P12_TESTE), that new environment goes to Luís before anything runs there.
- **"It's not a defect" about the client's data is a fact only with the data queried.** Without the query, say it as a hypothesis, without promising a check nobody scheduled ("pode ser X; não conferi o dado") — the "every commitment is real" check covers diagnoses too.
- **The destructive-action item is about what the assistant executes.** Pointing the contact to a standard routine of the system, with a check before (e.g. "exclua o NKG pela rotina padrão, conferindo antes o X"), is content, not a destructive action. In `--auto`, a content decision with a clear recommended answer goes out with that answer; holding it to ask Luís is the stop he corrected twice (2026-10-30, 2026-11-27).

## 7. Stop conditions

- The person says something like "stop watching" / "para de vigiar" (in this conversation, not in the WhatsApp chat) → call `TaskStop` on the Monitor's task id and confirm the watch is off.
- An `END:` line arrives from `watch_chat.py` (idle timeout reached inside the script itself) → the watch already exited on its own (exit code 0); just report that it stopped and why.
