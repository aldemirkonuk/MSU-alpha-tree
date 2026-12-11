-- view: v_player_season
-- layer: grain
-- grain: player_season
-- key: season, team_id, player_id
-- reads: v_player_game
-- filters: season
-- served: yes
-- One row per player, team and season: sums of the player-game rows of the session.
SELECT
  season,
  team_id,
  player_id,
  COUNT(*) AS games,
  SUM(minutes) AS minutes,
  SUM(points) AS points,
  SUM(fgm) AS fgm, SUM(fga) AS fga, SUM(fg3m) AS fg3m, SUM(fg3a) AS fg3a, SUM(ftm) AS ftm, SUM(fta) AS fta,
  SUM(oreb) AS oreb, SUM(dreb) AS dreb, SUM(ast) AS ast, SUM(stl) AS stl, SUM(blk) AS blk, SUM(tov) AS tov, SUM(pf) AS pf
FROM v_player_game
GROUP BY season, team_id, player_id
