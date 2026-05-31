"""
VCT 2026 ELO Rating System  (with inline CSV cleaning)
========================================================
Reads the raw scraped CSV, cleans all concatenated columns in-memory,
then runs the ELO engine. No re-scraping needed.

Column mapping (scraper offset by 1 due to capturing RATING col):
  CSV 'ACS'     -> VLR rating  e.g. "1.441.551.32" -> 1.44
  CSV 'K'       -> ACS         e.g. 235260212       -> 235
  CSV 'D'       -> K           e.g. 231310          -> 23
  CSV 'A'       -> D           e.g. "/1486/"        -> 14
  CSV 'KD_diff' -> A (assists) (not used in ELO)
  CSV 'KAST'    -> KD_diff     (not used in ELO)
  CSV 'ADR'     -> KAST%       e.g. "88%92%85%"     -> 88
  CSV 'HS_pct'  -> ADR         e.g. 164182147       -> 164
  CSV 'FK'      -> HS%         (not used in ELO)
  CSV 'FD'      -> FK          e.g. 101.0           -> 1

ELO Logic
----------
- Everyone starts at 1000 ELO.
- Per the user's instruction, player performance = VLR rating (first value
  from the ACS column, which is the overall match rating, e.g. 1.44).
- Matches processed chronologically by match_id integer.
- For each map: expected score from ELO difference; actual score is
  continuous [0,1] based on win/loss and performance margin vs opponent avg.
- ELO delta = K * (actual - expected). K scales with performance margin.
"""

import pandas as pd
import numpy as np
import os
import re

# ── Configuration ──────────────────────────────────────────────────────────────
INPUT_DIR        = r"C:\Users\chell\Downloads\Claude"
OUTPUT_DIR       = r"C:\Users\chell\Downloads\Claude"

PLAYER_STATS_CSV = os.path.join(INPUT_DIR,  "vct_2026_player_stats.csv")
MATCH_INDEX_CSV  = os.path.join(INPUT_DIR,  "vct_2026_match_index.csv")
ELO_FINAL_CSV    = os.path.join(OUTPUT_DIR, "vct_2026_elo_ratings.csv")
ELO_HISTORY_CSV  = os.path.join(OUTPUT_DIR, "vct_2026_elo_history.csv")

STARTING_ELO  = 1000
K_BASE        = 32
K_SCALE       = 16
RATING_SCALE  = 0.5
# ──────────────────────────────────────────────────────────────────────────────


# ── CSV cleaning helpers ───────────────────────────────────────────────────────

def clean_rating(v):
    """'1.441.551.32' -> 1.44  (VLR overall rating, used as performance metric)"""
    m = re.match(r'^(-?\d+\.\d{2})', str(v).strip())
    return float(m.group(1)) if m else None

def clean_acs(v):
    """235260212 -> 235  (first ACS value from concatenated int)"""
    s = re.sub(r'[^0-9]', '', str(v))
    if not s:
        return None
    if len(s) >= 3:
        c = int(s[:3])
        if 50 <= c <= 499:
            return c
    if len(s) >= 2:
        c = int(s[:2])
        if 50 <= c <= 499:
            return c
    return int(s[0]) if s else None

def clean_k(v):
    """231310 -> 23  (K from concat int, max 2 leading digits ≤ 60)"""
    s = re.sub(r'[^0-9]', '', str(v))
    if not s:
        return None
    val = int(s[:2]) if len(s) >= 2 else int(s)
    return val if val <= 60 else int(s[0])

def clean_d(v):
    """/1486/ -> 14  (D from slash-wrapped concat, max 2 leading digits ≤ 50)"""
    s = re.sub(r'[^0-9]', '', str(v))
    if not s:
        return None
    val = int(s[:2]) if len(s) >= 2 else int(s)
    return val if val <= 50 else int(s[0])

def clean_kast(v):
    """'88%92%85%' -> 88  (KAST% overall)"""
    m = re.match(r'^(\d+)%', str(v).strip())
    return int(m.group(1)) if m else None

def clean_adr(v):
    """164182147 -> 164  (ADR from concat int, first 2-3 digits ≤ 400)"""
    s = re.sub(r'[^0-9]', '', str(v))
    if not s:
        return None
    if len(s) >= 3:
        c = int(s[:3])
        if c <= 400:
            return c
    if len(s) >= 2:
        c = int(s[:2])
        if c <= 400:
            return c
    return int(s[0]) if s else None

def clean_fk(v):
    """101.0 -> 1  (FK: first digit of concat int stored in FD column)"""
    s = re.sub(r'[^0-9]', '', str(v).split('.')[0])
    return int(s[0]) if s else 0

def clean_csv(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply all column cleaning to a raw scraped stats DataFrame.
    Returns a new DataFrame with correctly named, single-value columns.
    """
    out = pd.DataFrame()
    out['match_id']     = df['match_id'].astype(str).str.strip()
    out['event']        = df['event'].fillna('')
    out['map']          = df['map'].fillna('Unknown')
    out['map_score']    = df['map_score'].fillna('')
    out['team']         = df['team'].fillna('')
    out['player']       = df['player'].fillna('').astype(str).str.strip()
    out['agent']        = df['agent'].fillna('')

    # The user wants player performance = VLR rating (CSV 'ACS' col = overall rating)
    out['rating']       = df['ACS'].apply(clean_rating)

    # Cleaned stat columns (correctly renamed)
    out['ACS']          = df['K'].apply(clean_acs)
    out['K']            = df['D'].apply(clean_k)
    out['D']            = df['A'].apply(clean_d)
    out['KAST']         = df['ADR'].apply(clean_kast)
    out['ADR']          = df['HS_pct'].apply(clean_adr)
    out['FK']           = df['FD'].apply(clean_fk)
    # KD_diff and HS_pct columns were already correct in the original CSV
    out['KD_diff']      = df['KD_diff']
    out['HS_pct']       = df['FK'].apply(
        lambda v: int(re.match(r'^(\d+)%', str(v)).group(1))
        if re.match(r'^(\d+)%', str(v)) else None
    )

    # For rows where rating is null (some regions omit it),
    # fall back to an ACS-based proxy so the ELO engine always has a value
    acs_proxy = out['ACS'].fillna(200) / 200
    out['rating'] = out['rating'].combine_first(acs_proxy.round(2))

    return out


# ── ELO helpers ───────────────────────────────────────────────────────────────

def expected_score(player_elo: float, opp_avg_elo: float) -> float:
    return 1.0 / (1.0 + 10.0 ** ((opp_avg_elo - player_elo) / 400.0))


def actual_score(won_map: bool, player_rating: float, opp_avg_rating: float) -> float:
    """
    Continuous actual score [0,1].
    Win base=0.75, loss base=0.25.
    Performance margin vs opponent average shifts score toward 1.0 or 0.5.
    """
    base   = 0.75 if won_map else 0.25
    margin = player_rating - opp_avg_rating
    shift  = float(np.tanh(margin * RATING_SCALE))
    if won_map:
        score = base + (1.0 - base) * ((shift + 1.0) / 2.0)
    else:
        score = base + (0.5  - base) * ((shift + 1.0) / 2.0)
    return round(float(np.clip(score, 0.0, 1.0)), 4)


def k_factor(player_rating: float, opp_avg_rating: float) -> float:
    margin = abs(player_rating - opp_avg_rating)
    return round(float(K_BASE + K_SCALE * np.tanh(margin * RATING_SCALE)), 2)


def parse_map_score(score_str: str):
    try:
        parts = str(score_str).strip().split("-")
        if len(parts) == 2:
            return int(parts[0]), int(parts[1])
    except Exception:
        pass
    return None, None


# ── Main ──────────────────────────────────────────────────────────────────────

def run():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("=" * 65)
    print("  VCT 2026 ELO Rating System")
    print("=" * 65)

    # ── Load & clean ──────────────────────────────────────────────
    print("\n[1/4] Loading and cleaning CSV...")
    try:
        raw = pd.read_csv(PLAYER_STATS_CSV)
    except FileNotFoundError as e:
        print(f"\n  ERROR: {e}")
        return

    print(f"  Raw rows   : {len(raw):,}")
    stats = clean_csv(raw)
    stats = stats[
        stats['player'].notna() &
        (stats['player'] != '') &
        (stats['map'] != 'Unknown')
    ]
    print(f"  Clean rows : {len(stats):,}  (dropped Unknown maps and blank players)")
    print(f"  Rating nulls remaining: {stats['rating'].isna().sum()}")

    # ── Sort chronologically ──────────────────────────────────────
    print("\n[2/4] Sorting matches chronologically...")
    stats['_mid_int'] = pd.to_numeric(stats['match_id'], errors='coerce')
    ordered_match_ids = (
        stats[['match_id', '_mid_int']]
        .drop_duplicates('match_id')
        .sort_values('_mid_int')['match_id']
        .tolist()
    )
    print(f"  Unique matches: {len(ordered_match_ids)}")
    print(f"  Unique maps   : {sorted(stats['map'].unique())}")
    print(f"  Sample ratings: {stats['rating'].describe().round(3).to_dict()}")

    # ── ELO engine ────────────────────────────────────────────────
    print("\n[3/4] Running ELO engine...")
    elo            = {}
    history        = []
    processed_maps = 0
    skipped_maps   = 0

    for match_id in ordered_match_ids:
        match_rows = stats[stats['match_id'] == match_id]
        if match_rows.empty:
            continue

        for map_name in match_rows['map'].unique():
            map_rows = match_rows[match_rows['map'] == map_name].copy()
            map_rows = map_rows[
                map_rows['team'].notna() &
                (map_rows['team'].str.strip() != '')
            ]

            teams = map_rows['team'].unique()
            if len(teams) < 2:
                skipped_maps += 1
                continue

            processed_maps += 1
            team_a, team_b = teams[0], teams[1]
            rows_a = map_rows[map_rows['team'] == team_a]
            rows_b = map_rows[map_rows['team'] == team_b]

            def avg_elo(rows, _elo=elo):
                vals = [_elo.get(str(p).strip(), STARTING_ELO)
                        for p in rows['player']]
                return float(np.mean(vals)) if vals else float(STARTING_ELO)

            elo_a     = avg_elo(rows_a)
            elo_b     = avg_elo(rows_b)
            avg_rat_a = float(rows_a['rating'].fillna(1.0).mean())
            avg_rat_b = float(rows_b['rating'].fillna(1.0).mean())

            # Determine map winner from map_score
            sample_score = ''
            if 'map_score' in map_rows.columns:
                non_null = map_rows['map_score'].dropna()
                if len(non_null):
                    sample_score = str(non_null.iloc[0])

            s1, s2     = parse_map_score(sample_score)
            team_a_won = (avg_rat_a >= avg_rat_b) if s1 is None else (s1 > s2)
            team_b_won = not team_a_won

            for _, prow in map_rows.iterrows():
                player = str(prow['player']).strip()
                team   = prow['team']
                if not player or player == 'nan':
                    continue

                p_elo          = elo.get(player, STARTING_ELO)
                p_rat          = float(prow['rating']) if pd.notna(prow['rating']) else 1.0
                on_a           = (team == team_a)
                opp_avg_elo    = elo_b    if on_a else elo_a
                opp_avg_rating = avg_rat_b if on_a else avg_rat_a
                won            = team_a_won if on_a else team_b_won

                exp     = expected_score(p_elo, opp_avg_elo)
                act     = actual_score(won, p_rat, opp_avg_rating)
                k       = k_factor(p_rat, opp_avg_rating)
                delta   = round(k * (act - exp), 2)
                new_elo = round(p_elo + delta, 2)

                elo[player] = new_elo

                history.append({
                    'match_id':       match_id,
                    'event':          prow.get('event', ''),
                    'map':            map_name,
                    'map_score':      sample_score,
                    'team':           team,
                    'player':         player,
                    'agent':          prow.get('agent', ''),
                    'rating':         round(p_rat, 4),
                    'ACS':            prow.get('ACS', ''),
                    'K':              prow.get('K', ''),
                    'D':              prow.get('D', ''),
                    'KAST':           prow.get('KAST', ''),
                    'ADR':            prow.get('ADR', ''),
                    'won_map':        won,
                    'elo_before':     round(p_elo, 2),
                    'elo_delta':      delta,
                    'elo_after':      new_elo,
                    'expected_score': round(exp, 4),
                    'actual_score':   round(act, 4),
                    'k_factor':       k,
                    'opp_avg_rating': round(opp_avg_rating, 4),
                })

    print(f"\n  Maps processed : {processed_maps}")
    print(f"  Maps skipped   : {skipped_maps}")

    # ── Build standings ───────────────────────────────────────────
    print("\n[4/4] Building final ELO standings...")

    if not elo:
        print("\n  ERROR: No ELO data computed.")
        return

    history_df = pd.DataFrame(history)

    final_df = (
        pd.DataFrame([{'player': p, 'final_elo': round(e, 2)}
                      for p, e in elo.items()])
        .sort_values('final_elo', ascending=False)
        .reset_index(drop=True)
    )
    final_df.index     += 1
    final_df.index.name = 'rank'

    if not history_df.empty:
        summary = (
            history_df.groupby('player')
            .agg(
                team        = ('team',    'last'),
                maps_played = ('map',     'count'),
                maps_won    = ('won_map', 'sum'),
                avg_rating  = ('rating',  'mean'),
                avg_ACS     = ('ACS',     'mean'),
                total_delta = ('elo_delta','sum'),
                peak_elo    = ('elo_after','max'),
                agents_used = ('agent',
                               lambda x: ', '.join(sorted(x.dropna().unique())))
            )
            .reset_index()
        )
        summary['win_rate']    = (summary['maps_won'] / summary['maps_played'] * 100).round(1)
        summary['avg_rating']  = summary['avg_rating'].round(3)
        summary['avg_ACS']     = summary['avg_ACS'].round(1)
        summary['total_delta'] = summary['total_delta'].round(2)
        final_df = final_df.merge(summary, on='player', how='left')

    final_df.to_csv(ELO_FINAL_CSV)
    history_df.to_csv(ELO_HISTORY_CSV, index=False)

    cols = [c for c in ['player','team','final_elo','avg_rating','avg_ACS',
                         'maps_played','win_rate','peak_elo'] if c in final_df.columns]

    print(f"\n  Saved: {ELO_FINAL_CSV}")
    print(f"  Saved: {ELO_HISTORY_CSV}")
    print(f"\n  Players ranked  : {len(final_df)}")
    print(f"  Map-player rows : {len(history_df):,}")

    print("\n  ── Top 20 ──────────────────────────────────────────────────")
    print(final_df.head(20)[cols].to_string(index=True))
    print("\n  ── Bottom 10 ───────────────────────────────────────────────")
    print(final_df.tail(10)[cols].to_string(index=True))
    print("\nDone.")


if __name__ == "__main__":
    run()
