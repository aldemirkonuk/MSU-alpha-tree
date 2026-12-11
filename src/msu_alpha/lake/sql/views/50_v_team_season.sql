-- view: v_team_season
-- layer: team_keyed
-- grain: team_season
-- key: season, team_id
-- reads: v_team_game
-- filters: season
-- served: yes
-- One row per team and season: sums of the team-game rows of the session. A rate is never stored here; the entry
-- point divides the summed components (ratio of sums).
SELECT
  season,
  team_id,
  COUNT(*) AS games,
  SUM(win) AS wins,
  SUM(game_minutes) AS game_minutes,
  SUM(possessions) AS possessions,
  SUM(opp_possessions) AS opp_possessions,
  SUM(points) AS points,
  SUM(opp_points) AS opp_points,
  SUM(fgm) AS fgm, SUM(fga) AS fga, SUM(fg3m) AS fg3m, SUM(fg3a) AS fg3a, SUM(ftm) AS ftm, SUM(fta) AS fta,
  SUM(oreb) AS oreb, SUM(dreb) AS dreb, SUM(ast) AS ast, SUM(stl) AS stl, SUM(blk) AS blk, SUM(tov) AS tov, SUM(pf) AS pf,
  SUM(opp_fgm) AS opp_fgm, SUM(opp_fga) AS opp_fga, SUM(opp_fg3m) AS opp_fg3m, SUM(opp_fg3a) AS opp_fg3a,
  SUM(opp_ftm) AS opp_ftm, SUM(opp_fta) AS opp_fta, SUM(opp_oreb) AS opp_oreb, SUM(opp_dreb) AS opp_dreb,
  SUM(opp_tov) AS opp_tov
FROM v_team_game
GROUP BY season, team_id
