#!/usr/bin/env python3

import argparse
import hashlib
import random
import re
from datetime import datetime, timedelta
from pathlib import Path

SPEAKERS = [
    "Jordan",
    "Kai",
    "Maya",
    "Sam",
    "Leo",
    "Priya",
    "Noah",
    "Lina",
    "Chris",
    "Aisha",
    "Alex",
    "Bruno",
]

OPENERS = [
    "yo {topic} is everywhere today",
    "did anyone else see the update about {topic}?",
    "woke up and the whole feed is talking about {topic}",
    "{topic} is moving fast right now",
    "okay I did not expect {topic} to trend this hard",
]

REACTIONS = [
    "same here, I have been following it all morning",
    "I saw that too and it caught me off guard",
    "honestly it escalated faster than I expected",
    "yeah the reactions are all over the place",
    "it definitely feels bigger than yesterday",
]

QUESTIONS = [
    "what do you all think happens next?",
    "are people overreacting or is this actually a big deal?",
    "is anyone here directly involved with this?",
    "do you think this has staying power?",
    "what is the smartest move here?",
]

ANSWERS = [
    "I think it still has room to run",
    "personally I would wait and watch a bit longer",
    "depends on whether the momentum holds through today",
    "the early signal looks strong to me",
    "I would not rush in without more context",
]

DETAILS = [
    "the part that stood out to me was how quickly opinions flipped",
    "the most interesting part is how many people ignored it at first",
    "what surprised me was the speed of the response",
    "I keep seeing mixed takes but the attention is real",
    "the reactions feel split between hype and caution",
]

CLOSERS = [
    "either way I am keeping an eye on {topic}",
    "let's see where {topic} is by tonight",
    "I want to revisit this later once more info comes out",
    "we should check back in after things settle a bit",
    "for now I am just watching closely",
]


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate a bot.py-compatible chat.txt from a topic."
    )
    parser.add_argument("--topic", required=True, help="Topic to build the chat around.")
    parser.add_argument(
        "--output",
        default="chat.txt",
        help="Output file path. Defaults to chat.txt in the current directory.",
    )
    parser.add_argument(
        "--messages",
        type=int,
        default=36,
        help="Number of messages to generate. Defaults to 36.",
    )
    parser.add_argument(
        "--start-time",
        default="07:23",
        help="First message time in HH:MM format. Defaults to 07:23.",
    )
    return parser.parse_args()


def seeded_rng(topic: str) -> random.Random:
    seed = int(hashlib.sha256(topic.strip().lower().encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(seed)


def clean_topic(topic: str) -> str:
    topic = " ".join(topic.split()).strip()
    if not topic:
        raise ValueError("Topic must not be empty.")
    return topic


def sanitize_body(text: str) -> str:
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.match(r"^\d{2}:\d{2}\b", line):
            line = f"- {line}"
        lines.append(line)
    return "\n".join(lines) or "following this closely"


def next_speaker(rng: random.Random, previous: str | None, previous_count: int) -> str:
    choices = SPEAKERS[:]
    if previous and previous_count >= 2 and previous in choices:
        choices.remove(previous)
    return rng.choice(choices)


def build_message_text(topic: str, index: int, total: int, rng: random.Random) -> str:
    stage = index / max(total - 1, 1)
    if index == 0:
        return sanitize_body(rng.choice(OPENERS).format(topic=topic))
    if stage < 0.2:
        template = rng.choice(REACTIONS + QUESTIONS)
    elif stage < 0.6:
        template = rng.choice(DETAILS + QUESTIONS + ANSWERS)
    elif stage < 0.9:
        template = rng.choice(ANSWERS + DETAILS + CLOSERS)
    else:
        template = rng.choice(CLOSERS)

    text = template.format(topic=topic)
    if rng.random() < 0.25:
        addon = rng.choice(
            [
                f"{topic} might keep getting bigger from here",
                f"I still think {topic} has a lot of people guessing",
                f"the conversation around {topic} is not slowing down",
                f"everyone seems to have a different read on {topic}",
            ]
        )
        text = f"{text}\n{addon}"
    return sanitize_body(text)


def build_chat(topic: str, message_count: int, start_time: str) -> str:
    rng = seeded_rng(topic)
    current_time = datetime.strptime(start_time, "%H:%M")
    blocks = []
    previous_speaker = None
    previous_count = 0

    for index in range(message_count):
        speaker = next_speaker(rng, previous_speaker, previous_count)
        if speaker == previous_speaker:
            previous_count += 1
        else:
            previous_count = 1
        previous_speaker = speaker

        text = build_message_text(topic, index, message_count, rng)
        blocks.append(f"{current_time.strftime('%H:%M')} {speaker}\n{text}")
        current_time += timedelta(minutes=rng.randint(1, 4))

    return "\n\n".join(blocks) + "\n"


def main():
    args = parse_args()
    topic = clean_topic(args.topic)
    if args.messages < 1:
        raise ValueError("--messages must be at least 1.")

    content = build_chat(topic, args.messages, args.start_time)
    output_path = Path(args.output)
    output_path.write_text(content, encoding="utf-8")
    print(f"Wrote {args.messages} messages about '{topic}' to {output_path}")


if __name__ == "__main__":
    main()
