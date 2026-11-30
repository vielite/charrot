#!/usr/bin/env python3

import argparse
import hashlib
import http.client
import json
import os
import random
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ENV_FILE = ".env"
NVIDIA_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_NVIDIA_MODEL = "moonshotai/kimi-k3.1-pro"

MAX_MESSAGES = 50

DEFAULT_MAPPINGS_FILE = "mappings.txt"
DEFAULT_API_TIMEOUT = 180
DEFAULT_API_RETRIES = 3
DEFAULT_LANGUAGE = "English"
DEFAULT_MESSAGE_COUNT = 36

RESET = "\033[0m"
BOLD = "\033[1m"
BRIGHT_RED = "\033[91m"
BRIGHT_GREEN = "\033[92m"
BRIGHT_YELLOW = "\033[93m"
BRIGHT_MAGENTA = "\033[95m"
BRIGHT_CYAN = "\033[96m"
BRIGHT_WHITE = "\033[97m"

CHAT_INSTRUCTIONS = """You generate Telegram group chat logs for a parser.

Return only the final chat.txt content. Do not include markdown fences, notes,
headings, explanations, numbering, or extra text.

The format is strict:

07:23 @username
message body

07:24 user1
message body

Rules:
- Use exactly the provided header lines, in exactly the provided order.
- Each message block must start with one header line in the form HH:MM Speaker.
- Put the message body on the next line or lines.
- Separate message blocks with one blank line.
- Never leave a message body empty.
- Never start a body line with a time-looking prefix such as 08:10.
- Use only the speaker identifiers already present in the provided headers.
- Keep the conversation casual and realistic, like a group chat.
- Keep most messages short. A few can be two lines if natural.
- Add a few natural emojis to some message bodies, but not every message.
- Never put emojis in header lines.
- The conversation must stay on the requested topic.
- The timestamps are already spread across the requested duration; do not change them.
"""


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Generate a bot.py-compatible chat.txt using an interactive menu "
            "or command-line options."
        )
    )
    parser.add_argument(
        "--menu",
        action="store_true",
        help="Open the interactive generator menu. This happens automatically with no options.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable colors in the interactive menu.",
    )
    parser.add_argument("--topic", help="Topic to build the chat around.")
    parser.add_argument(
        "--hours",
        type=float,
        help="Total duration to spread the messages across, in hours.",
    )
    parser.add_argument(
        "--output",
        default="chat.txt",
        help="Output file path. Defaults to chat.txt in the current directory.",
    )
    parser.add_argument(
        "--messages",
        type=int,
        help=(
            f"Number of messages to generate. Defaults to "
            f"{DEFAULT_MESSAGE_COUNT}. Maximum is {MAX_MESSAGES}."
        ),
    )
    parser.add_argument(
        "--start-time",
        default="07:23",
        help="First message time in HH:MM format. Defaults to 07:23.",
    )
    parser.add_argument(
        "--language",
        help=f"Language to use for message bodies. Defaults to {DEFAULT_LANGUAGE}.",
    )
    parser.add_argument(
        "--mappings",
        default=DEFAULT_MAPPINGS_FILE,
        help=f"Mapping file written by bot.py. Defaults to {DEFAULT_MAPPINGS_FILE}.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help=f"NVIDIA model id. Defaults to {DEFAULT_NVIDIA_MODEL}.",
    )
    parser.add_argument(
        "--print-prompt",
        action="store_true",
        help="Print the AI prompt and exit without calling the API.",
    )
    parser.add_argument(
        "--api-timeout",
        type=float,
        default=DEFAULT_API_TIMEOUT,
        help=f"Seconds to wait for each AI API request. Defaults to {DEFAULT_API_TIMEOUT}.",
    )
    parser.add_argument(
        "--api-retries",
        type=int,
        default=DEFAULT_API_RETRIES,
        help=f"Number of AI API attempts before failing. Defaults to {DEFAULT_API_RETRIES}.",
    )
    args = parser.parse_args()
    generation_options_supplied = any(
        value is not None
        for value in (args.topic, args.hours, args.language, args.messages)
    )
    args.interactive = args.menu or not generation_options_supplied

    if not args.interactive:
        missing = []
        if args.topic is None:
            missing.append("--topic")
        if args.hours is None:
            missing.append("--hours")
        if missing:
            parser.error(
                f"{' and '.join(missing)} required in command-line mode; "
                "run without generation options to use the menu"
            )

    return args


def colors_enabled(disabled: bool = False) -> bool:
    if disabled or "NO_COLOR" in os.environ:
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return sys.stdout.isatty() and os.environ.get("TERM", "").lower() != "dumb"


def paint(text: str, *styles: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"{''.join(styles)}{text}{RESET}"


def prompt_prefix(label: str, default: str | None, color: bool) -> str:
    marker = paint("(~)", BOLD, BRIGHT_GREEN, enabled=color)
    prompt_label = paint(label, BRIGHT_CYAN, enabled=color)
    default_text = ""
    if default is not None:
        default_text = " " + paint(f"[{default}]", BRIGHT_YELLOW, enabled=color)
    colon = paint(":", BRIGHT_MAGENTA, enabled=color)
    return f"{marker} {prompt_label}{default_text}{colon} "


def print_input_error(message: str, color: bool) -> None:
    marker = paint("(!)", BOLD, BRIGHT_RED, enabled=color)
    print(f"{marker} {paint(message, BRIGHT_RED, enabled=color)}")


def prompt_text(
    label: str,
    color: bool,
    default: str | None = None,
) -> str:
    while True:
        answer = input(prompt_prefix(label, default, color)).strip()
        if answer:
            return answer
        if default is not None:
            return default
        print_input_error("A value is required.", color)


def prompt_hours(label: str, color: bool, default: float | None = None) -> float:
    default_text = f"{default:g}" if default is not None else None
    while True:
        answer = prompt_text(label, color, default_text)
        try:
            value = float(answer)
        except ValueError:
            print_input_error("Enter a number, for example 6 or 1.5.", color)
            continue
        if value <= 0:
            print_input_error("Hours must be greater than 0.", color)
            continue
        return value


def prompt_message_count(
    label: str,
    color: bool,
    default: int = DEFAULT_MESSAGE_COUNT,
) -> int:
    while True:
        answer = prompt_text(label, color, str(default))
        try:
            value = int(answer)
        except ValueError:
            print_input_error("Enter a whole number.", color)
            continue
        if value < 1 or value > MAX_MESSAGES:
            print_input_error(f"Enter a number from 1 to {MAX_MESSAGES}.", color)
            continue
        return value


def collect_interactive_settings(args, color: bool) -> tuple[str, str, float, int]:
    print()
    print(paint("Chat Generator", BOLD, BRIGHT_MAGENTA, enabled=color))
    print()
    language = prompt_text(
        "Chat language",
        color,
        args.language or DEFAULT_LANGUAGE,
    )
    topic = prompt_text("Chat topic", color, args.topic)
    hours = prompt_hours("Duration in hours", color, args.hours)
    default_messages = (
        args.messages if args.messages is not None else DEFAULT_MESSAGE_COUNT
    )
    messages = prompt_message_count(
        f"Number of messages (1-{MAX_MESSAGES})",
        color,
        default_messages,
    )
    return language, topic, hours, messages


def print_generation_summary(
    language: str,
    topic: str,
    hours: float,
    messages: int,
    output: str,
    color: bool,
) -> None:
    heading = paint("Generation settings", BOLD, BRIGHT_MAGENTA, enabled=color)
    label_style = BRIGHT_CYAN
    value_style = BRIGHT_WHITE
    print()
    print(heading)
    for label, value in (
        ("Language", language),
        ("Topic", topic),
        ("Duration", f"{hours:g} hour(s)"),
        ("Messages", str(messages)),
        ("Output", output),
    ):
        styled_label = paint(f"{label:>10}", label_style, enabled=color)
        styled_value = paint(value, BOLD, value_style, enabled=color)
        print(f"{styled_label}  {styled_value}")
    print()
    marker = paint("(>)", BOLD, BRIGHT_YELLOW, enabled=color)
    message = paint("Generating chat with NVIDIA AI...", BRIGHT_YELLOW, enabled=color)
    print(f"{marker} {message}", flush=True)


def seeded_rng(topic: str, hours: float, message_count: int, start_time: str) -> random.Random:
    seed_input = f"{topic.strip().lower()}|{hours:.6f}|{message_count}|{start_time}"
    seed = int(hashlib.sha256(seed_input.encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(seed)


def clean_topic(topic: str) -> str:
    topic = " ".join(topic.split()).strip()
    if not topic:
        raise ValueError("Topic must not be empty.")
    return topic


def clean_language(language: str) -> str:
    language = " ".join(language.split()).strip()
    if not language:
        raise ValueError("--language must not be empty.")
    return language


def clean_model(model: str | None) -> str:
    if model is None:
        model = get_env_value("NVIDIA_MODEL") or DEFAULT_NVIDIA_MODEL
    model = " ".join(model.split()).strip()
    if not model:
        raise ValueError("--model must not be empty.")
    return model


def validate_inputs(topic: str, hours: float, message_count: int, start_time: str) -> str:
    topic = clean_topic(topic)
    if hours <= 0:
        raise ValueError("--hours must be greater than 0.")
    if message_count < 1:
        raise ValueError("--messages must be at least 1.")
    if message_count > MAX_MESSAGES:
        raise ValueError(f"--messages must be {MAX_MESSAGES} or fewer.")
    datetime.strptime(start_time, "%H:%M")
    return topic


def validate_api_settings(timeout: float, retries: int) -> None:
    if timeout <= 0:
        raise ValueError("--api-timeout must be greater than 0.")
    if retries < 1:
        raise ValueError("--api-retries must be at least 1.")


def parse_mapping_line(line: str) -> tuple[str, str, str] | None:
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
        display_name = parts[0]
        for part in parts[1:]:
            key, separator, value = part.partition("=")
            if separator and key.strip().lower() == "username":
                username = value.strip()

    if username.lower() in {"", "(none)", "none", "null"}:
        username = ""
    elif not username.startswith("@"):
        username = f"@{username}"

    return rep_name, display_name, username


def load_speakers(mapping_path: str) -> list[str]:
    path = Path(mapping_path)
    speakers = []

    if path.exists():
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            parsed = parse_mapping_line(raw_line.strip())
            if not parsed:
                continue

            rep_name, _display_name, username = parsed
            if _display_name.strip().lower().startswith("unknown"):
                continue
            speakers.append(username or rep_name)

    if not speakers:
        raise ValueError(
            f"No users found in {mapping_path}. Use Add user(s) in bot.py first."
        )

    return speakers


def read_env_file(path: str = ENV_FILE) -> dict[str, str]:
    env_path = Path(path)
    if not env_path.exists():
        return {}

    values = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if (
            len(value) >= 2
            and value[0] == value[-1]
            and value[0] in {"'", '"'}
        ):
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def get_env_value(*names: str) -> str | None:
    file_values = read_env_file()
    for name in names:
        value = os.environ.get(name) or file_values.get(name)
        if value:
            return value.strip()
    return None


def sanitize_body(text: str) -> str:
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.fullmatch(
            r"-?\s*\d{2}:\d{2}\s*\([^)]*empty line[^)]*\)",
            line,
            re.IGNORECASE,
        ):
            continue
        if re.match(r"^\d{2}:\d{2}\b", line):
            line = f"- {line}"
        lines.append(line)
    return "\n".join(lines) or "following this closely"


def choose_speaker(
    rng: random.Random,
    speakers: list[str],
    previous_speaker: str | None,
    previous_count: int,
) -> str:
    choices = speakers[:]
    if previous_speaker and previous_count >= 2 and len(choices) > 1:
        choices.remove(previous_speaker)
    return rng.choice(choices)


def build_time_offsets(rng: random.Random, hours: float, message_count: int) -> list[int]:
    total_seconds = int(round(hours * 3600))
    if message_count == 1:
        return [0]
    if total_seconds < 1:
        total_seconds = 1

    offsets = [0, total_seconds]
    if message_count > 2:
        offsets.extend(rng.randint(0, total_seconds) for _ in range(message_count - 2))
    return sorted(offsets)


def build_schedule(
    topic: str,
    hours: float,
    message_count: int,
    start_time: str,
    speakers: list[str],
) -> list[str]:
    rng = seeded_rng(topic, hours, message_count, start_time)
    start = datetime.strptime(start_time, "%H:%M")
    offsets = build_time_offsets(rng, hours, message_count)
    headers = []
    previous_speaker = None
    previous_count = 0

    for offset in offsets:
        speaker = choose_speaker(rng, speakers, previous_speaker, previous_count)
        if speaker == previous_speaker:
            previous_count += 1
        else:
            previous_count = 1
        previous_speaker = speaker

        timestamp = start + timedelta(seconds=offset)
        headers.append(f"{timestamp.strftime('%H:%M')} {speaker}")

    return headers


def build_prompt(
    topic: str,
    hours: float,
    headers: list[str],
    language: str,
    retry_note: str | None = None,
) -> str:
    schedule = "\n".join(f"{index + 1}. {header}" for index, header in enumerate(headers))
    note = f"\n\nPrevious output problem to fix: {retry_note}" if retry_note else ""
    return f"""Generate a Telegram group chat about this topic:
{topic}

Use this language for all message bodies:
{language}

Add a few natural emojis to some message bodies. Do not use emojis in every message.

The chat must cover approximately {hours:g} hour(s), using the exact schedule below.
Do not add, remove, rename, reorder, or retime any header.

Exact headers to use:
{schedule}

Return the complete chat.txt content only.{note}
"""


def call_ai_once(prompt: str, model: str, timeout: float) -> str:
    api_key = get_env_value("NVIDIA_API_KEY", "NIM_API_KEY")
    if not api_key:
        raise ValueError(
            f"Set NVIDIA_API_KEY in {ENV_FILE} before calling the NVIDIA API."
        )

    request_body = {
        "model": model,
        "messages": [
            {"role": "system", "content": CHAT_INSTRUCTIONS},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 5000,
        "temperature": 0.7,
        "top_p": 0.9,
        "stream": False,
    }
    request = urllib.request.Request(
        NVIDIA_ENDPOINT,
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"AI API request failed: HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"AI API request failed: {error}") from error
    except (TimeoutError, socket.timeout) as error:
        raise RuntimeError(f"AI API request timed out after {timeout:g}s: {error}") from error
    except ssl.SSLError as error:
        raise RuntimeError(f"AI API SSL request failed: {error}") from error
    except (http.client.HTTPException, OSError) as error:
        raise RuntimeError(f"AI API connection failed: {error}") from error

    data = json.loads(response_body)
    return extract_response_text(data)


def call_ai(prompt: str, model: str, timeout: float, retries: int) -> str:
    last_error = None
    attempts_made = 0

    for attempt in range(1, retries + 1):
        attempts_made = attempt
        try:
            return call_ai_once(prompt, model, timeout)
        except RuntimeError as error:
            last_error = error
            if attempt == retries or not is_retryable_api_error(error):
                break
            sleep_seconds = min(2 ** (attempt - 1), 8)
            print(
                f"AI API attempt {attempt}/{retries} failed: {error}; "
                f"retrying in {sleep_seconds}s...",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(sleep_seconds)

    raise RuntimeError(
        f"AI API request failed after {attempts_made} attempt(s): {last_error}"
    ) from last_error


def is_retryable_api_error(error: RuntimeError) -> bool:
    message = str(error).lower()
    retryable_markers = (
        "timed out",
        "timeout",
        "temporary failure",
        "connection reset",
        "connection abort",
        "remote end closed",
        "http 408",
        "http 409",
        "http 425",
        "http 429",
        "http 500",
        "http 502",
        "http 503",
        "http 504",
    )
    return any(marker in message for marker in retryable_markers)


def extract_response_text(response: dict) -> str:
    choices = response.get("choices") or []
    texts = []
    for choice in choices:
        message = choice.get("message") or {}
        content = message.get("content")
        if isinstance(content, str):
            texts.append(content)

    text = "\n".join(texts).strip()
    if not text:
        raise RuntimeError("AI API response did not contain output text.")
    return text


def strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def validate_and_normalize_chat(text: str, expected_headers: list[str]) -> str:
    lines = [line.rstrip() for line in strip_code_fence(text).splitlines()]
    blocks = []
    index = 0
    line_number = 0

    while line_number < len(lines) and not lines[line_number].strip():
        line_number += 1

    while index < len(expected_headers):
        if line_number >= len(lines):
            raise ValueError(f"Missing block for header: {expected_headers[index]}")

        actual_header = lines[line_number].strip()
        expected_header = expected_headers[index]
        if actual_header != expected_header:
            raise ValueError(
                f"Expected header '{expected_header}' but found '{actual_header}'."
            )
        line_number += 1

        body_lines = []
        while line_number < len(lines):
            line = lines[line_number]
            if line.strip() in expected_headers[index + 1 :]:
                break
            body_lines.append(line)
            line_number += 1

        body = sanitize_body("\n".join(body_lines))
        blocks.append(f"{expected_header}\n{body}")

        while line_number < len(lines) and not lines[line_number].strip():
            line_number += 1
        index += 1

    trailing = [line for line in lines[line_number:] if line.strip()]
    if trailing:
        raise ValueError(f"Unexpected extra text after final message: {trailing[0]}")

    return "\n\n".join(blocks) + "\n"


def build_chat(
    topic: str,
    hours: float,
    message_count: int,
    start_time: str,
    language: str,
    model: str,
    speakers: list[str],
    api_timeout: float,
    api_retries: int,
) -> str:
    headers = build_schedule(topic, hours, message_count, start_time, speakers)
    retry_note = None

    for attempt in range(2):
        prompt = build_prompt(topic, hours, headers, language, retry_note)
        generated = call_ai(prompt, model, api_timeout, api_retries)
        try:
            return validate_and_normalize_chat(generated, headers)
        except ValueError as error:
            if attempt == 1:
                raise
            retry_note = str(error)

    raise RuntimeError("Failed to generate valid chat.")


def run_generator(args, color: bool) -> int:
    try:
        if args.interactive:
            language, topic, hours, messages = collect_interactive_settings(args, color)
        else:
            language = args.language or DEFAULT_LANGUAGE
            topic = args.topic
            hours = args.hours
            messages = (
                args.messages
                if args.messages is not None
                else DEFAULT_MESSAGE_COUNT
            )

        topic = validate_inputs(topic, hours, messages, args.start_time)
        validate_api_settings(args.api_timeout, args.api_retries)
        language = clean_language(language)
        model = clean_model(args.model)
        speakers = load_speakers(args.mappings)
        headers = build_schedule(
            topic, hours, messages, args.start_time, speakers
        )

        if args.print_prompt:
            print(CHAT_INSTRUCTIONS)
            print()
            print(f"NVIDIA model: {model}")
            print()
            print(build_prompt(topic, hours, headers, language))
            return 0

        if args.interactive:
            print_generation_summary(
                language,
                topic,
                hours,
                messages,
                args.output,
                color,
            )

        content = build_chat(
            topic,
            hours,
            messages,
            args.start_time,
            language,
            model,
            speakers,
            args.api_timeout,
            args.api_retries,
        )
        output_path = Path(args.output)
        output_path.write_text(content, encoding="utf-8")
        marker = paint("(+)", BOLD, BRIGHT_GREEN, enabled=color)
        result = (
            f"Wrote {messages} messages about '{topic}' over "
            f"{hours:g} hour(s) to {output_path}"
        )
        print(f"{marker} {paint(result, BRIGHT_GREEN, enabled=color)}")
        return 0
    except (EOFError, KeyboardInterrupt):
        print()
        marker = paint("(!)", BOLD, BRIGHT_YELLOW, enabled=color)
        print(f"{marker} Generation cancelled.", file=sys.stderr)
        return 130
    except (ValueError, RuntimeError, json.JSONDecodeError) as error:
        label = paint("error:", BOLD, BRIGHT_RED, enabled=color)
        print(f"{label} {error}", file=sys.stderr)
        return 1


def run_interactive_generator(
    output: str = "chat.txt",
    mappings: str = DEFAULT_MAPPINGS_FILE,
    start_time: str = "07:23",
    model: str | None = None,
    api_timeout: float = DEFAULT_API_TIMEOUT,
    api_retries: int = DEFAULT_API_RETRIES,
    color: bool | None = None,
    print_prompt: bool = False,
) -> int:
    args = argparse.Namespace(
        interactive=True,
        topic=None,
        hours=None,
        output=output,
        messages=None,
        start_time=start_time,
        language=None,
        mappings=mappings,
        model=model,
        print_prompt=print_prompt,
        api_timeout=api_timeout,
        api_retries=api_retries,
    )
    if color is None:
        color = colors_enabled()
    return run_generator(args, color)


def main() -> int:
    args = parse_args()
    color = colors_enabled(args.no_color)
    return run_generator(args, color)


if __name__ == "__main__":
    raise SystemExit(main())
