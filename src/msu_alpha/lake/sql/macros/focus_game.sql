-- macro: focus_game
-- layer: focus
-- grain: game
-- parameters: focus_team_id
-- reads: v_team_game
-- The games of one team, seen from that team. There is no default team: the caller names it (DD-TN-2).
-- DuckDB form: CREATE MACRO focus_game(focus_team_id) AS TABLE <this text>.
SELECT
  t.game_id,
  t.team_id AS focus_team_id,
  t.opp_team_id AS other_team_id,
  t.side AS side_focus,
  t.site AS site_focus,
  g.score_f AS score_focus,
  g.score_o AS score_other,
  g.score_f - g.score_o AS margin_focus,
  t.win AS win_focus
FROM v_team_game t
JOIN (
  SELECT game_id, home_team_id AS team_id, home_score AS score_f, away_score AS score_o FROM v_game
  UNION ALL
  SELECT game_id, away_team_id AS team_id, away_score AS score_f, home_score AS score_o FROM v_game
) g ON g.game_id = t.game_id AND g.team_id = t.team_id
WHERE t.team_id = focus_team_id
