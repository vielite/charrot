# Parser Format

`bot.py` parses `chat.txt` with these rules:

- A new message starts only when a line matches `HH:MM Name`.
- The first two characters must be digits and the third character must be `:`.
- Everything after the first space is treated as the speaker name.
- All following lines belong to that message body until the next `HH:MM ...` header.
- Blank lines between messages are safe and expected.

## Allowed Speaker Names

Use only these names because they map to Telegram sessions in `bot.py`:

- Jordan
- Kai
- Maya
- Sam
- Leo
- Priya
- Noah
- Lina
- Chris
- Aisha
- Alex
- Bruno

## Safe Content Rules

- Do not leave message bodies empty.
- Do not start a body line with a time-looking string such as `08:10`.
- Prefer short casual messages that resemble a real group chat.
- Keep speaker casing exact so `clients.get(name)` resolves correctly.
