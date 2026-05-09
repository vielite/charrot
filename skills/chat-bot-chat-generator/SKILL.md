---
name: chat-bot-chat-generator
description: Generate `chat.txt` conversations that are directly compatible with this repo's `bot.py` parser. Use when Codex needs to create, regenerate, or rewrite a topic-based chat log for the Telegram bot, especially when the output must follow the exact `HH:MM Name` block format and only use the speaker names defined in `bot.py`.
---

# Chat Bot Chat Generator

Generate a parser-safe chat log for `bot.py` from a topic.

## Workflow

1. Read [references/format.md](references/format.md) before generating output.
2. Run `python3 scripts/generate_chat.py --topic "<topic>" --output "/absolute/or/relative/path/chat.txt"` to create a complete chat file.
3. If the user wants a different tone or length, rerun with `--messages <count>`.
4. Preview the output and confirm that every message block starts with `HH:MM Name`.

## Output Rules

- Use only the speaker names supported by `bot.py`.
- Keep each header line in the exact form `HH:MM Name`.
- Put the message body on the following line or lines.
- Separate message blocks with a blank line.
- Never start a body line with a time-like prefix such as `07:23`, because `bot.py` will treat it as a new message.

## Resources

- `scripts/generate_chat.py`: Generate a complete topic-based `chat.txt` file.
- `references/format.md`: Exact parser constraints and speaker list derived from `bot.py`.
