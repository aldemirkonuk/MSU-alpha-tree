-- view: v_possession
-- layer: grain
-- grain: possession
-- key: game_id, possession_key
-- reads: b_possessions, v_game
-- filters: team_id, defense_team_id, side, start_period
-- clock: end_period, end_game_clock_s
-- gate: pbp_status
-- served: yes
-- One row per possession of the fold. A row with side none holds points that fell while no possession was open
-- (a break of the play-by-play, kept so that the points of a game add up); it has no team and no number.
-- Not served yet (columns of the change set): n_oreb, end_type.
SELECT
  p.game_id,
  p.possession_key,
  p.possession_num,
  CASE p.side WHEN 'home' THEN g.home_team_id WHEN 'away' THEN g.away_team_id END AS team_id,
  CASE p.side WHEN 'home' THEN g.away_team_id WHEN 'away' THEN g.home_team_id END AS defense_team_id,
  p.side,
  p.period AS start_period,
  CAST(p.from_gc_ds AS DOUBLE) / 10 AS start_game_clock_s,
  p.period AS end_period,
  CAST(p.to_gc_ds AS DOUBLE) / 10 AS end_game_clock_s,
  CAST(p.from_gc_ds - p.to_gc_ds AS DOUBLE) / 10 AS duration_s,
  CASE p.side WHEN 'home' THEN p.points_home WHEN 'away' THEN p.points_away ELSE p.points_home + p.points_away END AS points,
  p.n_chances,
  p.pass,
  g.pbp_status,
  g.state_version,
  g.known_at_utc
FROM b_possessions p
JOIN v_game g ON g.game_id = p.game_id
