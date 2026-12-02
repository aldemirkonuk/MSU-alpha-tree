-- view: v_second
-- layer: grain
-- grain: second
-- key: game_id, period, game_clock_s
-- reads: b_state_second, v_game
-- filters: period
-- clock: period, game_clock_s
-- served: no
-- Defined, not served: the table state_second is not built in the play-by-play pass of this prototype. A call
-- that needs this view answers no_data.
SELECT
  s.game_id,
  s.period,
  s.game_clock_s,
  s.score_home,
  s.score_away,
  s.score_home - s.score_away AS margin_home,
  s.team_in_possession,
  s.team_fouls_home,
  s.team_fouls_away,
  s.bonus_home,
  s.bonus_away,
  s.timeouts_left_home,
  s.timeouts_left_away,
  s.pass,
  g.state_version,
  g.known_at_utc
FROM b_state_second s
JOIN v_game g ON g.game_id = s.game_id
