import feedparser
import requests
import json
import os
from datetime import datetime, timezone
from pathlib import Path

# === KONFIGURATION ===
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL")
STATE_FILE = Path("state/seen.json")

# Mange kilder (50+)
FEEDS = [
    # Stærke klassiske kilder
    "https://feeds.feedburner.com/TheHackersNews",
    "https://www.bleepingcomputer.com/feed/",
    "https://krebsonsecurity.com/feed/",
    "https://www.securityweek.com/feed/",
    "https://www.darkreading.com/rss.xml",
    "https://www.theregister.com/security/headlines.atom",
    "https://www.infosecurity-magazine.com/rss/news/",
    "https://www.hackread.com/feed/",
    "https://cybersecuritynews.com/feed/",
    "https://therecord.media/feed",
    "https://www.cisa.gov/cybersecurity-advisories/all.xml",

    # Flere nyheds- og breach-kilder
    "https://www.securityaffairs.co/wordpress/feed",
    "https://gbhackers.com/feed/",
    "https://www.cyberscoop.com/feed/",
    "https://www.zdnet.com/topic/security/rss.xml",
    "https://www.wired.com/feed/category/security/latest/rss",
    "https://arstechnica.com/security/feed/",
    "https://www.cybersecuritydive.com/feeds/news/",
    "https://www.helpnetsecurity.com/feed/",
    "https://www.scmagazine.com/feed",
    "https://www.databreaches.net/feed/",
    "https://haveibeenpwned.com/Feed/Title",

    # Vendor / Research blogs
    "https://blog.talosintelligence.com/rss/",
    "https://research.checkpoint.com/feed/",
    "https://www.crowdstrike.com/en-us/blog/feed",
    "https://unit42.paloaltonetworks.com/feed/",
    "https://www.microsoft.com/en-us/security/blog/feed/",
    "https://cloudblog.withgoogle.com/topics/threat-intelligence/rss/",
    "https://www.bitdefender.com/nuxt/api/en-us/rss/labs/",
    "https://www.malwarebytes.com/blog/feed/",
    "https://blog.malwarebytes.com/feed/",
    "https://securelist.com/feed/",
    "https://nakedsecurity.sophos.com/feed/",
    "https://www.darktrace.com/blog/rss.xml",
    "https://www.fortinet.com/blog/threat-research/rss",
    "https://thedfirreport.com/feed/",
    "https://www.trustwave.com/en-us/resources/blogs/spiderlabs-blog/rss.xml",
    "https://www.cybereason.com/blog/rss.xml",
    "https://cyble.com/feed/",
    "https://www.recordedfuture.com/feed",

    # CERT / officielle
    "https://www.cisa.gov/cybersecurity-advisories/alerts.xml",
    "https://www.cisa.gov/news.xml",
    "https://us-cert.cisa.gov/ncas/current-activity.xml",
    "https://www.cyber.gov.au/about-us/news/rss",

    # Google News (meget effektive til breaking)
    "https://news.google.com/rss/search?q=%22data+breach%22+OR+hacked+OR+ransomware+OR+%22zero-day%22+OR+%22zero+day%22&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=hack+OR+hacker+OR+%22security+breach%22+OR+%22cyber+attack%22&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=%22ransomware%22+OR+%22data+leak%22&hl=en-US&gl=US&ceid=US:en",
]

# Keywords der skal matche i overskriften (case-insensitive)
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

MAX_POSTS_PER_RUN = 15          # Max nye posts pr. time
# =====================

def load_seen():
    if STATE_FILE.exists():
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_seen(seen):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    # Behold kun de seneste 3000 for at holde filen rimelig
    seen_list = list(seen)[-3000:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(seen_list, f, indent=2)

def matches_keywords(title: str) -> bool:
    title_lower = title.lower()
    return any(kw in title_lower for kw in KEYWORDS)

def post_to_discord(title: str, link: str, source: str, published: str = None):
    embed = {
        "title": title[:256],
        "url": link,
        "color": 0xE74C3C,  # Rød
        "footer": {"text": source},
    }
    if published:
        embed["timestamp"] = published

    payload = {
        "content": "🚨 **Hack / Breach News**",
        "embeds": [embed]
    }

    try:
        r = requests.post(DISCORD_WEBHOOK, json=payload, timeout=15)
        r.raise_for_status()
        print(f"✅ Posted: {title}")
    except Exception as e:
        print(f"❌ Failed to post: {e}")

def main():
    if not DISCORD_WEBHOOK:
        print("ERROR: DISCORD_WEBHOOK_URL mangler i secrets")
        return

    seen = load_seen()
    new_items = []

    print(f"Tjekker {len(FEEDS)} feeds...")

    for feed_url in FEEDS:
        try:
            feed = feedparser.parse(feed_url)
            source = feed.feed.get("title", feed_url.split("/")[2] if "//" in feed_url else feed_url)

            for entry in feed.entries[:20]:  # Kig på de nyeste 20 per feed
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
            print(f"⚠️  Fejl ved feed {feed_url}: {e}")

    # Fjern eventuelle dubletter internt og begræns
    unique = {}
    for item in new_items:
        unique[item["guid"]] = item
    new_items = list(unique.values())[:MAX_POSTS_PER_RUN]

    if not new_items:
        print("Ingen nye relevante nyheder fundet.")
        return

    print(f"Fandt {len(new_items)} nye relevante nyheder. Poster...")

    for item in new_items:
        post_to_discord(
            title=item["title"],
            link=item["link"],
            source=item["source"],
            published=item["published"]
        )
        seen.add(item["guid"])

    save_seen(seen)
    print(f"Færdig. Posted {len(new_items)} nyheder.")

if __name__ == "__main__":
    main()
