import html
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

STATE_FILE = Path("seen_codes.json")
TARGET_URL = "https://fcmobileforum.com/fcmobile-redeem-codes"
REDEEM_URL = "https://redeem.fcm.ea.com/"
MENTIONS = "@Fchanges @Merkyri66 @Marmok666 @BYK3N"

# Границы, после которых начинается просрочка или «сочинение»
CUT_MARKERS = (
    r"expired\s+codes?",
    r"expired\b",
    r"inactive\s+codes?",
    r"how\s+to\s+redeem",
    r"redeem\s+codes?\s+faq",
    r"frequently\s+asked",
    r"истекш\w*",
    r"как\s+активировать",
)

CODE_PATTERN = re.compile(r"\b[A-Z0-9]{5,18}\b")


def load_state() -> set[str]:
    if not STATE_FILE.exists():
        return set()
    data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return set(data.get("sent", []))


def save_state(sent: set[str]) -> None:
    payload = {"sent": sorted(sent)[-500:]}
    STATE_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def fetch_html(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126.0 Mobile Safari/537.36"
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def extract_codes(raw_html: str) -> list[str]:
    cleaned = re.sub(
        r"<(script|style|nav|footer|header|aside)[^>]*>.*?</\1>",
        " ",
        raw_html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    text = html.unescape(re.sub(r"<[^>]+>", "\n", cleaned))
    text = re.sub(r"[ \t]+", " ", text)

    # Старт от заголовка активного списка, если он есть
    start = re.search(r"(?:active|live|current)\s+(?:fc\s+mobile\s+)?(?:redeem\s+)?codes?", text, re.IGNORECASE)
    if start:
        text = text[start.start():]

    # Жёсткая обрезка до просрочки и инструкции
    cut_positions = []
    for pat in CUT_MARKERS:
        m = re.search(pat, text, re.IGNORECASE)
        if m and m.start() > 50:
            cut_positions.append(m.start())
    if cut_positions:
        text = text[: min(cut_positions)]

    found: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or len(line) > 40:
            continue
        # Отсекаем строки с пометкой expired/live в тексте, если они всё же попали
        if re.search(r"\b(expired|inactive|redeemed)\b", line, re.IGNORECASE):
            continue
        for match in CODE_PATTERN.findall(line):
            if match.isdigit():
                continue
            if not re.search(r"[A-Z]", match):
                continue
            # Отсекаем целые слова-предложения длиной > 14 без цифр (часто «сочинение»/заголовки)
            if match.isalpha() and len(match) > 14:
                continue
            if match not in found:
                found.append(match)
    return found


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode(
        {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        if not body.get("ok"):
            raise RuntimeError(f"Telegram API error: {body}")


def main() -> None:
    token = os.environ["TG_BOT_TOKEN"]
    chat_id = os.environ["TG_CHAT_ID"]

    sent = load_state()
    page_html = fetch_html(TARGET_URL)
    codes = extract_codes(page_html)

    if not codes:
        print("No codes found.")
        return

    lines = "\n".join(f"- <code>{html.escape(c)}</code>" for c in codes)
    msg = (
        "Новый промокод в фк мобайл\n"
        f"{MENTIONS}\n"
        f"{lines}\n\n"
        f"Активировать: {REDEEM_URL}"
    )
)


    send_telegram_message(token, chat_id, msg)
    sent.update(codes)
    save_state(sent)
    print(f"Sent {len(codes)} code(s): {codes}")


if __name__ == "__main__":
    main()
