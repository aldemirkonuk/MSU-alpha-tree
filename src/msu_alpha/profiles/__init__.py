"""Stream G: player profiles and the shot-type list.

Contracts: config/player_profiles.yaml (the profile schema and its hard exclusions) and
config/movement_grammar/shot_types.yaml (level 1 from the feed, level 2 from video). Plan and state:
docs/build/STREAM_G.md. Filled profiles are private (<private root>/data/profiles/); the repo holds counts.
"""
