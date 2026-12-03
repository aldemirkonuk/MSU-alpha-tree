-- view: v_chance
-- layer: grain
-- grain: chance
-- key: game_id, chance_key
-- reads: b_chances, v_game
-- filters: team_id, side, start_period
-- clock: end_period, end_game_clock_s
-- gate: pbp_status
-- served: yes
-- One row per chance of the fold (a new chance opens at an offensive rebound).
-- chance_id is the number of the chance inside the game (schema/tables). Not served yet (columns of the change
-- set): end_type, and chance_number, the number inside the possession.
SELECT
  c.game_id,
  c.chance_key,
  c.possession_key,
  c.chance_id,
  CASE c.side WHEN 'home' THEN g.home_team_id WHEN 'away' THEN g.away_team_id END AS team_id,
  c.side,
  c.period AS start_period,
  CAST(c.from_gc_ds AS DOUBLE) / 10 AS start_game_clock_s,
  c.period AS end_period,
  CAST(c.to_gc_ds AS DOUBLE) / 10 AS end_game_clock_s,
  CAST(c.from_gc_ds - c.to_gc_ds AS DOUBLE) / 10 AS time_used_s,
  CASE c.side WHEN 'home' THEN c.points_home WHEN 'away' THEN c.points_away ELSE c.points_home + c.points_away END AS points,
  c.pass,
  g.pbp_status,
  g.state_version,
  g.known_at_utc
FROM b_chances c
JOIN v_game g ON g.game_id = c.game_id
