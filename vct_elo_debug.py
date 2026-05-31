"""
VCT ELO — Deep Diagnostic Script
Run this BEFORE vct_elo.py to understand what's in your CSVs.
"""
import pandas as pd
import os

INPUT_DIR        = r"C:\Users\chell\Downloads\Claude"
MATCH_INDEX_CSV  = os.path.join(INPUT_DIR, "vct_2026_match_index.csv")
PLAYER_STATS_CSV = os.path.join(INPUT_DIR, "vct_2026_player_stats.csv")

print("=" * 65)
print("  VCT ELO — Deep Diagnostic")
print("=" * 65)

# ── Match index ───────────────────────────────────────────────────
print("\n── MATCH INDEX ──────────────────────────────────────────────")
matches = pd.read_csv(MATCH_INDEX_CSV)
print(f"Shape     : {matches.shape}")
print(f"Columns   : {list(matches.columns)}")
print(f"Dtypes    :\n{matches.dtypes}")
print(f"\nFirst 5 rows:\n{matches.head(5).to_string()}")
print(f"\nmatch_id samples (raw) : {matches['match_id'].head(10).tolist()}")
print(f"match_id dtype         : {matches['match_id'].dtype}")

# ── Player stats ──────────────────────────────────────────────────
print("\n── PLAYER STATS ─────────────────────────────────────────────")
stats = pd.read_csv(PLAYER_STATS_CSV)
print(f"Shape     : {stats.shape}")
print(f"Columns   : {list(stats.columns)}")
print(f"Dtypes    :\n{stats.dtypes}")
print(f"\nFirst 5 rows:\n{stats.head(5).to_string()}")
print(f"\nmatch_id samples (raw) : {stats['match_id'].head(10).tolist()}")
print(f"match_id dtype         : {stats['match_id'].dtype}")

# ── Match ID overlap ──────────────────────────────────────────────
print("\n── MATCH ID OVERLAP ─────────────────────────────────────────")
idx_ids   = set(matches['match_id'].astype(str).str.strip())
stats_ids = set(stats['match_id'].astype(str).str.strip())
overlap   = idx_ids & stats_ids
only_idx  = idx_ids - stats_ids
only_stat = stats_ids - idx_ids

print(f"IDs in match index only : {len(only_idx)}  (sample: {list(only_idx)[:5]})")
print(f"IDs in stats only       : {len(only_stat)} (sample: {list(only_stat)[:5]})")
print(f"IDs in BOTH             : {len(overlap)}  (sample: {list(overlap)[:5]})")

if not overlap:
    print("\n  *** CRITICAL: No match_id values overlap between the two files! ***")
    print("  This is why Maps processed = 0.")
    print("  Check for leading/trailing spaces, integer vs string mismatch,")
    print("  or the wrong CSV files being loaded.")

# ── Per-match team count check ────────────────────────────────────
print("\n── TEAMS PER MATCH+MAP (first 10 matches) ───────────────────")
stats['match_id_str'] = stats['match_id'].astype(str).str.strip()
stats['map_clean'] = stats['map'].astype(str).str.strip()

sample_ids = list(stats['match_id_str'].unique())[:10]
for mid in sample_ids:
    mrows = stats[stats['match_id_str'] == mid]
    for mp in mrows['map_clean'].unique()[:3]:
        mprows = mrows[mrows['map_clean'] == mp]
        teams  = mprows['team'].dropna().unique()
        print(f"  match={mid}  map={mp:<20}  teams={list(teams)}")

print("\nDone. Share this output to diagnose further.")
