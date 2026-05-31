# VCT Masters London 2026 — Analytics Pipeline

A data pipeline that scrapes VCT match data from vlr.gg, builds a per-player ELO rating system, and feeds a PowerBI analytics dashboard covering the 2026 VCT season (Kickoff to Stage 1).

---

## Project Overview

| Component | Description |
|---|---|
| `vct_scraper.py` | Scrapes VCT match data and player stats from vlr.gg |
| `vct_elo.py` | Builds per-player ELO ratings from cleaned match data |
| `vct_elo_debug.py` | Diagnostic tool for validating CSV structure before running ELO |

---

## Pipeline

```
vlr.gg → vct_scraper.py → vct_2026_player_stats.csv
                        → vct_2026_match_index.csv
                               ↓
                         vct_elo.py
                               ↓
                  vct_2026_elo_ratings.csv
                  vct_2026_elo_history.csv
                               ↓
                  PowerBI Dashboard (VCT_Dataset.pbix)
```

---

## Setup

```bash
pip install requests beautifulsoup4 pandas numpy
```

---

## Usage

### Step 1 — Scrape match data

```bash
python vct_scraper.py
```

Configure at the top of the file:
- `PAGES` — number of vlr.gg results pages to scan (default 50)
- `DELAY` — seconds between requests (default 2.0)
- `OUTPUT_DIR` — folder to save CSV outputs

Outputs:
- `vct_2026_match_index.csv` — one row per match
- `vct_2026_player_stats.csv` — one row per player per map

### Step 2 — Run ELO system

```bash
python vct_elo.py
```

Configure at the top of the file:
- `INPUT_DIR` — folder containing the scraper output CSVs
- `OUTPUT_DIR` — folder to save ELO output CSVs

Outputs:
- `vct_2026_elo_ratings.csv` — final player ELO standings
- `vct_2026_elo_history.csv` — match-by-match ELO progression

### Step 3 — Debug (optional)

If ELO returns no results, run the diagnostic first:

```bash
python vct_elo_debug.py
```

This prints column names, sample values, match ID overlap, and teams per map to identify any data issues.

---

## ELO System

**Starting ELO:** 1000 for every player

**Player rating** is computed per map from raw stats:
```
rating = 0.40 × (ACS/200) + 0.25 × (K/D) + 0.20 × (KAST/70%) + 0.15 × (ADR/130)
```

**Win probability** uses the standard ELO formula:
```
P(A beats B) = 1 / (1 + 10^((ELO_B - ELO_A) / 400))
```

**Actual score** is continuous [0, 1] based on win/loss and performance margin vs opponent average rating.

**ELO delta** = K × (actual − expected), where K scales with performance extremity (base 32, max 48).

---

## Data Coverage

- **Period:** VCT 2026 Kickoff to Stage 1
- **Matches:** 318
- **Player-map rows:** 8,210
- **Players:** 284 across 49 teams
- **Filtered for Masters London:** 12 qualified teams, 67 players

---

## Masters London Qualified Teams

| Abbreviation | Team |
|---|---|
| TH | Team Heretics |
| VIT | Team Vitality |
| FUT | FUT Esports |
| PRX | Paper Rex |
| FS | FULL SENSE |
| GE | Global Esports |
| G2 | G2 Esports |
| LEV | Leviatán |
| NRG | NRG |
| EDG | EDward Gaming |
| XLG | Xi Lai Gaming |
| DRG | Dragon Ranger Gaming |

---

## Swiss Stage Simulation

The ELO ratings power a Swiss stage simulator that:
- Runs 10,000 simulated brackets
- Enforces the double-elimination format
- Applies the no-rematch rule across all rounds
- Outputs qualification % and elimination % per team

**Qualification likelihood (10,000 simulations):**

| Team | Qual % | Elim % |
|---|---|---|
| NRG | 63.7% | 36.3% |
| XLG | 60.5% | 39.5% |
| LEV | 49.9% | 50.1% |
| DRG | 49.1% | 50.8% |
| GE | 48.4% | 51.6% |
| VIT | 44.0% | 56.0% |
| FUT | 35.3% | 64.7% |
| FS | 30.5% | 69.5% |

---

## Notes

- Data sourced from [vlr.gg](https://www.vlr.gg) — please review their Terms of Service before scraping
- The scraper uses a 2-second delay between requests to avoid server strain
- Raw stat columns in the CSV are concatenated (overall/attack/defence) — the ELO script cleans these inline
- Credit vlr.gg as the data source in any public use

---

## Author

Shivnarayan Chella Raghavendran
