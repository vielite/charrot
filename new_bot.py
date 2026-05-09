import time
import random
import sys
from datetime import datetime
from telethon.sync import TelegramClient

# ==== SETTINGS ====
api_id = 35973489
api_hash = '6b1a03afd7caba42685381f7dced3e39'

# PASTE YOUR GROUP LINK HERE (Public link or Username)
group_link = 'https://t.me/bigjanuary009' 

# TEST SETTINGS
TEST_MODE = True  
TEST_TOTAL_DURATION_HOURS = 24 # Now set to 24 hours

accounts = {
    'Renate':            'session_renate',
    'Christine Seitzer': 'session_christine',
    'Markus Dory':       'session_markus',
    'Laura':             'session_laura',
    'David':             'session_david',
    'Sarah':             'session_sarah',
    'Michael':           'session_michael',
    'Jennifer':          'session_jennifer',
    'Chris':             'session_chris',
    'Jessica':           'session_jessica',
}
# ==================

clients = {}
peers = {}

try:
    # 1. Initialize Clients
    for name, session in accounts.items():
        print(f"Connecting {name}...")
        client = TelegramClient(session, api_id, api_hash)
        client.start()
        clients[name] = client
        
        # Resolve group by Link
        try:
            target_peer = client.get_entity(group_link)
            peers[name] = target_peer
            print(f"✅ {name} found the group successfully.")
        except Exception as e:
            print(f"❌ {name} could NOT find group via link: {e}")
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
    total_seconds = TEST_TOTAL_DURATION_HOURS * 60 * 60
    delay_between_messages = total_seconds / len(messages_to_send)

    print(f"Starting test: {len(messages_to_send)} messages over {TEST_TOTAL_DURATION_HOURS} hours.")

    for msg in messages_to_send:
        name = msg['name']
        text = msg['text']
        
        if TEST_MODE:
            # Randomize slightly around the 45s mark so it looks natural
            wait = delay_between_messages + random.uniform(-5, 5)
            print(f"Waiting {wait:.1f}s to send as {name}...")
            time.sleep(max(1, wait))
        else:
            # Real time logic
            target_h, target_m = map(int, msg['time'].split(':'))
            now = datetime.now()
            target_time = now.replace(hour=target_h, minute=target_m, second=0, microsecond=0)
            wait = (target_time - now).total_seconds()
            if wait > 0:
                time.sleep(wait)

        # Send
        c = clients.get(name)
        p = peers.get(name)
        
        if c and p:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] {name}: posting message")
            try:
                c.send_message(p, text)
            except Exception as e:
                print(f"!! Failed to send for {name}: {e}")
        else:
            print(f"!! Skipping {name}: Target group not found for this account.")

except KeyboardInterrupt:
    print("\nStopping script...")
finally:
    print("Closing connections...")
    for c in clients.values():
        c.disconnect()

print("All done.")
