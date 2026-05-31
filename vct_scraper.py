"""
VCT 2026 vlr.gg Scraper  (fixed)
==================================
Fixes applied vs previous version:
  1. get_stat() now takes ONLY span[0] (overall value) — prevents concatenating
     overall+attack+defence into one string.
  2. Player name is cleaned by stripping the trailing team tag suffix
     (e.g. "kiNggLEV" -> player="kiNgg", team="LEV").
  3. Team is derived from the player name suffix using a whitelist of known
     VCT team tags — the DOM "team" div was unreliable.
  4. Only the first 10 rows of each table are scraped per map (5 per team),
     skipping the aggregate "All Maps" section entirely.
  5. map_name is cleaned at scrape time (strips PICK/BAN suffixes).

Outputs:
  vct_2026_match_index.csv   — one row per match
  vct_2026_player_stats.csv  — one row per player per map

Usage:
  pip install requests beautifulsoup4 pandas
  python vct_scraper.py
"""

import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import os
import re

# ── Configuration ──────────────────────────────────────────────────────────────
PAGES            = 50
DELAY            = 2.0
OUTPUT_DIR       = r"C:\Users\chell\Downloads\Claude"
MATCH_INDEX_CSV  = os.path.join(OUTPUT_DIR, "vct_2026_match_index.csv")
PLAYER_STATS_CSV = os.path.join(OUTPUT_DIR, "vct_2026_player_stats.csv")
CHECKPOINT_EVERY = 10
ROWS_PER_TABLE   = 10    # 5 players per team × 2 tables = 10 rows per map
# ──────────────────────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

VCT_2026_KEYWORDS = [
    "Champions Tour 2026",
    "VCT 2026",
    "Masters Santiago",
    "Masters London",
    "VCT Champions 2026",
    "Kickoff 2026",
]

# Full whitelist of known VCT team tags (longest first so greedy match works)
# Includes non-ASCII tags like KRÜ
VCT_TEAM_TAGS = sorted([
    "100T", "MIBR", "LOUD", "NAVI", "ZETA", "ENVY", "NOVA", "NEON",
    "LEV", "NRG", "PRX", "SEN", "FNC", "BLG", "EDG", "FPX", "GEN",
    "TH", "T1", "C9", "EG", "FS", "FUR", "FUT", "GE", "GX", "JDG",
    "KC", "M8", "NS", "TE", "TL", "TS", "VIT", "VL", "AG", "BBL",
    "DFM", "DRG", "EF", "KRX", "KRÜ", "PCF", "RRQ", "TEC", "TYL",
    "ULF", "WOL", "XLG", "G2",
], key=len, reverse=True)   # longest first to avoid partial matches

KNOWN_MAPS = [
    "Ascent", "Bind", "Breeze", "Corrode", "Fracture", "Haven",
    "Icebox", "Lotus", "Pearl", "Split", "Sunset", "Abyss"
]


def clean_map_name(raw: str) -> str:
    """'FracturePICK' -> 'Fracture', 'Split' -> 'Split'."""
    if not isinstance(raw, str):
        return "Unknown"
    for m in KNOWN_MAPS:
        if raw.lower().startswith(m.lower()):
            return m
    cleaned = re.sub(r'[A-Z]{2,}$', '', raw).strip()
    return cleaned if cleaned else "Unknown"


def extract_player_and_team(raw_name: str):
    """
    Split 'kiNggLEV' -> ('kiNgg', 'LEV')
    Uses a whitelist of VCT team tags (longest first to avoid partial matches).
    Falls back to regex for unknown tags.
    """
    raw = raw_name.strip()
    for tag in VCT_TEAM_TAGS:
        if raw.endswith(tag) and len(raw) > len(tag):
            return raw[: -len(tag)], tag
    # Fallback: uppercase+digit suffix 2–4 chars
    m = re.search(r'([A-Z0-9]{2,4})$', raw)
    if m:
        tag = m.group(1)
        name = raw[: -len(tag)]
        if name:
            return name, tag
    return raw, ""


def is_vct_2026(event_text: str) -> bool:
    lower = event_text.lower()
    return any(kw.lower() in lower for kw in VCT_2026_KEYWORDS)


def get_stat_overall(cols: list, idx: int) -> str:
    """
    Extract ONLY the first (overall) span value from a stat cell.
    vlr.gg stat cells contain 3 spans: [overall, attack-side, defence-side].
    Taking span[0] prevents concatenated strings like '235260212'.
    """
    try:
        cell = cols[idx]
        spans = cell.select("span")
        if spans:
            return spans[0].get_text(strip=True)
        return cell.get_text(strip=True)
    except Exception:
        return None


def get_match_ids(pages: int = PAGES, delay: float = DELAY) -> pd.DataFrame:
    """Scrape results pages and return VCT 2026 match metadata."""
    matches  = []
    seen_ids = set()
    base_url = "https://www.vlr.gg/matches/results"

    print(f"[Step 1] Scanning {pages} results pages for VCT 2026 matches...")

    for page in range(1, pages + 1):
        url = f"{base_url}?page={page}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            print(f"  ⚠  Page {page} failed: {e}")
            time.sleep(delay)
            continue

        items = soup.select("a.match-item")
        if not items:
            print(f"  No items on page {page}. Stopping.")
            break

        page_hits = 0
        for m in items:
            href      = m.get("href", "")
            event_tag = m.select_one(".match-item-event")
            date_tag  = m.select_one(".match-item-time")
            teams     = m.select(".match-item-vs-team-name")

            if not event_tag or not href:
                continue

            event_text = event_tag.get_text(separator=" ", strip=True)
            if not is_vct_2026(event_text):
                continue

            parts    = href.strip("/").split("/")
            match_id = parts[0] if parts else ""
            if not match_id or match_id in seen_ids:
                continue
            seen_ids.add(match_id)

            team_names = [t.get_text(strip=True) for t in teams]
            matches.append({
                "match_id": match_id,
                "event":    event_text,
                "date":     date_tag.get_text(strip=True) if date_tag else "",
                "team1":    team_names[0] if len(team_names) > 0 else "",
                "team2":    team_names[1] if len(team_names) > 1 else "",
                "url":      "https://www.vlr.gg" + href,
            })
            page_hits += 1

        print(f"  Page {page:>3}: +{page_hits:>3} VCT 2026 matches  "
              f"(total: {len(matches)})")
        time.sleep(delay)

    df = pd.DataFrame(matches)
    print(f"\n  Found {len(df)} unique VCT 2026 matches.\n")
    return df


def scrape_match(match_url: str, match_id: str, event: str) -> list:
    """
    Scrape per-map player stats from a single VCT match page.
    Returns a list of dicts — one per player per map, 10 rows max per map.
    """
    try:
        response = requests.get(match_url, headers=HEADERS, timeout=20)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
    except Exception as e:
        print(f"    ✗ {match_url}: {e}")
        return []

    rows         = []
    map_sections = soup.select("div.vm-stats-game")

    if not map_sections:
        return []

    for section in map_sections:
        # ── Map name ──────────────────────────────────────────
        map_tag  = section.select_one(".map div:first-child")
        map_raw  = map_tag.get_text(strip=True) if map_tag else "Unknown"
        map_name = clean_map_name(map_raw)

        # Skip the "All Maps" aggregate section entirely
        if map_name == "Unknown":
            continue

        # ── Map score ─────────────────────────────────────────
        score_tags = section.select(".score")
        score = (
            f"{score_tags[0].get_text(strip=True)}-"
            f"{score_tags[1].get_text(strip=True)}"
            if len(score_tags) >= 2 else ""
        )

        # ── Per-team stat tables ───────────────────────────────
        tables     = section.select("table.wf-table-inset")
        map_rows   = []

        for table in tables:
            tbody_rows = table.select("tbody tr")

            # Take only the first 5 rows (one per player) from each table
            for row in tbody_rows[:5]:
                cols = row.select("td")
                if len(cols) < 10:
                    continue

                # ── Player name & team ─────────────────────────
                # The player cell contains the IGN with team tag appended,
                # e.g. "kiNggLEV". Split to get clean name and team tag.
                player_raw        = cols[0].get_text(strip=True).split("\n")[0].strip()
                player_name, team = extract_player_and_team(player_raw)

                # ── Agent ──────────────────────────────────────
                agent_img = cols[1].select_one("img")
                agent = ""
                if agent_img:
                    agent = (agent_img.get("title", "")
                             or agent_img.get("alt", "")).strip()

                # ── Stats — span[0] only (overall value) ───────
                # Columns: [player, agent, ACS, K, D, A, KD_diff, KAST, ADR, HS_pct, FK, FD]
                map_rows.append({
                    "match_id":  match_id,
                    "event":     event,
                    "map":       map_name,
                    "map_score": score,
                    "team":      team,
                    "player":    player_name,
                    "agent":     agent,
                    "ACS":       get_stat_overall(cols, 2),
                    "K":         get_stat_overall(cols, 3),
                    "D":         get_stat_overall(cols, 4),
                    "A":         get_stat_overall(cols, 5),
                    "KD_diff":   get_stat_overall(cols, 6),
                    "KAST":      get_stat_overall(cols, 7),
                    "ADR":       get_stat_overall(cols, 8),
                    "HS_pct":    get_stat_overall(cols, 9),
                    "FK":        get_stat_overall(cols, 10),
                    "FD":        get_stat_overall(cols, 11),
                })

        # Safety cap: never more than 10 rows per map (2 teams × 5 players)
        rows.extend(map_rows[:ROWS_PER_TABLE])

    return rows


def load_existing_ids(csv_path: str) -> set:
    if os.path.exists(csv_path):
        try:
            existing = pd.read_csv(csv_path, usecols=["match_id"])
            ids = set(existing["match_id"].astype(str).unique())
            print(f"  Resuming: {len(ids)} match IDs already in {csv_path}")
            return ids
        except Exception:
            pass
    return set()


def _checkpoint_save(rows: list, already_scraped: set):
    new_df = pd.DataFrame(rows)
    if os.path.exists(PLAYER_STATS_CSV) and already_scraped:
        existing_df = pd.read_csv(PLAYER_STATS_CSV)
        combined = pd.concat([existing_df, new_df], ignore_index=True)
        combined.drop_duplicates(
            subset=["match_id", "map", "player"], keep="last"
        ).to_csv(PLAYER_STATS_CSV, index=False)
    else:
        new_df.to_csv(PLAYER_STATS_CSV, index=False)
    print(f"    ↳ Checkpoint saved ({len(rows)} rows so far)")


def run():
    print("=" * 60)
    print("  VCT 2026 vlr.gg Scraper  (fixed)")
    print("=" * 60)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print(f"  Output folder: {OUTPUT_DIR}\n")

    # Step 1 — collect match IDs
    matches_df = get_match_ids(pages=PAGES, delay=DELAY)
    if matches_df.empty:
        print("No VCT 2026 matches found. Check VCT_2026_KEYWORDS or increase PAGES.")
        return

    matches_df.to_csv(MATCH_INDEX_CSV, index=False)
    print(f"  Saved match index → {MATCH_INDEX_CSV}\n")

    # Step 2 — skip already-scraped matches
    already_scraped = load_existing_ids(PLAYER_STATS_CSV)
    to_scrape = matches_df[
        ~matches_df["match_id"].astype(str).isin(already_scraped)
    ].reset_index(drop=True)

    total  = len(to_scrape)
    if total == 0:
        print("All matches already scraped. Nothing to do.")
        return

    print(f"[Step 2] Scraping stats for {total} matches...\n")

    all_rows = []
    failed   = []

    for i, row in to_scrape.iterrows():
        print(f"  [{i+1}/{total}] {row['team1']} vs {row['team2']}  |  {row['event']}")
        rows = scrape_match(row["url"], str(row["match_id"]), row["event"])

        if rows:
            all_rows.extend(rows)
            print(f"          ✓ {len(rows)} player-map rows")
        else:
            failed.append(row["match_id"])
            print(f"          ✗ No data returned")

        if (i + 1) % CHECKPOINT_EVERY == 0 and all_rows:
            _checkpoint_save(all_rows, already_scraped)

        time.sleep(DELAY)

    # Step 3 — final save
    print(f"\n[Step 3] Saving final output...")
    if all_rows:
        new_df = pd.DataFrame(all_rows)
        if os.path.exists(PLAYER_STATS_CSV) and already_scraped:
            existing_df = pd.read_csv(PLAYER_STATS_CSV)
            final_df = pd.concat([existing_df, new_df], ignore_index=True)
        else:
            final_df = new_df

        final_df.to_csv(PLAYER_STATS_CSV, index=False)

        print(f"\n  ✓ {PLAYER_STATS_CSV}")
        print(f"    {len(final_df):,} total player-map rows")
        print(f"    {final_df['match_id'].nunique():,} unique matches")
        print(f"    {final_df['player'].nunique():,} unique players")
        print(f"    {final_df['team'].nunique():,} unique teams")

        if failed:
            print(f"\n  ⚠  {len(failed)} matches returned no data: {failed}")

        print("\n  Preview (first 5 rows):")
        print(final_df[['player','team','map','ACS','K','D','KAST','ADR']].head(5).to_string(index=False))
    else:
        print("  No rows collected.")

    print("\nDone.")


if __name__ == "__main__":
    run()
