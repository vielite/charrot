ascii_art = '''
┏━╸╻ ╻┏━┓┏━┓┏━┓┏━┓╺┳╸
┃  ┣━┫┣━┫┣┳┛┣┳┛┃ ┃ ┃
┗━╸╹ ╹╹ ╹╹┗╸╹┗╸┗━┛ ╹
'''

import argparse
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import generate_chat as chat_generator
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

CONFIG_FILE = Path("bot_config.json")
MAPPINGS_FILE = Path("mappings.txt")
CHAT_FILE = Path("chat.txt")
PID_FILE = Path("charrot.pid")
LOG_FILE = Path("charrot.log")
# ==================

WAKE_LOCK_CMD = "termux-wake-lock"
WAKE_UNLOCK_CMD = "termux-wake-unlock"

RESET = "\033[0m"
BOLD = "\033[1m"
BRIGHT_BLUE = "\033[94m"
ORANGE = "\033[38;5;208m"


def colors_enabled():
    if "NO_COLOR" in os.environ:
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return sys.stdout.isatty() and os.environ.get("TERM", "").lower() != "dumb"


def paint(text, *styles, enabled):
    if not enabled:
        return text
    return f"{''.join(styles)}{text}{RESET}"


def clear_terminal():
    if sys.stdout.isatty():
        print("\033[2J\033[H", end="")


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


def ensure_mappings_for_count(user_count):
    profiles = read_mappings()
    next_index = max_user_index(profiles) + 1
    mappings_added = False

    while len(profiles) < user_count:
        rep_name = user_name(next_index)
        profiles[rep_name] = {
            "display_name": "Unknown (not signed in)",
            "username": "",
        }
        next_index += 1
        mappings_added = True

    if mappings_added:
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


def prompt_int(prompt, minimum=1, default=None):
    while True:
        answer = input(prompt).strip()
        if not answer and default is not None:
            return default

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


def connect_account(rep_name, group_link=None, allow_login=True):
    client = TelegramClient(session_name(rep_name), api_id, api_hash)
    if allow_login:
        client.start()
    else:
        # A detached worker has no terminal, so never let Telethon prompt
        # for a phone number or login code here.
        client.connect()
        if not client.is_user_authorized():
            client.disconnect()
            raise RuntimeError(
                f"{rep_name} is not signed in; run 'Add user(s)' interactively first"
            )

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


def run_sender(user_count, allow_login=True, create_missing=True):
    if user_count < 1:
        print("At least one account is required.")
        return 2

    config = load_config()
    group_link = config["group_link"]
    profiles = read_mappings()

    if create_missing:
        profiles = ensure_mappings_for_count(user_count)
    elif user_count > len(profiles):
        print(
            f"Only {len(profiles)} account(s) are configured in mappings.txt; "
            f"cannot use {user_count}."
        )
        print("Run 'python bot.py' and choose 'Add user(s)' to sign in more accounts.")
        return 2

    selected_accounts = sorted(profiles, key=account_sort_key)[:user_count]
    print("Selected accounts: " + ", ".join(selected_accounts))
    clients = {}
    peers = {}

    try:
        for rep_name in selected_accounts:
            print(f"Connecting {rep_name}...")
            try:
                client, peer, profile = connect_account(
                    rep_name,
                    group_link,
                    allow_login=allow_login,
                )
            except Exception as e:
                current = profiles.get(rep_name, {})
                if not current.get("display_name") or current.get(
                    "display_name", ""
                ).startswith("Unknown"):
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

        active_profiles = {
            rep_name: profiles[rep_name]
            for rep_name in selected_accounts
        }
        aliases = build_speaker_aliases(active_profiles)
        messages_to_send = parse_chat_file()
        if not messages_to_send:
            print("No messages found in chat.txt")
            return 1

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

    return 0


def login_accounts(user_count):
    """Sign in the accounts Start will use, before any background worker starts.

    Missing mappings are created first, then every selected account runs the
    normal interactive Telethon login flow. The detached worker can therefore
    rely on already-authorized session files.
    """
    config = load_config()
    group_link = config["group_link"]
    profiles = ensure_mappings_for_count(user_count)
    selected_accounts = sorted(profiles, key=account_sort_key)[:user_count]
    print("Selected accounts: " + ", ".join(selected_accounts))

    signed_in = []
    for rep_name in selected_accounts:
        print(f"Connecting {rep_name}...")
        client = None
        try:
            client, _peer, profile = connect_account(
                rep_name,
                group_link,
                allow_login=True,
            )
        except Exception as e:
            current = profiles.get(rep_name, {})
            if not current.get("display_name") or current.get(
                "display_name", ""
            ).startswith("Unknown"):
                profiles[rep_name] = {
                    "display_name": "Unknown (failed to sign in)",
                    "username": "",
                }
                write_mappings(profiles)
            print(f"Could not sign in {rep_name}: {e}")
            continue
        else:
            profiles[rep_name] = profile
            write_mappings(profiles)
            signed_in.append(rep_name)
        finally:
            if client is not None:
                client.disconnect()

    return signed_in


def start_bot():
    profiles = read_mappings()
    default_count = len(profiles) or None
    prompt = "How many users do you want to add to the group? "
    if default_count:
        prompt += f"[Enter for all {default_count}] "
    user_count = prompt_int(prompt, minimum=1, default=default_count)

    signed_in = login_accounts(user_count)
    if not signed_in:
        print("No accounts were signed in, so there is nothing to send.")
        return

    if len(signed_in) < user_count:
        print(
            f"{len(signed_in)} of {user_count} account(s) signed in; "
            "the others will be skipped."
        )
    else:
        print(f"All {user_count} account(s) are signed in.")

    answer = input(
        "Run in the background so it keeps sending after you leave Termux? [Y/n]: "
    ).strip().lower()
    if answer in {"n", "no"}:
        run_sender(user_count, allow_login=True, create_missing=False)
    else:
        spawn_worker(user_count)


# ==== BACKGROUND MODE ====

def termux_command_available(name):
    return shutil.which(name) is not None


def acquire_wake_lock():
    if not termux_command_available(WAKE_LOCK_CMD):
        return False
    try:
        subprocess.run(
            [WAKE_LOCK_CMD],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return False
    return True


def release_wake_lock():
    if not termux_command_available(WAKE_UNLOCK_CMD):
        return False
    try:
        subprocess.run(
            [WAKE_UNLOCK_CMD],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return False
    return True


def read_pid():
    try:
        return int(PID_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def pid_alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True

    # A process that exited but has not been reaped yet is a zombie. It still
    # answers os.kill(pid, 0), so check /proc on Linux/Termux and treat it
    # as stopped.
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        if stat.rsplit(")", 1)[1].split()[0] == "Z":
            return False
    except (OSError, IndexError):
        pass

    return True


def looks_like_worker(pid):
    """Best-effort guard against a stale PID that was reused."""
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return True
    return b"_worker" in cmdline


def running_pid():
    pid = read_pid()
    if pid_alive(pid) and looks_like_worker(pid):
        return pid
    if PID_FILE.exists():
        try:
            PID_FILE.unlink()
        except OSError:
            pass
    return None


def rotate_log_if_needed(limit=1_000_000):
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > limit:
            backup = LOG_FILE.with_name(LOG_FILE.name + ".1")
            if backup.exists():
                backup.unlink()
            LOG_FILE.rename(backup)
    except OSError:
        pass


def spawn_worker(user_count):
    existing = running_pid()
    if existing:
        print(f"A background sender is already running (pid {existing}).")
        print("Stop it first with 'python bot.py stop'.")
        return False

    rotate_log_if_needed()

    script = Path(__file__).resolve()
    command = [sys.executable, str(script), "_worker", "--users", str(user_count)]
    environment = dict(os.environ)
    environment["CHARROT_BACKGROUND"] = "1"

    try:
        with LOG_FILE.open("ab") as log:
            process = subprocess.Popen(
                command,
                cwd=os.getcwd(),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                close_fds=True,
                env=environment,
            )
    except OSError as exc:
        print(f"Could not start the background sender: {exc}")
        return False

    PID_FILE.write_text(f"{process.pid}\n", encoding="utf-8")
    print(f"Background sender started (pid {process.pid}).")
    print(f"Log file: {LOG_FILE.resolve()}")
    if termux_command_available(WAKE_LOCK_CMD):
        print("The sender will hold a Termux wake lock while it runs.")
    else:
        print("termux-wake-lock not found; use the Termux notification wake lock instead.")
    print("Check it with 'python bot.py status', stop it with 'python bot.py stop'.")
    return True


def stop_worker():
    pid = running_pid()
    if not pid:
        if PID_FILE.exists():
            try:
                PID_FILE.unlink()
            except OSError:
                pass
        release_wake_lock()
        print("No background sender is running.")
        return

    print(f"Stopping background sender (pid {pid})...")
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass

    deadline = time.time() + 10
    while time.time() < deadline and pid_alive(pid):
        time.sleep(0.2)

    if pid_alive(pid):
        print("Sender did not stop in time; forcing it.")
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        time.sleep(0.2)

    try:
        PID_FILE.unlink()
    except OSError:
        pass
    release_wake_lock()
    print("Stopped.")


def read_last_lines(path, count):
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return handle.readlines()[-count:]
    except OSError:
        return []


def show_status():
    pid = running_pid()
    if pid:
        print(f"Background sender: RUNNING (pid {pid})")
    else:
        print("Background sender: not running")
    print(f"Log file: {LOG_FILE.resolve()}")

    lines = read_last_lines(LOG_FILE, 5)
    if lines:
        print("Last log lines:")
        print("".join(lines), end="" if lines[-1].endswith("\n") else "\n")


def show_logs(count=50):
    lines = read_last_lines(LOG_FILE, count)
    if not lines:
        print(f"No log output yet ({LOG_FILE}).")
        return
    print("".join(lines), end="" if lines[-1].endswith("\n") else "\n")


def _raise_keyboard_interrupt(signum, frame):
    raise KeyboardInterrupt


def worker_main(user_count):
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except AttributeError:
        pass

    signal.signal(signal.SIGTERM, _raise_keyboard_interrupt)
    signal.signal(signal.SIGINT, _raise_keyboard_interrupt)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)

    PID_FILE.write_text(f"{os.getpid()}\n", encoding="utf-8")
    acquire_wake_lock()
    started = datetime.now().isoformat(timespec="seconds")
    print(f"[{started}] CHARROT background sender started (pid {os.getpid()}).")

    try:
        run_sender(user_count, allow_login=False, create_missing=False)
    except KeyboardInterrupt:
        print("\nStopping background sender...")
    finally:
        release_wake_lock()
        try:
            PID_FILE.unlink()
        except OSError:
            pass
        stopped = datetime.now().isoformat(timespec="seconds")
        print(f"[{stopped}] Background sender stopped.")

# ==== END BACKGROUND MODE ====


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


def generate_chat_from_menu(color):
    chat_generator.run_interactive_generator(
        output=str(CHAT_FILE),
        mappings=str(MAPPINGS_FILE),
        color=color,
        api_timeout=900,
        api_retries=2,
    )


def print_menu(color):
    print()
    for option in (
        "1. Start",
        "2. Change group",
        "3. Delete number",
        "4. Add user(s)",
        "5. Generate chat",
        "6. Background status",
        "7. Stop background",
        "8. Exit",
    ):
        print(paint(option, BOLD, BRIGHT_BLUE, enabled=color))


def run_menu():
    color = colors_enabled()
    clear_terminal()
    print(paint(ascii_art, BOLD, ORANGE, enabled=color))
    author_label = paint("author:", ORANGE, enabled=color)
    author_name = paint("vielite", BOLD, ORANGE, enabled=color)
    print(f"{author_label}{author_name}")
    while True:
        print_menu(color)
        prompt = paint("Choose an option: ", BRIGHT_BLUE, enabled=color)
        choice = input(prompt).strip()
        if choice == "1":
            start_bot()
        elif choice == "2":
            change_group()
        elif choice == "3":
            delete_number()
        elif choice == "4":
            add_users()
        elif choice == "5":
            generate_chat_from_menu(color)
        elif choice == "6":
            show_status()
        elif choice == "7":
            stop_worker()
        elif choice == "8":
            print("All done.")
            return
        else:
            print("Choose 1, 2, 3, 4, 5, 6, 7, or 8.")


def build_arg_parser():
    parser = argparse.ArgumentParser(
        prog="bot.py",
        description=(
            "CHARROT Telegram chat automation. Run without arguments for the "
            "interactive menu, or use 'start' to launch a Termux-friendly "
            "background sender."
        ),
    )
    subparsers = parser.add_subparsers(
        dest="command",
        metavar="{start,stop,status,logs,menu}",
    )

    start = subparsers.add_parser(
        "start",
        help="Send chat.txt in a detached background process (or in the foreground).",
    )
    start.add_argument(
        "--users",
        type=int,
        help="Number of accounts to use. Defaults to every account in mappings.txt.",
    )
    start.add_argument(
        "--foreground",
        action="store_true",
        help="Stay attached to this terminal and allow interactive sign-in.",
    )

    subparsers.add_parser("stop", help="Stop the background sender.")
    subparsers.add_parser("status", help="Show whether the background sender is running.")
    logs = subparsers.add_parser("logs", help="Show recent background sender output.")
    logs.add_argument(
        "-n",
        "--lines",
        type=int,
        default=50,
        help="Number of log lines to show. Defaults to 50.",
    )
    subparsers.add_parser("menu", help="Open the interactive menu (default).")

    worker = subparsers.add_parser("_worker", help=argparse.SUPPRESS)
    worker.add_argument("--users", type=int, required=True)
    # argparse still prints SUPPRESS for subparsers, so drop the internal
    # worker entry from the help listing manually.
    subparsers._choices_actions = [
        action for action in subparsers._choices_actions if action.dest != "_worker"
    ]

    return parser


def main(argv=None):
    args = build_arg_parser().parse_args(argv)

    if args.command in (None, "menu"):
        run_menu()
        return

    if args.command == "_worker":
        if args.users < 1:
            print("--users must be 1 or higher.")
            return
        worker_main(args.users)
        return

    if args.command == "stop":
        stop_worker()
        return

    if args.command == "status":
        show_status()
        return

    if args.command == "logs":
        show_logs(max(1, args.lines))
        return

    if args.command == "start":
        if args.users is not None and args.users < 1:
            print("--users must be 1 or higher.")
            return
        profiles = read_mappings()
        user_count = args.users if args.users is not None else len(profiles)
        if user_count < 1:
            print("No accounts found in mappings.txt.")
            print("Run 'python bot.py' and choose 'Add user(s)' first.")
            return
        if user_count > len(profiles):
            print(
                f"Only {len(profiles)} account(s) are configured in mappings.txt; "
                f"cannot use {user_count}."
            )
            print("Run 'python bot.py' and choose 'Add user(s)' to sign in more accounts.")
            return

        if args.foreground:
            run_sender(user_count, allow_login=True, create_missing=True)
        else:
            spawn_worker(user_count)


if __name__ == "__main__":
    main()
