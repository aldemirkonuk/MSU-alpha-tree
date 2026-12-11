-- view: v_team_game_x
-- layer: team_keyed
-- grain: team_game
-- key: game_id, team_id
-- reads: v_team_game, v_player_game, v_game, b_player_box, b_team_box, b_team_box_x, b_games_x, b_possessions
-- filters: season, site, side, opp_team_id, box_source, win
-- cut: tip_scheduled_utc
-- served: yes
-- default: no
-- Slice E3. Every column of v_team_game, then what the box-tier metrics need beside it. A binding reads this view
-- only when it names it. Nothing here is keyed by a team name or a fixed team id.
-- Roster columns are sums over the player rows of the same team and game (v_player_game: the official player box,
-- else the fold). They are null when a player row has no minutes (a fold row of a game whose lineups failed the gate).
-- An entropy is h = -sum q*log2(q) over players with a share q > 0 of the sum over the player rows, so the shares add
-- to 1 (a team rebound or a team turnover is in no player row). h_min_nominal and hhi_nominal divide by the nominal
-- player-minutes 200 + 25 per overtime instead (M-COACH-044).
-- rotation_n: players with at least a tenth of the game's minutes (Min% >= 10). n_eff_nominal = 1 / hhi_nominal.
-- Bench columns need the starter flag of the official player box; they are null for a fold row.
-- fast_break_points, points_in_paint, points_off_turnovers, tech_fouls, flagrant_fouls: the official team box only.
-- scoring_possessions: counted possessions of the fold in which the team scored; null when the game failed the gate.
-- won_*: 1 when the team has the better factor in the game, 0 when the other team has, 0.5 on an exact tie
-- (M-TEFF-053 with a tie band of 0). The turnover factor is per counted possession, the free-throw factor FTM / FGA.
WITH pr AS (
  SELECT p.game_id, p.team_id, p.minutes, p.game_minutes, p.points, p.ast, p.oreb, p.dreb, s.starter
  FROM v_player_game p
  LEFT JOIN b_player_box s ON s.game_id = p.game_id AND s.team_id = p.team_id AND s.player_id = p.player_id
),
roster AS (
  SELECT game_id, team_id,
         COUNT(*) AS roster_rows,
         CASE WHEN COUNT(minutes) = COUNT(*) THEN SUM(CASE WHEN minutes > 0 THEN 1 ELSE 0 END) END AS players_used,
         CASE WHEN COUNT(minutes) = COUNT(*) THEN SUM(minutes) END AS player_minutes,
         CASE WHEN COUNT(minutes) = COUNT(*) THEN SUM(CASE WHEN minutes * 10 >= game_minutes THEN 1 ELSE 0 END) END AS rotation_n,
         CASE WHEN COUNT(minutes) = COUNT(*) THEN SUM(minutes * minutes) END AS player_minutes_sq,
         CASE WHEN COUNT(minutes) = COUNT(*) THEN SUM(CASE WHEN minutes > 0 THEN minutes * LOG2(minutes) ELSE 0 END) END AS min_xlog,
         SUM(points) AS pts_sum, SUM(CASE WHEN points > 0 THEN points * LOG2(points) ELSE 0 END) AS pts_xlog,
         SUM(ast) AS ast_sum, SUM(CASE WHEN ast > 0 THEN ast * LOG2(ast) ELSE 0 END) AS ast_xlog,
         SUM(dreb) AS dreb_sum, SUM(CASE WHEN dreb > 0 THEN dreb * LOG2(dreb) ELSE 0 END) AS dreb_xlog,
         SUM(oreb) AS oreb_sum, SUM(CASE WHEN oreb > 0 THEN oreb * LOG2(oreb) ELSE 0 END) AS oreb_xlog,
         SUM(oreb + dreb) AS treb_sum,
         SUM(CASE WHEN oreb + dreb > 0 THEN (oreb + dreb) * LOG2(oreb + dreb) ELSE 0 END) AS treb_xlog,
         CASE WHEN COUNT(starter) > 0 THEN SUM(CASE WHEN starter THEN 1 ELSE 0 END) END AS starters,
         CASE WHEN COUNT(starter) > 0 THEN SUM(CASE WHEN starter THEN 0 ELSE points END) END AS bench_points,
         CASE WHEN COUNT(starter) > 0 THEN SUM(CASE WHEN starter THEN 0 ELSE minutes END) END AS bench_minutes
  FROM pr
  GROUP BY game_id, team_id
),
sc AS (
  SELECT game_id, side,
         SUM(CASE WHEN (side = 'home' AND points_home > 0) OR (side = 'away' AND points_away > 0) THEN 1 ELSE 0 END) AS scoring_possessions
  FROM b_possessions
  WHERE side IN ('home', 'away')
  GROUP BY game_id, side
),
fac AS (
  SELECT game_id, team_id,
         CAST(fgm + 0.5 * fg3m AS DOUBLE) / NULLIF(fga, 0) AS efg,
         CAST(opp_fgm + 0.5 * opp_fg3m AS DOUBLE) / NULLIF(opp_fga, 0) AS opp_efg,
         CAST(tov AS DOUBLE) / NULLIF(possessions, 0) AS to_pct,
         CAST(opp_tov AS DOUBLE) / NULLIF(opp_possessions, 0) AS opp_to_pct,
         CAST(oreb AS DOUBLE) / NULLIF(oreb + opp_dreb, 0) AS orb_pct,
         CAST(opp_oreb AS DOUBLE) / NULLIF(opp_oreb + dreb, 0) AS opp_orb_pct,
         CAST(ftm AS DOUBLE) / NULLIF(fga, 0) AS ftr,
         CAST(opp_ftm AS DOUBLE) / NULLIF(opp_fga, 0) AS opp_ftr
  FROM v_team_game
),
won AS (
  SELECT game_id, team_id,
         CASE WHEN efg > opp_efg THEN 1.0 WHEN efg < opp_efg THEN 0.0 WHEN efg = opp_efg THEN 0.5 END AS won_efg,
         CASE WHEN to_pct < opp_to_pct THEN 1.0 WHEN to_pct > opp_to_pct THEN 0.0 WHEN to_pct = opp_to_pct THEN 0.5 END AS won_to,
         CASE WHEN orb_pct > opp_orb_pct THEN 1.0 WHEN orb_pct < opp_orb_pct THEN 0.0 WHEN orb_pct = opp_orb_pct THEN 0.5 END AS won_orb,
         CASE WHEN ftr > opp_ftr THEN 1.0 WHEN ftr < opp_ftr THEN 0.0 WHEN ftr = opp_ftr THEN 0.5 END AS won_ftr
  FROM fac
)
SELECT
  t.game_id, t.team_id, t.side, t.site, t.opp_team_id, t.box_source, t.win, t.game_minutes, t.possessions,
  t.opp_possessions, t.points, t.opp_points, t.points_h1, t.points_h2,
  t.fgm, t.fga, t.fg3m, t.fg3a, t.ftm, t.fta, t.oreb, t.dreb, t.ast, t.stl, t.blk, t.tov, t.team_tov, t.pf,
  t.largest_lead,
  t.opp_fgm, t.opp_fga, t.opp_fg3m, t.opp_fg3a, t.opp_ftm, t.opp_fta, t.opp_oreb, t.opp_dreb, t.opp_ast, t.opp_stl,
  t.opp_blk, t.opp_tov, t.opp_pf,
  t.season, t.tip_scheduled_utc, t.possessions_source, t.opp_possessions_source, t.known_at_utc,
  1 - t.win AS loss,
  ABS(t.points - t.opp_points) AS abs_margin,
  g.overtime_periods,
  CASE WHEN g.overtime_periods > 0 THEN 1 ELSE 0 END AS overtime_game,
  gx.attendance,
  200 + 25 * g.overtime_periods AS nominal_minutes,
  r.roster_rows, r.players_used, r.rotation_n, r.player_minutes, r.player_minutes_sq,
  CASE WHEN r.player_minutes > 0 THEN CAST(r.player_minutes_sq AS DOUBLE) / (r.player_minutes * r.player_minutes) END AS hhi_min,
  CAST(r.player_minutes_sq AS DOUBLE) / ((200 + 25 * g.overtime_periods) * (200 + 25 * g.overtime_periods)) AS hhi_nominal,
  CASE WHEN r.player_minutes_sq > 0 THEN CAST((200 + 25 * g.overtime_periods) * (200 + 25 * g.overtime_periods) AS DOUBLE) / r.player_minutes_sq END AS n_eff_nominal,
  CASE WHEN r.player_minutes > 0 THEN LOG2(r.player_minutes) - CAST(r.min_xlog AS DOUBLE) / r.player_minutes END AS h_min,
  CAST(r.player_minutes * LOG2(200 + 25 * g.overtime_periods) - r.min_xlog AS DOUBLE) / (200 + 25 * g.overtime_periods) AS h_min_nominal,
  CASE WHEN r.pts_sum > 0 THEN LOG2(r.pts_sum) - CAST(r.pts_xlog AS DOUBLE) / r.pts_sum END AS h_pts,
  CASE WHEN r.ast_sum > 0 THEN LOG2(r.ast_sum) - CAST(r.ast_xlog AS DOUBLE) / r.ast_sum END AS h_ast,
  CASE WHEN r.dreb_sum > 0 THEN LOG2(r.dreb_sum) - CAST(r.dreb_xlog AS DOUBLE) / r.dreb_sum END AS h_dreb,
  CASE WHEN r.oreb_sum > 0 THEN LOG2(r.oreb_sum) - CAST(r.oreb_xlog AS DOUBLE) / r.oreb_sum END AS h_oreb,
  CASE WHEN r.treb_sum > 0 THEN LOG2(r.treb_sum) - CAST(r.treb_xlog AS DOUBLE) / r.treb_sum END AS h_treb,
  r.starters, r.bench_points, r.bench_minutes,
  x.fast_break_points, x.points_in_paint, x.points_off_turnovers,
  ox.fast_break_points AS opp_fast_break_points, ox.points_in_paint AS opp_points_in_paint,
  ox.points_off_turnovers AS opp_points_off_turnovers,
  b.tech_fouls, b.flagrant_fouls, ob.tech_fouls AS opp_tech_fouls, ob.flagrant_fouls AS opp_flagrant_fouls,
  CASE WHEN t.possessions IS NOT NULL THEN COALESCE(sc.scoring_possessions, 0) END AS scoring_possessions,
  w.won_efg, w.won_to, w.won_orb, w.won_ftr,
  w.won_efg + w.won_to + w.won_orb + w.won_ftr AS factors_won_half,
  CASE WHEN w.won_efg + w.won_to + w.won_orb + w.won_ftr IS NOT NULL
       THEN (CASE WHEN w.won_efg = 1 THEN 1 ELSE 0 END) + (CASE WHEN w.won_to = 1 THEN 1 ELSE 0 END)
          + (CASE WHEN w.won_orb = 1 THEN 1 ELSE 0 END) + (CASE WHEN w.won_ftr = 1 THEN 1 ELSE 0 END) END AS factors_won_strict
FROM v_team_game t
JOIN v_game g ON g.game_id = t.game_id
LEFT JOIN roster r ON r.game_id = t.game_id AND r.team_id = t.team_id
LEFT JOIN sc ON sc.game_id = t.game_id AND sc.side = t.side
LEFT JOIN won w ON w.game_id = t.game_id AND w.team_id = t.team_id
LEFT JOIN b_games_x gx ON gx.game_id = t.game_id
LEFT JOIN b_team_box_x x ON x.game_id = t.game_id AND x.team_id = t.team_id AND t.box_source = 'official'
LEFT JOIN b_team_box_x ox ON ox.game_id = t.game_id AND ox.team_id = t.opp_team_id AND t.box_source = 'official'
LEFT JOIN b_team_box b ON b.game_id = t.game_id AND b.team_id = t.team_id AND t.box_source = 'official'
LEFT JOIN b_team_box ob ON ob.game_id = t.game_id AND ob.team_id = t.opp_team_id AND t.box_source = 'official'
