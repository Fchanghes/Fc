import html
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

STATE_FILE = Path("seen_codes.json")
REDEEM_URL = "https://russes.shop/ea-promo"

# Укажите точную ссылку на страницу с кодами с вашего скриншота
TARGET_URL = "https://russes.shop/"

# Слова в верхнем регистре, которые встречаются в верстке и НЕ являются кодами
STOP_WORDS = {
    "RUSSES", "SHOP", "MOBILE", "REDEEM", "FCMOBILE",
    "EASPORTS", "HTTPS", "HTTP", "HTML", "BODY", "HEAD",
    "SCRIPT", "STYLE", "CLASS", "BUTTON", "INPUT", "ACTIVE",
}

CODE_PATTERN = re.compile(r"\b[A-Z0-9]{7,20}\b")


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


def extract_codes_from_page(raw_html: str) -> list[str]:
    # Вырезаем скрипты и стили, чтобы не ловить технические слова из JS/CSS
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw_html, flags=re.DOTALL | re.IGNORECASE)
    # Убираем HTML-теги и декодируем сущности
    text = html.unescape(re.sub(r"<[^>]+>", " ", cleaned))

    # Берем блок вокруг "Активные коды", если он есть на странице
    marker = re.search(r"Активные коды", text, re.IGNORECASE)
    if marker:
        text = text[marker.start(): marker.start() + 2500]

    found: list[str] = []
    for match in CODE_PATTERN.findall(text):
        if match in STOP_WORDS or match.isdigit():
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
    codes = extract_codes_from_page(page_html)

    new_codes = [c for c in codes if c not in sent]

    for code in new_codes:
        msg = (
            f"Новый промокод FC Mobile: {code}\n"
            f"Активировать: {REDEEM_URL}"
        )
        send_telegram_message(token, chat_id, msg)
        sent.add(code)

    if new_codes:
        save_state(sent)
        print(f"Sent {len(new_codes)} new code(s): {new_codes}")
    else:
        print("No new codes found.")


if __name__ == "__main__":
    main()
