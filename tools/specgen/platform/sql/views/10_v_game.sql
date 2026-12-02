-- view: v_game
-- layer: grain
-- grain: game
-- key: game_id
-- reads: b_games, b_game_gate_results, c_bound
-- filters: season, neutral_site, pbp_status, lineup_status
-- served: yes
-- One row per game. Sides are home and away; the two team ids are the only mapping from a side to a team (rule X-5).
-- state_version and known_at_utc come from the catalogue of the session (rule X-6), never from a content partition.
SELECT
  g.game_id,
  g.season,
  g.home_team_id,
  g.away_team_id,
  g.neutral_site,
  g.home_away_source,
  g.home_score,
  g.away_score,
  g.overtime_periods,
  g.tip_scheduled_utc,
  q.pbp_status,
  q.lineup_status,
  (SELECT 'sv-' || SUBSTR(MAX(c.output_key), 4) FROM c_bound c
    WHERE c.game_id = g.game_id AND c.table_name = 'state_transitions') AS state_version,
  (SELECT MAX(c.known_from_utc) FROM c_bound c WHERE c.game_id = g.game_id) AS known_at_utc
FROM b_games g
LEFT JOIN b_game_gate_results q ON q.game_id = g.game_id
