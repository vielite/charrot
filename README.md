# CHARROT

```text
┏━╸╻ ╻┏━┓┏━┓┏━┓┏━┓╺┳╸
┃  ┣━┫┣━┫┣┳┛┣┳┛┃ ┃ ┃
┗━╸╹ ╹╹ ╹╹┗╸╹┗╸┗━┛ ╹
```

**Author:** vielite

CHARROT is a Termux-friendly Telegram chat automation tool. It manages
multiple Telethon account sessions, generates topic-based conversations with
the NVIDIA API, and replays `chat.txt` into a configured Telegram group.

The terminal interface uses a compact orange banner, blue menu options, and
one integrated workflow for account management, chat generation, and sending.

## Features

- Manage multiple Telegram accounts as `user1`, `user2`, and so on.
- Store account display names and usernames in `mappings.txt`.
- Join or resolve a configured Telegram group for each selected account.
- Generate parser-compatible chats from a language, topic, duration, and
  message count.
- Use Telegram usernames in generated message headers when available.
- Retry temporary NVIDIA API timeouts and dropped connections.
- Run through the main menu or use the generator as a standalone CLI.

## Requirements

- Python 3.10 or newer
- A Telegram API ID and API hash
- An NVIDIA API key for AI chat generation
- Internet access

The only third-party Python dependency is Telethon.

## Install on Termux

```bash
pkg update
pkg install python git
git clone https://github.com/vielite/charrot.git
cd charrot
python -m pip install -r requirements.txt
```

If the repository is already downloaded:

```bash
cd ~/charrot
python -m pip install -r requirements.txt
```

## Configuration

Create a `.env` file in the project directory:

```env
TELEGRAM_API_ID=your_telegram_api_id
TELEGRAM_API_HASH=your_telegram_api_hash
NVIDIA_API_KEY=your_nvidia_api_key
```

An optional NVIDIA model override can also be configured:

```env
NVIDIA_MODEL=meta/llama-3.1-70b-instruct
```

Do not commit or share `.env` or any `session_userN.session` files. They
contain credentials or authenticated Telegram session data.

The selected Telegram group is stored in `bot_config.json`. Use the
`Change group` menu option to set a public username, public link, or accessible
invite link.

## Run

```bash
python bot.py
```

The terminal is cleared at startup and the compact orange CHARROT banner is
shown once.

### Main menu

1. `Start` — ask how many accounts to use, display the selected `userN`
   accounts, connect them, and replay `chat.txt`.
2. `Change group` — update the Telegram group link.
3. `Delete number` — remove a specific mapping and its session files.
4. `Add user(s)` — sign in additional accounts and update `mappings.txt`.
5. `Generate chat` — run the integrated AI chat generator and overwrite
   `chat.txt` after successful generation.
6. `Exit` — close the program.

When Start requests an account count, CHARROT selects the lowest-numbered
available mappings and prints their exact names before connecting. If more
accounts are requested than currently exist, new `userN` mapping slots are
created and Telethon requests their sign-in details.

## Recommended Workflow

1. Run `python bot.py`.
2. Choose `Change group` and configure the destination group.
3. Choose `Add user(s)` to sign in the required Telegram accounts.
4. Choose `Generate chat` and provide the requested conversation settings.
5. Review `chat.txt`.
6. Choose `Start`, enter the number of accounts to use, and confirm the
   printed account selection.

Only accounts that can access the configured group can resolve it and send
messages.

## Integrated Chat Generator

Choose `5. Generate chat` from the main menu. The generator uses the existing
CHARROT banner and asks for:

1. Chat language — accepts any non-empty language string; defaults to
   `English`.
2. Chat topic — required.
3. Duration in hours — accepts positive whole or decimal values.
4. Number of messages — accepts `1` through `50`; defaults to `36`.

The generator reads available speakers from `mappings.txt`, calls the NVIDIA
chat-completions endpoint, validates the returned message headers, and writes
the completed conversation to `chat.txt`.

The default model is:

```text
meta/llama-3.1-70b-instruct
```

## Standalone Generator

The generator can still be launched without `bot.py`. It displays its prompts
without separate ASCII artwork:

```bash
python generate_chat.py
```

Command-line mode remains available:

```bash
python generate_chat.py \
  --topic "bnb token" \
  --hours 6 \
  --language English \
  --messages 36 \
  --output chat.txt
```

Useful options:

- `--menu` — explicitly launch interactive mode.
- `--no-color` — disable generator colors.
- `--topic` — required in command-line mode.
- `--hours` — required in command-line mode.
- `--messages` — message count from 1 through 50.
- `--start-time` — first timestamp; defaults to `07:23`.
- `--language` — message language; defaults to English.
- `--mappings` — use an alternate mapping file.
- `--model` — override the NVIDIA model.
- `--print-prompt` — preview the generated API prompt without calling the API.
- `--api-timeout` — request timeout in seconds; defaults to 180.
- `--api-retries` — API attempt count; defaults to 3.

Example prompt preview:

```bash
python generate_chat.py \
  --topic "security tips" \
  --hours 2 \
  --print-prompt
```

## Files

| File | Purpose |
| --- | --- |
| `bot.py` | Main menu, account management, group connection, and chat sender |
| `generate_chat.py` | Interactive and command-line AI chat generator |
| `.env` | Telegram and NVIDIA credentials |
| `bot_config.json` | Current Telegram group link |
| `mappings.txt` | `userN` account names, display names, and usernames |
| `chat.txt` | Conversation generated for and consumed by `bot.py` |
| `session_userN.session` | Authenticated Telethon session for a Telegram account |
| `requirements.txt` | Python dependencies |

## Mapping Format

`mappings.txt` entries use this format:

```text
user1: Alice Example | username=@aliceexample
user2: Bob Example | username=(none)
```

The `userN` identifier maps a chat speaker to the corresponding Telethon
session. When an account has a Telegram username, generated headers may use
the `@username` form instead.

## Chat Format

Each message block in `chat.txt` must contain a timestamp and speaker header,
followed by the message body:

```text
07:23 user1
Morning everyone

07:31 @aliceexample
Has anyone checked BNB today?
```

Rules:

- Header lines must use `HH:MM Speaker`.
- Message bodies must not be empty.
- Blocks are separated by a blank line.
- Body lines must not begin with a timestamp-like `HH:MM` prefix.
- Speakers must resolve to accounts in `mappings.txt`.

## Timing Mode

This checkout currently has `TEST_MODE = True` in `bot.py`. In test mode, the
first message is sent immediately and later messages use short randomized
delays instead of waiting for their exact `chat.txt` timestamps.

Set `TEST_MODE = False` only when exact timestamp-based sending is intended.
Review the schedule before starting because timestamps that have already
passed are not delayed until the next day.

## Terminal Colors

Colors are enabled automatically when output is connected to a supported
terminal such as Termux.

Disable colors:

```bash
NO_COLOR=1 python bot.py
```

Force colors:

```bash
unset NO_COLOR
FORCE_COLOR=1 python bot.py
```

## Troubleshooting

### No users found

Choose `Add user(s)` from `bot.py` and complete at least one Telegram sign-in
before generating a chat.

### NVIDIA connection closes unexpectedly

The generator retries temporary timeouts and connection aborts automatically.
For an unstable connection, increase the limits:

```bash
python generate_chat.py \
  --topic "xauusd" \
  --hours 6 \
  --api-retries 6 \
  --api-timeout 300
```

If failures continue, test a different Wi-Fi or mobile network and check
whether a VPN, private DNS service, or firewall is interrupting the request.

### Group cannot be resolved

Confirm that the selected account has already joined the group or has a valid
invite. Private-group access still depends on Telegram membership and invite
permissions.

## Responsible Use

Use CHARROT only with accounts you control and in groups where automation is
permitted. Respect participant consent, Telegram rate limits, group rules, and
applicable anti-spam policies.
