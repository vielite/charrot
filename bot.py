ascii_art = ('''                                                                                                     
 _______  __   __  _______  ______    ______    _______  _______ 
|       ||  | |  ||   _   ||    _ |  |    _ |  |       ||       |
|       ||  |_|  ||  |_|  ||   | ||  |   | ||  |   _   ||_     _|
|       ||       ||       ||   |_||_ |   |_||_ |  | |  |  |   |  
|      _||       ||       ||    __  ||    __  ||  |_|  |  |   |  
|     |_ |   _   ||   _   ||   |  | ||   |  | ||       |  |   |  
|_______||__| |__||__| |__||___|  |_||___|  |_||_______|  |___|  
 ''')

import time
import random
import sys
from datetime import datetime
from telethon.sync import TelegramClient
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.errors import UserAlreadyParticipantError, FloodWaitError

# ==== SETTINGS ====
api_id = 35973489
api_hash = '6b1a03afd7caba42685381f7dced3e39'

group_link = "https://t.me/justfor_Trade"

TEST_MODE = True
TEST_TOTAL_DURATION_HOURS = 24

accounts = {
    'Jordan': 'session_jordan',
    'Kai': 'session_kai',
    'Maya': 'session_maya',
    'Sam': 'session_sam',
    'Leo': 'session_leo',
    'Priya': 'session_priya',
    'Noah': 'session_noah',
    'Lina': 'session_lina',
    'Chris': 'session_chris',
    'Aisha': 'session_aisha',
    'Alex': 'session_alex',
    'Bruno': 'session_bruno',
}
# ==================

clients = {}
peers = {}

def ensure_joined(client, group_link, name):
    try:
        client(JoinChannelRequest(group_link))
        print(f"➕ {name} joined the group.")
        time.sleep(random.uniform(5, 10))
    except UserAlreadyParticipantError:
        print(f"✔ {name} already in the group.")
    except FloodWaitError as e:
        print(f"⏳ Flood wait for {name}: sleeping {e.seconds}s")
        time.sleep(e.seconds)
    except Exception as e:
        print(f"❌ {name} failed to join group: {e}")

print(ascii_art)

try:
    # 1. Initialize Clients
    for name, session in accounts.items():
        print(f"Connecting {name}...")
        client = TelegramClient(session, api_id, api_hash)
        client.start()
        clients[name] = client

        # Ensure joined
        ensure_joined(client, group_link, name)

        # Resolve group
        try:
            target_peer = client.get_entity(group_link)
            peers[name] = target_peer
            print(f"✅ {name} resolved the group.")
        except Exception as e:
            print(f"❌ {name} could NOT resolve group: {e}")
            peers[name] = None

    # 2. Parse chat.txt
    messages_to_send = []
    with open('chat.txt', 'r', encoding='utf-8') as f:
        raw_lines = [line.rstrip() for line in f]

    i = 0
    while i < len(raw_lines):
        line = raw_lines[i]
        if not line.strip() or not (len(line) >= 5 and line[2] == ':'):
            i += 1
            continue

        time_str, name = line.split(' ', 1)
        i += 1
        body_parts = []

        while i < len(raw_lines):
            next_line = raw_lines[i]
            if len(next_line) >= 5 and next_line[2] == ':' and next_line[:2].isdigit():
                break
            body_parts.append(next_line)
            i += 1

        messages_to_send.append({
            'time': time_str,
            'name': name.strip(),
            'text': '\n'.join(body_parts).strip()
        })

    if not messages_to_send:
        print("No messages found in chat.txt")
        sys.exit()

    # 3. Execution
    print(f"Starting test: {len(messages_to_send)} messages over {TEST_TOTAL_DURATION_HOURS} hours.")

    for i, msg in enumerate(messages_to_send):
        name = msg['name']
        text = msg['text']

        if TEST_MODE:
            if i == 0:
                print("Sending first message immediately.")
            elif i < 3:
                wait = random.uniform(10, 25)
                time.sleep(wait)
            else:
                wait = random.uniform(45, 90)
                time.sleep(wait)
        else:
            target_h, target_m = map(int, msg['time'].split(':'))
            now = datetime.now()
            target_time = now.replace(hour=target_h, minute=target_m, second=0, microsecond=0)
            wait = (target_time - now).total_seconds()
            if wait > 0:
                time.sleep(wait)

        c = clients.get(name)
        p = peers.get(name)

        if c and p:
            try:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] {name} posting")
                c.send_message(p, text)
            except Exception as e:
                print(f"!! Failed sending for {name}: {e}")
        else:
            print(f"!! Skipping {name}: no peer")

except KeyboardInterrupt:
    print("\nStopping script...")

finally:
    print("Closing connections...")
    for c in clients.values():
        c.disconnect()

print("All done.")
