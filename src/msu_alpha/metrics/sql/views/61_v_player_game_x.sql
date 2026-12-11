-- view: v_player_game_x
-- layer: team_keyed
-- grain: player_game
-- key: game_id, team_id, player_id
-- reads: v_player_game, v_team_game, b_player_box, b_player_box_x
-- filters: season, site, side, box_source
-- cut: tip_scheduled_utc
-- served: yes
-- default: no
-- Slice E3. Every column of v_player_game, then the totals of the player's team (team_) and of the other team (opp_)
-- in the same game, which the Oliver ratings and the rate statistics of a player need. A binding reads this view
-- only when it names it.
-- played: 1 when the row has minutes above 0. cats_10: how many of points, rebounds, assists, steals and blocks
-- reach 10 (double-double at 2, triple-double at 3). game_score: Hollinger's Game Score of the row (M-IMP-044).
-- starter, ejected and the publisher's own ratings (ortg_source, drtg_source, usage_source, game_score_source) are
-- read from the official player box only; they are null on a fold row.
SELECT
  p.game_id, p.team_id, p.player_id, p.side, p.site, p.box_source, p.minutes,
  p.points, p.fgm, p.fga, p.fg3m, p.fg3a, p.ftm, p.fta, p.oreb, p.dreb, p.ast, p.stl, p.blk, p.tov, p.pf,
  p.season, p.tip_scheduled_utc, p.game_minutes, p.team_fga, p.team_fta, p.team_tov, p.team_oreb, p.opp_dreb,
  p.known_at_utc,
  t.points AS team_points, t.fgm AS team_fgm, t.fg3m AS team_fg3m, t.fg3a AS team_fg3a, t.ftm AS team_ftm,
  t.dreb AS team_dreb, t.ast AS team_ast, t.stl AS team_stl, t.blk AS team_blk, t.pf AS team_pf,
  t.opp_points, t.opp_fgm, t.opp_fga, t.opp_fg3m, t.opp_fg3a, t.opp_ftm, t.opp_fta, t.opp_oreb, t.opp_ast,
  t.opp_stl, t.opp_blk, t.opp_tov, t.opp_pf,
  t.possessions AS team_possessions, t.opp_possessions, t.possessions_source AS team_possessions_source,
  t.opp_possessions_source,
  CASE WHEN p.minutes > 0 THEN 1 WHEN p.minutes IS NOT NULL THEN 0 END AS played,
  (CASE WHEN p.points >= 10 THEN 1 ELSE 0 END) + (CASE WHEN p.oreb + p.dreb >= 10 THEN 1 ELSE 0 END)
    + (CASE WHEN p.ast >= 10 THEN 1 ELSE 0 END) + (CASE WHEN p.stl >= 10 THEN 1 ELSE 0 END)
    + (CASE WHEN p.blk >= 10 THEN 1 ELSE 0 END) AS cats_10,
  p.points + 0.4 * p.fgm - 0.7 * p.fga - 0.4 * (p.fta - p.ftm) + 0.7 * p.oreb + 0.3 * p.dreb + p.stl + 0.7 * p.ast
    + 0.7 * p.blk - 0.4 * p.pf - p.tov AS game_score,
  CASE WHEN s.starter THEN 1 WHEN s.starter IS NOT NULL THEN 0 END AS starter,
  CASE WHEN x.ejected THEN 1 WHEN x.ejected IS NOT NULL THEN 0 END AS ejected,
  x.ortg_source, x.drtg_source, x.usage_source, x.game_score_source
FROM v_player_game p
JOIN v_team_game t ON t.game_id = p.game_id AND t.team_id = p.team_id
LEFT JOIN b_player_box s ON s.game_id = p.game_id AND s.team_id = p.team_id AND s.player_id = p.player_id
     AND p.box_source = 'official'
LEFT JOIN b_player_box_x x ON x.game_id = p.game_id AND x.team_id = p.team_id AND x.player_id = p.player_id
     AND p.box_source = 'official'
