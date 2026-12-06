
import feedparser
import requests
import json
import os
import re
import time
import hashlib
import logging
import socket

from datetime import datetime, timezone
from pathlib import Path
from email.utils import parsedate_to_datetime

socket.setdefaulttimeout(15)

# CONFIG
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL")
X_BEARER_TOKEN = os.getenv("X_BEARER_TOKEN")

STATE_FILE = Path("state/seen.json")
MAX_POSTS_PER_RUN = 12
MAX_ENTRIES_PER_FEED = 25

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "CyberSecurityNewsBot/2.0"
})

# RSS FEEDS
FEEDS = [
    "https://feeds.feedburner.com/TheHackersNews",
    "https://www.bleepingcomputer.com/feed/",
    "https://krebsonsecurity.com/feed/",
    "https://www.securityweek.com/feed/",
    "https://www.darkreading.com/rss.xml",
    "https://www.theregister.com/security/headlines.atom",
    "https://www.hackread.com/feed/",
    "https://cybersecuritynews.com/feed/",
    "https://therecord.media/feed",
    "https://www.cisa.gov/cybersecurity-advisories/all.xml",
    "https://gbhackers.com/feed/",
    "https://www.cyberscoop.com/feed/",
    "https://arstechnica.com/security/feed/",
    "https://www.databreaches.net/feed/",
    "https://blog.talosintelligence.com/rss/",
    "https://research.checkpoint.com/feed/",
    "https://unit42.paloaltonetworks.com/feed/",
    "https://securelist.com/feed/",
    "https://nakedsecurity.sophos.com/feed/",
    "https://thedfirreport.com/feed/",

    # Google News
    "https://news.google.com/rss/search?q=%22data+breach%22+OR+ransomware&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=hack+OR+hacked+OR+cyberattack&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=zero-day+OR+%22actively+exploited%22&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=cybersecurity+incident+OR+data+leak&hl=en-US&gl=US&ceid=US:en",
]

# KEYWORDS
KEYWORDS = [
    "hack", "hacked", "hacker", "hackers",
    "breach", "breached", "data breach",
    "ransomware", "ransom",
    "exploit", "zero-day", "zero day",
    "0-day", "zeroday",
    "data leak", "data leaked",
    "compromised", "intrusion",
    "malware", "phishing",
    "cyber attack", "cyberattack",
    "security breach", "security incident",
    "actively exploited", "vulnerability",
    "critical vulnerability",
    "apt group", "backdoor",
    "botnet", "infostealer",
    "credential theft", "ddos",
    "supply chain attack"
]

CRITICAL_KEYWORDS = [
    "zero-day", "zero day", "0-day",
    "actively exploited", "mass exploitation",
    "ransomware attack", "major data breach",
    "massive data leak", "critical vulnerability",
    "government hacked", "hospital hacked"
]

HIGH_KEYWORDS = [
    "ransomware", "data breach", "data leak",
    "exploit", "malware", "apt group",
    "backdoor", "botnet", "intrusion",
    "cyberattack", "credential theft"
]


# STATE MANAGEMENT
def load_seen():
    if not STATE_FILE.exists():
        return set()

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, dict):
            data = data.get("seen", [])

        return set(data)

    except Exception as e:
        logging.error("State load error: %s", e)
        return set()


def save_seen(seen):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)

    temp = STATE_FILE.with_suffix(".tmp")

    with open(temp, "w", encoding="utf-8") as f:
        json.dump(list(seen)[-3000:], f, indent=2)

    temp.replace(STATE_FILE)


def make_id(value):
    return hashlib.sha256(
        str(value).encode("utf-8")
    ).hexdigest()


# TEXT FILTERING
def clean_text(text):
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def matches_keywords(title, summary=""):
    text = (title + " " + summary).lower()
    return any(word in text for word in KEYWORDS)


def get_priority(text):
    text = text.lower()

    if any(word in text for word in CRITICAL_KEYWORDS):
        return "CRITICAL", 0xE74C3C, 3

    if any(word in text for word in HIGH_KEYWORDS):
        return "HIGH", 0xE67E22, 2

    return "NORMAL", 0x3498DB, 1


def get_published(entry):
    for field in ("published", "updated"):
        value = entry.get(field)

        if value:
            try:
                dt = parsedate_to_datetime(value)

                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)

                return dt.astimezone(timezone.utc).isoformat()
            except Exception:
                pass

    for field in ("published_parsed", "updated_parsed"):
        value = entry.get(field)

        if value:
            try:
                dt = datetime(*value[:6], tzinfo=timezone.utc)
                return dt.isoformat()
            except Exception:
                pass

    return None


def get_timestamp(published):
    if not published:
        return 0

    try:
        return datetime.fromisoformat(
            published.replace("Z", "+00:00")
        ).timestamp()
    except Exception:
        return 0


# RSS FETCHER
def fetch_feeds(seen):
    new_items = []

    logging.info("Checking %s feeds", len(FEEDS))

    for feed_url in FEEDS:
        try:
            logging.info("Checking: %s", feed_url)

            response = SESSION.get(feed_url, timeout=15)
            response.raise_for_status()

            feed = feedparser.parse(response.content)

            source = feed.feed.get(
                "title",
                feed_url.split("/")[2]
            )

            for entry in feed.entries[:MAX_ENTRIES_PER_FEED]:

                title = clean_text(entry.get("title", ""))
                link = entry.get("link", "").strip()

                summary = clean_text(
                    entry.get("summary", "")
                    or entry.get("description", "")
                )

                if not title or not link:
                    continue

                item_id = make_id(link)

                if item_id in seen:
                    continue

                if not matches_keywords(title, summary):
                    continue

                priority, color, rank = get_priority(
                    title + " " + summary
                )

                published = get_published(entry)

                new_items.append({
                    "id": item_id,
                    "title": title,
                    "link": link,
                    "source": source,
                    "summary": summary[:400],
                    "published": published,
                    "timestamp": get_timestamp(published),
                    "priority": priority,
                    "rank": rank,
                    "color": color
                })

        except Exception as e:
            logging.warning("Feed skipped: %s | %s", feed_url, e)

    return new_items


# X / TWITTER API (OPTIONAL)
def fetch_x(seen):
    if not X_BEARER_TOKEN:
        logging.info("X API disabled")
        return []

    query = (
        '("ransomware" OR "data breach" OR hacked '
        'OR exploit OR "zero-day" OR cyberattack '
        'OR "security breach" OR "data leak") '
        '-is:retweet lang:en'
    )

    url = "https://api.x.com/2/tweets/search/recent"

    headers = {
        "Authorization": f"Bearer {X_BEARER_TOKEN}"
    }

    params = {
        "query": query,
        "max_results": 100,
        "tweet.fields": "created_at,author_id"
    }

    items = []

    try:
        response = SESSION.get(
            url,
            headers=headers,
            params=params,
            timeout=15
        )
        response.raise_for_status()

        for tweet in response.json().get("data", []):
            tweet_id = tweet["id"]
            text = tweet.get("text", "").strip()

            item_id = make_id("x:" + tweet_id)

            if item_id in seen or not matches_keywords(text):
                continue

            priority, color, rank = get_priority(text)
            published = tweet.get("created_at")

            items.append({
                "id": item_id,
                "title": text[:250],
                "link": f"https://x.com/i/web/status/{tweet_id}",
                "source": "X / Twitter",
                "summary": "",
                "published": published,
                "timestamp": get_timestamp(published),
                "priority": priority,
                "rank": rank,
                "color": color
            })

    except Exception as e:
        logging.error("X API error: %s", e)

    return items


# DISCORD WEBHOOK
def post_to_discord(item):
    if not DISCORD_WEBHOOK:
        logging.error("Discord webhook missing")
        return False

    embed = {
        "title": item["title"][:256],
        "url": item["link"],
        "color": item["color"],
        "fields": [
            {
                "name": "📰 Source",
                "value": item["source"][:100],
                "inline": True
            },
            {
                "name": "🚨 Priority",
                "value": item["priority"],
                "inline": True
            }
        ],
        "footer": {
            "text": "Cyber Threat Intelligence | Breaking News"
        }
    }

    if item["summary"]:
        embed["description"] = item["summary"][:400]

    if item["published"]:
        embed["timestamp"] = item["published"]

    payload = {
        "content": "🚨 **CYBERSECURITY BREAKING NEWS**",
        "embeds": [embed],
        "allowed_mentions": {"parse": []}
    }

    try:
        response = SESSION.post(
            DISCORD_WEBHOOK,
            json=payload,
            timeout=15
        )

        response.raise_for_status()

        logging.info("Posted: %s", item["title"])
        return True

    except Exception as e:
        logging.error("Discord posting failed: %s", e)
        return False


# MAIN
def main():
    if not DISCORD_WEBHOOK:
        logging.error("DISCORD_WEBHOOK_URL missing")
        return

    seen = load_seen()

    logging.info("Starting Cyber News Monitor")

    new_items = fetch_feeds(seen)
    new_items.extend(fetch_x(seen))

    # Remove duplicates
    unique = {}

    for item in new_items:
        unique[item["id"]] = item

    new_items = list(unique.values())

    # Critical news first
    new_items.sort(
        key=lambda item: (
            item["rank"],
            item["timestamp"]
        ),
        reverse=True
    )

    new_items = new_items[:MAX_POSTS_PER_RUN]

    if not new_items:
        logging.info("No new relevant news")
        return

    logging.info("Found %s new stories", len(new_items))

    posted = 0

    for item in new_items:
        if post_to_discord(item):
            seen.add(item["id"])
            save_seen(seen)
            posted += 1
            time.sleep(1)

    logging.info("Finished. Posted %s stories", posted)


if __name__ == "__main__":
    main()
