import base64
import binascii
import hmac
import json
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LOCK = threading.Lock()
CACHE_SECONDS = 90 * 60
TOPICS = (("macro", "gold price"), ("forex", '"US dollar"'))
CACHE = None
INDEX = Path(__file__).with_name("GoldAITrader_V033.html")


def authorized(header, password):
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        supplied = base64.b64decode(token, validate=True)
    except (binascii.Error, ValueError):
        return False
    return hmac.compare_digest(supplied, ("gold:" + password).encode())


def load_news(key):
    articles, errors, delays = {}, 0, set()
    for category, query in TOPICS:
        params = urlencode({"category": category, "q": query, "limit": 8})
        req = Request("https://api.marketnewsapi.com/v1/news?" + params,
                      headers={"Authorization": "Bearer " + key})
        try:
            with urlopen(req, timeout=7) as response:
                payload = json.load(response)
            items = payload["data"]
            if not isinstance(items, list):
                raise ValueError("Invalid data")
            delay = payload.get("meta", {}).get("delayed_minutes")
            if isinstance(delay, int):
                delays.add(delay)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            errors += 1
            continue
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("title"), str):
                continue
            title = " ".join(item["title"].split()).replace(key, "[скрыто]")
            if not title:
                continue
            published = item.get("published_at")
            published = published.replace(key, "[скрыто]") if isinstance(published, str) else ""
            articles.setdefault(title.casefold(), {"title": title, "published_at": published})
    ordered = sorted(articles.values(), key=lambda x: x["published_at"], reverse=True)
    return {"articles": ordered[:10], "failed": errors, "delay": max(delays, default=None),
            "updated": int(time.time())}


def market_news():
    global CACHE
    key = os.environ.get("MARKETNEWSAPI_KEY")
    if not key:
        return {"error": "На сервере ещё не задан MARKETNEWSAPI_KEY."}, "503 Service Unavailable"
    with LOCK:
        if CACHE is None or time.monotonic() >= CACHE[0]:
            data = load_news(key)
            CACHE = (time.monotonic() + CACHE_SECONDS, data)
        data = CACHE[1]
    return data, ("502 Bad Gateway" if data["failed"] == len(TOPICS) else "200 OK")


def app(environ, start_response):
    def send(status, body, media="text/plain", extra=()):
        start_response(status, [("Content-Type", media + "; charset=utf-8"),
                                ("Cache-Control", "no-store"), *extra])
        return [body if isinstance(body, bytes) else body.encode()]

    password = os.environ.get("GOLD_NEWS_PASSWORD")
    if not password:
        return send("503 Service Unavailable", "Настройте GOLD_NEWS_PASSWORD на сервере.")
    if not authorized(environ.get("HTTP_AUTHORIZATION", ""), password):
        return send("401 Unauthorized", "Введите пароль доступа.",
                    extra=(("WWW-Authenticate", 'Basic realm="Gold Trader"'),))
    if environ["REQUEST_METHOD"] != "GET":
        return send("405 Method Not Allowed", "", extra=(("Allow", "GET"),))
    path = environ["PATH_INFO"]
    if path == "/":
        return send("200 OK", INDEX.read_bytes(), "text/html")
    if path == "/api/market-news":
        data, status = market_news()
        return send(status, json.dumps(data, ensure_ascii=False), "application/json")
    return send("404 Not Found", "Страница не найдена.")
