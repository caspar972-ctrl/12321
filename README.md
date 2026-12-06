# Hack News → Discord

Automatisk overvågning af cybersecurity / hacking / data breach-nyheder.

Kører hver time via GitHub Actions og poster relevante overskrifter til Discord.

## Opsætning

1. Opret et nyt **public** GitHub repository
2. Upload disse filer (bevar mappestrukturen):
   - `.github/workflows/hack-news.yml`
   - `scripts/hack_news_to_discord.py`
3. Gå til **Settings → Secrets and variables → Actions**
4. Tilføj secret:
   - Name: `DISCORD_WEBHOOK_URL`
   - Value: din Discord webhook URL
5. Gå til **Actions** → vælg workflowet → **Run workflow** for at teste

## Filer

- `.github/workflows/hack-news.yml` → GitHub Actions workflow
- `scripts/hack_news_to_discord.py` → Selve scriptet
- `state/seen.json` → Oprettes automatisk (holder styr på allerede set nyheder)
