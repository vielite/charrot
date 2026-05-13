ascii_art = ('''
 _______  __   __  _______  ______    ______    _______  _______
|       ||  | |  ||   _   ||    _ |  |    _ |  |       ||       |
|       ||  |_|  ||  |_|  ||   | ||  |   | ||  |   _   ||_     _|
|       ||       ||       ||   |_||_ |   |_||_ |  | |  |  |   |
|      _||       ||       ||    __  ||    __  ||  |_|  |  |   |
|     |_ |   _   ||   _   ||   |  | ||   |  | ||       |  |   |
|_______||__| |__||__| |__||___|  |_||___|  |_||_______|  |___|
 ''')

import json
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path

from telethon.errors import FloodWaitError, UserAlreadyParticipantError
from telethon.sync import TelegramClient
from telethon.tl.functions.channels import JoinChannelRequest

# ==== SETTINGS ====
ENV_FILE = Path(".env")


def load_env_file():
    if not ENV_FILE.exists():
        return

    for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file()

try:
    api_id = int(os.environ["TELEGRAM_API_ID"])
except KeyError as exc:
    raise RuntimeError("TELEGRAM_API_ID is not set in .env or the environment.") from exc
except ValueError as exc:
    raise RuntimeError("TELEGRAM_API_ID must be a whole number.") from exc

try:
    api_hash = os.environ["TELEGRAM_API_HASH"].strip()
except KeyError as exc:
    raise RuntimeError("TELEGRAM_API_HASH is not set in .env or the environment.") from exc

if not api_hash:
    raise RuntimeError("TELEGRAM_API_HASH cannot be empty.")

DEFAULT_GROUP_LINK = "https://t.me/justfor_Trade"

TEST_MODE = True
TEST_TOTAL_DURATION_HOURS = 24

DEFAULT_USER_COUNT = 12
CONFIG_FILE = Path("bot_config.json")
MAPPINGS_FILE = Path("mappings.txt")
CHAT_FILE = Path("chat.txt")
# ==================


def user_name(index):
    return f"user{index}"


def session_name(rep_name):
    return f"session_{rep_name}"


def account_sort_key(name):
    match = re.fullmatch(r"user(\d+)", name)
    if match:
        return (0, int(match.group(1)))
    return (1, name)


def parse_mapping_line(line):
    if ":" not in line:
        return None

    rep_name, detail = line.split(":", 1)
    rep_name = rep_name.strip()
    detail = detail.strip()
    if not rep_name:
        return None

    display_name = detail
    username = ""
    if "|" in detail:
        parts = [part.strip() for part in detail.split("|")]
        display_name = parts[0].strip()
        for part in parts[1:]:
            key, separator, value = part.partition("=")
            if separator and key.strip().lower() == "username":
                username = value.strip()

    if username.lower() in {"", "(none)", "none", "null"}:
        username = ""
    elif not username.startswith("@"):
        username = f"@{username}"

    return rep_name, {"display_name": display_name, "username": username}


def read_mappings():
    profiles = {}
    if not MAPPINGS_FILE.exists():
        return profiles

    for raw_line in MAPPINGS_FILE.read_text(encoding="utf-8").splitlines():
        parsed = parse_mapping_line(raw_line.strip())
        if parsed:
            rep_name, profile = parsed
            profiles[rep_name] = profile
    return profiles


def write_mappings(profiles):
    lines = []
    for rep_name in sorted(profiles, key=account_sort_key):
        profile = profiles[rep_name]
        username = profile.get("username") or "(none)"
        display_name = profile.get("display_name") or "Unknown"
        lines.append(f"{rep_name}: {display_name} | username={username}")

    MAPPINGS_FILE.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def max_user_index(profiles):
    indexes = []
    for rep_name in profiles:
        match = re.fullmatch(r"user(\d+)", rep_name)
        if match:
            indexes.append(int(match.group(1)))
    return max(indexes) if indexes else 0


def ensure_default_mappings():
    profiles = read_mappings()
    if profiles:
        return profiles

    profiles = {
        user_name(index): {"display_name": "Unknown (not signed in)", "username": ""}
        for index in range(1, DEFAULT_USER_COUNT + 1)
    }
    write_mappings(profiles)
    return profiles


def load_config():
    if not CONFIG_FILE.exists():
        return {"group_link": DEFAULT_GROUP_LINK}

    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print(f"Invalid {CONFIG_FILE}; using default group.")
        return {"group_link": DEFAULT_GROUP_LINK}

    group_link = str(data.get("group_link") or DEFAULT_GROUP_LINK).strip()
    return {"group_link": group_link or DEFAULT_GROUP_LINK}


def save_config(config):
    CONFIG_FILE.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


def display_name_from_user(user):
    parts = [user.first_name or "", user.last_name or ""]
    name = " ".join(part for part in parts if part).strip()
    if name:
        return name
    if user.username:
        return f"@{user.username}"
    return f"id:{user.id}"


def username_from_user(user):
    if not user.username:
        return ""
    return f"@{user.username.lstrip('@')}"


def prompt_int(prompt, minimum=1):
    while True:
        answer = input(prompt).strip()
        try:
            value = int(answer)
        except ValueError:
            print("Please enter a whole number.")
            continue

        if value < minimum:
            print(f"Please enter {minimum} or higher.")
            continue
        return value


def ensure_joined(client, group_link, name):
    try:
        client(JoinChannelRequest(group_link))
        print(f"+ {name} joined the group.")
        time.sleep(random.uniform(5, 10))
    except UserAlreadyParticipantError:
        print(f"OK {name} already in the group.")
    except FloodWaitError as e:
        print(f"Flood wait for {name}: sleeping {e.seconds}s")
        time.sleep(e.seconds)
    except Exception as e:
        print(f"{name} failed to join group: {e}")


def connect_account(rep_name, group_link=None):
    client = TelegramClient(session_name(rep_name), api_id, api_hash)
    client.start()

    me = client.get_me()
    profile = {
        "display_name": display_name_from_user(me),
        "username": username_from_user(me),
    }
    username_note = profile["username"] or "no username"
    print(f"Mapped {rep_name} -> {profile['display_name']} ({username_note})")

    peer = None
    if group_link:
        ensure_joined(client, group_link, rep_name)
        try:
            peer = client.get_entity(group_link)
            print(f"OK {rep_name} resolved the group.")
        except Exception as e:
            print(f"{rep_name} could NOT resolve group: {e}")

    return client, peer, profile


def build_speaker_aliases(profiles):
    aliases = {}

    def add(alias, rep_name):
        alias = alias.strip()
        if alias:
            aliases[alias] = rep_name

    for rep_name, profile in profiles.items():
        add(rep_name, rep_name)
        username = profile.get("username") or ""
        if username:
            add(username, rep_name)
            add(username.lstrip("@"), rep_name)
        display_name = profile.get("display_name") or ""
        if display_name:
            add(display_name, rep_name)

    return aliases


def parse_chat_file():
    messages_to_send = []
    with CHAT_FILE.open("r", encoding="utf-8") as f:
        raw_lines = [line.rstrip() for line in f]

    i = 0
    while i < len(raw_lines):
        line = raw_lines[i]
        if not line.strip() or not (len(line) >= 5 and line[2] == ":"):
            i += 1
            continue

        time_str, name = line.split(" ", 1)
        i += 1
        body_parts = []

        while i < len(raw_lines):
            next_line = raw_lines[i]
            if len(next_line) >= 5 and next_line[2] == ":" and next_line[:2].isdigit():
                break
            body_parts.append(next_line)
            i += 1

        messages_to_send.append({
            "time": time_str,
            "name": name.strip(),
            "text": "\n".join(body_parts).strip(),
        })

    return messages_to_send


def start_bot():
    config = load_config()
    group_link = config["group_link"]
    profiles = ensure_default_mappings()
    aliases = build_speaker_aliases(profiles)
    clients = {}
    peers = {}

    try:
        for rep_name in sorted(profiles, key=account_sort_key):
            print(f"Connecting {rep_name}...")
            try:
                client, peer, profile = connect_account(rep_name, group_link)
            except Exception as e:
                profiles[rep_name] = {
                    "display_name": "Unknown (failed to sign in)",
                    "username": "",
                }
                write_mappings(profiles)
                print(f"Could not sign in {rep_name}: {e}")
                continue

            clients[rep_name] = client
            peers[rep_name] = peer
            profiles[rep_name] = profile
            write_mappings(profiles)

        aliases = build_speaker_aliases(profiles)
        messages_to_send = parse_chat_file()
        if not messages_to_send:
            print("No messages found in chat.txt")
            return

        print(f"Starting test: {len(messages_to_send)} messages over {TEST_TOTAL_DURATION_HOURS} hours.")

        for i, msg in enumerate(messages_to_send):
            name = msg["name"]
            account_name = aliases.get(name, name)
            text = msg["text"]

            if TEST_MODE:
                if i == 0:
                    print("Sending first message immediately.")
                elif i < 3:
                    time.sleep(random.uniform(10, 25))
                else:
                    time.sleep(random.uniform(45, 90))
            else:
                target_h, target_m = map(int, msg["time"].split(":"))
                now = datetime.now()
                target_time = now.replace(hour=target_h, minute=target_m, second=0, microsecond=0)
                wait = (target_time - now).total_seconds()
                if wait > 0:
                    time.sleep(wait)

            c = clients.get(account_name)
            p = peers.get(account_name)
            if c and p:
                try:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] {name} posting via {account_name}")
                    c.send_message(p, text)
                except Exception as e:
                    print(f"!! Failed sending for {name}: {e}")
            else:
                print(f"!! Skipping {name}: no peer for {account_name}")
    except KeyboardInterrupt:
        print("\nStopping script...")
    finally:
        print("Closing connections...")
        for client in clients.values():
            client.disconnect()


def change_group():
    config = load_config()
    print(f"Current group: {config['group_link']}")
    group_link = input("New group link: ").strip()
    if not group_link:
        print("Group unchanged.")
        return

    config["group_link"] = group_link
    save_config(config)
    print(f"Group updated to {group_link}")


def delete_number():
    profiles = read_mappings()
    if not profiles:
        print("No users found in mappings.txt")
        return

    number = prompt_int("Delete which user number? ", minimum=1)
    rep_name = user_name(number)
    if rep_name not in profiles:
        print(f"{rep_name} is not in mappings.txt")
        return

    profiles.pop(rep_name)
    write_mappings(profiles)

    session_base = session_name(rep_name)
    removed = []
    for path in Path(".").glob(f"{session_base}.session*"):
        path.unlink()
        removed.append(str(path))

    print(f"Deleted {rep_name} from mappings.txt")
    if removed:
        print("Removed session files: " + ", ".join(removed))
    else:
        print(f"No {session_base}.session file found.")


def add_users():
    count = prompt_int("How many users do you want to add? ", minimum=1)
    config = load_config()
    profiles = read_mappings()
    start_index = max_user_index(profiles) + 1
    end_index = start_index + count

    for index in range(start_index, end_index):
        rep_name = user_name(index)
        print(f"Adding {rep_name}...")
        try:
            client, _peer, profile = connect_account(rep_name, config["group_link"])
        except Exception as e:
            profile = {"display_name": "Unknown (failed to sign in)", "username": ""}
            print(f"Could not sign in {rep_name}: {e}")
        else:
            client.disconnect()

        profiles[rep_name] = profile
        write_mappings(profiles)

    print(f"Added {count} user(s).")


def print_menu():
    print()
    print("1. Start")
    print("2. Change group")
    print("3. Delete number")
    print("4. Add user(s)")
    print("5. Exit")


def main():
    print(ascii_art)
    while True:
        print_menu()
        choice = input("Choose an option: ").strip()
        if choice == "1":
            start_bot()
        elif choice == "2":
            change_group()
        elif choice == "3":
            delete_number()
        elif choice == "4":
            add_users()
        elif choice == "5":
            print("All done.")
            return
        else:
            print("Choose 1, 2, 3, 4, or 5.")


if __name__ == "__main__":
    main()
