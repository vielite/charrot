# Parser Format

`bot.py` parses `chat.txt` with these rules:

- A new message starts only when a line matches `HH:MM Name`.
- The first two characters must be digits and the third character must be `:`.
- Everything after the first space is treated as the speaker name.
- All following lines belong to that message body until the next `HH:MM ...` header.
- Blank lines between messages are safe and expected.

## Allowed Speaker Identifiers

Use identifiers from `mappings.txt` because they map to Telegram sessions in `bot.py`.
New sessions use representative names in this pattern:

- user1
- user2
- user3
- ...

When `mappings.txt` has a real `username=@name` value, `generate_chat.py`
can use that `@name` in headers. `bot.py` resolves `@name` back to the
matching `userN` session at send time.

## Safe Content Rules

- Do not leave message bodies empty.
- Do not start a body line with a time-looking string such as `08:10`.
- Prefer short casual messages that resemble a real group chat.
- Keep speaker identifiers exact so `bot.py` can resolve the correct session.
