-- view: v_frame
-- layer: grain
-- grain: frame
-- key: game_id, video_id, frame_index
-- reads: b_state_frame, v_game
-- filters: period
-- clock: period, game_clock_s
-- served: no
-- Defined, not served: the table state_frame needs the video passes. A call that needs this view answers no_data.
SELECT
  f.game_id,
  f.video_id,
  f.frame_index,
  f.period,
  f.game_clock_s,
  f.score_home,
  f.score_away,
  f.score_home - f.score_away AS margin_home,
  f.team_in_possession,
  f.lineup_home,
  f.lineup_away,
  f.pass,
  g.state_version
FROM b_state_frame f
JOIN v_game g ON g.game_id = f.game_id
