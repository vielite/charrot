```text
 _______  __   __  _______  ______    ______    _______  _______
|       ||  | |  ||   _   ||    _ |  |    _ |  |       ||       |
|       ||  |_|  ||  |_|  ||   | ||  |   | ||  |   _   ||_     _|
|       ||       ||       ||   |_||_ |   |_||_ |  | |  |  |   |
|      _||       ||       ||    __  ||    __  ||  |_|  |  |   |
|     |_ |   _   ||   _   ||   |  | ||   |  | ||       |  |   |
|_______||__| |__||__| |__||___|  |_||___|  |_||_______|  |___|
```

# Telegram Chat Bot Tools

This repo has two scripts:

- `bot.py` runs the Telegram session manager and chat sender.
- `generate_chat.py` builds a `chat.txt` conversation that matches the bot parser.

`bot.py` uses `user1`, `user2`, `user3`, and so on as the representative account names. It stores each account in `mappings.txt` together with the Telegram display name and username when available.

`generate_chat.py` reads `mappings.txt` directly and uses the available speakers when generating chat headers. If a mapping has a real Telegram username, the generator can use the `@username` form in the output.

## Files

- `bot.py`: startup menu, session setup, mapping management, and message sending.
- `generate_chat.py`: AI-assisted `chat.txt` generator.
- `mappings.txt`: account mapping file written by `bot.py`.
- `chat.txt`: generated chat transcript consumed by `bot.py`.
- `bot_config.json`: stores the current group link.

## Usage

### `bot.py`

Run the bot:

```bash
python3 bot.py
```

Menu options:

1. `Start` - ask how many users to add/use, show the selected accounts, connect them, and replay `chat.txt`
2. `Change group` - update the Telegram group link
3. `Delete number` - delete a specific `userN` session and its mapping entry
4. `Add user(s)` - create more `userN` sessions and update `mappings.txt`
5. `Generate chat` - create `chat.txt` through the interactive generator
6. `Exit`

### `generate_chat.py`

The generator is available directly from option 5 in `bot.py`. It reuses the
compact orange CHARROT banner already shown by the bot instead of displaying
separate artwork.

You can still launch its interactive prompts directly:

```bash
python3 generate_chat.py
```

The menu asks for:

1. Chat language
2. Chat topic
3. Duration in hours
4. Number of generated messages

Press Enter at the language prompt to use English, or at the message-count
prompt to generate 36 messages. Colors are enabled automatically in supported
terminals, including Termux.

You can also generate a chat directly with command-line options:

```bash
python3 generate_chat.py --topic "web3 security" --hours 6 --language English --messages 36 --output chat.txt
```

Useful options:

- `--menu` - explicitly launch the interactive generator
- `--no-color` - disable menu colors
- `--topic` - topic for the conversation; required in command-line mode
- `--hours` - duration to spread messages across; required in command-line mode
- `--messages` - number of message blocks to generate
- `--start-time` - first timestamp, defaults to `07:23`
- `--language` - body language, defaults to English
- `--mappings` - alternate mapping file path if needed
- `--print-prompt` - print the prompt and exit without calling the API

Example prompt preview:

```bash
python3 generate_chat.py --topic "security tips" --hours 2 --print-prompt
```

## Mapping Format

`mappings.txt` entries look like this:

```text
user1: Alice Example | username=@aliceexample
user2: Bob Example | username=(none)
```

The `userN` name is the representative name used by the bot. The `username` field is updated when Telegram provides a username for that account.
