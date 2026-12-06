import feedparser
import requests
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import socket

# Timeout for feeds (sekunder)
socket.setdefaulttimeout(12)

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL")
STATE_FILE = Path("state/seen.json")

# Kun de mest stabile og relevante feeds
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
    # Google News (breaking)
    "https://news.google.com/rss/search?q=%22data+breach%22+OR+hacked+OR+ransomware&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=hack+OR+%22cyber+attack%22+OR+%22security+breach%22&hl=en-US&gl=US&ceid=US:en",
]

KEYWORDS = [
    "hack", "hacked", "hacker", "hackers",
    "breach", "breached", "data breach",
    "ransomware", "ransom",
    "exploit", "zero-day", "0-day", "zeroday",
    "data leak", "leaked", "leak",
    "compromised", "intrusion",
    "malware", "phishing",
    "cyber attack", "cyberattack", "attacked"
]

MAX_POSTS_PER_RUN = 12

def load_seen():
    if STATE_FILE.exists():
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_seen(seen):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    seen_list = list(seen)[-2500:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(seen_list, f, indent=2)

def matches_keywords(title: str) -> bool:
    title_lower = title.lower()
    return any(kw in title_lower for kw in KEYWORDS)

def post_to_discord(title: str, link: str, source: str, published: str = None):
    embed = {
        "title": title[:256],
        "url": link,
        "color": 0xE74C3C,
        "footer": {"text": source},
    }
    if published:
        embed["timestamp"] = published

    payload = {
        "content": "🚨 **Hack / Breach News**",
        "embeds": [embed]
    }

    try:
        r = requests.post(DISCORD_WEBHOOK, json=payload, timeout=10)
        r.raise_for_status()
        print(f"Posted: {title}")
    except Exception as e:
        print(f"Failed to post: {e}")

def main():
    if not DISCORD_WEBHOOK:
        print("ERROR: DISCORD_WEBHOOK_URL mangler")
        return

    seen = load_seen()
    new_items = []

    print(f"Checking {len(FEEDS)} feeds...")

    for feed_url in FEEDS:
        try:
            print(f"  → {feed_url}")
            feed = feedparser.parse(feed_url)
            source = feed.feed.get("title", feed_url.split("/")[2] if "//" in feed_url else feed_url)

            for entry in feed.entries[:15]:
                title = entry.get("title", "").strip()
                link = entry.get("link", "").strip()
                guid = entry.get("id") or entry.get("guid") or link

                if not title or not link or guid in seen:
                    continue

                if matches_keywords(title):
                    published = None
                    if hasattr(entry, "published_parsed") and entry.published_parsed:
                        try:
                            dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                            published = dt.isoformat()
                        except Exception:
                            pass

                    new_items.append({
                        "guid": guid,
                        "title": title,
                        "link": link,
                        "source": source,
                        "published": published
                    })
        except Exception as e:
            print(f"  ⚠️ Skipped: {e}")

    # Fjern dubletter
    unique = {item["guid"]: item for item in new_items}
    new_items = list(unique.values())[:MAX_POSTS_PER_RUN]

    if not new_items:
        print("No new relevant news found.")
        return

    print(f"Found {len(new_items)} new items. Posting...")

    for item in new_items:
        post_to_discord(
            title=item["title"],
            link=item["link"],
            source=item["source"],
            published=item["published"]
        )
        seen.add(item["guid"])

    save_seen(seen)
    print(f"Done. Posted {len(new_items)} news.")

if __name__ == "__main__":
    main()
