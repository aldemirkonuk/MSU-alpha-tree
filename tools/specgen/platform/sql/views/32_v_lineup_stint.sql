-- view: v_lineup_stint
-- layer: grain
-- grain: lineup_stint
-- key: game_id, stint_key
-- reads: b_lineup_stints, v_game
-- filters: team_id, side, lineup_key, lineup_status
-- gate: pbp_status
-- served: yes
-- One row per lineup stint of one side. lineup_status is the gate result of the game: a stint of a game whose
-- lineups are unreliable is shown, with the status, and never silently dropped.
-- Not served yet (columns of the change set): player_ids, off_possessions, def_possessions, points_for, points_against.
SELECT
  s.game_id,
  s.stint_key,
  s.stint_num,
  CASE s.side WHEN 'home' THEN g.home_team_id WHEN 'away' THEN g.away_team_id END AS team_id,
  s.side,
  s.lineup AS lineup_key,
  s.from_period AS start_period,
  CAST(s.from_gc_ds AS DOUBLE) / 10 AS start_game_clock_s,
  s.to_period AS end_period,
  CAST(s.to_gc_ds AS DOUBLE) / 10 AS end_game_clock_s,
  CAST(s.duration_ds AS DOUBLE) / 10 AS duration_s,
  g.lineup_status,
  s.pass,
  g.pbp_status,
  g.state_version,
  g.known_at_utc
FROM b_lineup_stints s
JOIN v_game g ON g.game_id = s.game_id
