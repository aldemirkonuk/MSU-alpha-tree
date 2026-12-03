-- macro: focus_possession
-- layer: focus
-- grain: possession
-- parameters: focus_team_id
-- reads: v_possession, v_game, b_possessions
-- gate: pbp_status
-- The possessions of the games of one team, seen from that team: who has the ball (focus, other, none) and the
-- margin at the start. DuckDB form: CREATE MACRO focus_possession(focus_team_id) AS TABLE <this text>.
-- A focus view is a product: a game that failed the game gate gives no row here (DD-QL-8, rule X-16), as it
-- answers no_data through the entry point. Its rows stay in v_possession with the gate status.
SELECT
  p.game_id,
  p.possession_key,
  p.possession_id,
  CASE WHEN p.team_id IS NULL THEN 'none' WHEN p.team_id = focus_team_id THEN 'focus' ELSE 'other' END AS ball_focus,
  p.points,
  CASE WHEN g.home_team_id = focus_team_id THEN b.score_home_start - b.score_away_start
       ELSE b.score_away_start - b.score_home_start END AS margin_start_focus,
  p.duration_s
FROM v_possession p
JOIN v_game g ON g.game_id = p.game_id
JOIN b_possessions b ON b.game_id = p.game_id AND b.possession_key = p.possession_key
WHERE (g.home_team_id = focus_team_id OR g.away_team_id = focus_team_id)
  AND g.pbp_status IN ('ok', 'ok_with_gaps')
