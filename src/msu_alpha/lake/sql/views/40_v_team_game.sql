-- view: v_team_game
-- layer: team_keyed
-- grain: team_game
-- key: game_id, team_id
-- reads: v_game, b_team_box, b_team_game_pbp, b_events
-- filters: season, site, side, opp_team_id, box_source, win
-- cut: tip_scheduled_utc
-- served: yes
-- Two rows per game, one per team, with the other team's numbers in opp_ columns (relative to the row's team).
-- Box numbers (DD-QL-4): the official box when the session holds one for the team and game (box_source = official),
-- else the counts of the fold (box_source = pbp_fold). One row never mixes the two.
-- The fold's numbers are read only for a game that passed the game gate (pbp_status ok or ok_with_gaps): a game
-- that failed has no fold row here, so a team without an official box has no row at all and a call answers no_data.
-- possessions are always the fold's count (the registry's own definition); possessions_source is the publisher's.
-- points_h1 and points_h2 are read from the score track of the events (the official team box holds no period column).
-- Added to the change set's column list by the reference prototype: season, tip_scheduled_utc, possessions_source,
-- opp_possessions_source (proposal PP-QL-1 of the pack).
WITH sides AS (
  SELECT game_id, season, tip_scheduled_utc, neutral_site, known_at_utc, 'home' AS side,
         home_team_id AS team_id, away_team_id AS opp_team_id, home_score AS score, away_score AS opp_score
  FROM v_game
  UNION ALL
  SELECT game_id, season, tip_scheduled_utc, neutral_site, known_at_utc, 'away' AS side,
         away_team_id AS team_id, home_team_id AS opp_team_id, away_score AS score, home_score AS opp_score
  FROM v_game
),
fold AS (
  SELECT f.game_id, f.team_id, f.side, f.game_seconds, f.possessions,
         f.points, f.fgm, f.fga, f.fg3m, f.fg3a, f.ftm, f.fta, f.oreb, f.dreb, f.ast, f.stl, f.blk, f.tov, f.team_tov, f.pf,
         f.largest_lead
  FROM b_team_game_pbp f
  JOIN v_game g ON g.game_id = f.game_id
  WHERE g.pbp_status IN ('ok', 'ok_with_gaps')
),
box AS (
  SELECT 'official' AS box_source, t.game_id, t.team_id, t.game_minutes, t.possessions_source,
         t.points, t.fgm, t.fga, t.fg3m, t.fg3a, t.ftm, t.fta, t.oreb, t.dreb, t.ast, t.stl, t.blk, t.tov, t.team_tov, t.pf,
         t.largest_lead
  FROM b_team_box t
  UNION ALL
  SELECT 'pbp_fold' AS box_source, f.game_id, f.team_id, CAST(f.game_seconds AS DOUBLE) / 60 AS game_minutes,
         NULL AS possessions_source,
         f.points, f.fgm, f.fga, f.fg3m, f.fg3a, f.ftm, f.fta, f.oreb, f.dreb, f.ast, f.stl, f.blk, f.tov, f.team_tov, f.pf,
         f.largest_lead
  FROM fold f
  WHERE NOT EXISTS (SELECT 1 FROM b_team_box t WHERE t.game_id = f.game_id AND t.team_id = f.team_id)
),
halves AS (
  SELECT e.game_id, e.side,
         SUM(CASE WHEN e.period = 1 THEN e.score_value ELSE 0 END) AS points_h1,
         SUM(CASE WHEN e.period = 2 THEN e.score_value ELSE 0 END) AS points_h2
  FROM b_events e
  JOIN v_game g ON g.game_id = e.game_id
  WHERE e.scoring_play AND g.pbp_status IN ('ok', 'ok_with_gaps')
  GROUP BY e.game_id, e.side
)
SELECT
  s.game_id,
  s.team_id,
  s.side,
  CASE WHEN s.neutral_site THEN 'neutral' ELSE s.side END AS site,
  s.opp_team_id,
  b.box_source,
  CASE WHEN s.score > s.opp_score THEN 1 ELSE 0 END AS win,
  b.game_minutes,
  f.possessions,
  fo.possessions AS opp_possessions,
  b.points,
  o.points AS opp_points,
  h.points_h1,
  h.points_h2,
  b.fgm, b.fga, b.fg3m, b.fg3a, b.ftm, b.fta, b.oreb, b.dreb, b.ast, b.stl, b.blk, b.tov, b.team_tov, b.pf,
  b.largest_lead,
  o.fgm AS opp_fgm, o.fga AS opp_fga, o.fg3m AS opp_fg3m, o.fg3a AS opp_fg3a, o.ftm AS opp_ftm, o.fta AS opp_fta,
  o.oreb AS opp_oreb, o.dreb AS opp_dreb, o.ast AS opp_ast, o.stl AS opp_stl, o.blk AS opp_blk, o.tov AS opp_tov,
  o.pf AS opp_pf,
  s.season,
  s.tip_scheduled_utc,
  b.possessions_source,
  o.possessions_source AS opp_possessions_source,
  s.known_at_utc
FROM sides s
JOIN box b ON b.game_id = s.game_id AND b.team_id = s.team_id
JOIN box o ON o.game_id = s.game_id AND o.team_id = s.opp_team_id
LEFT JOIN fold f ON f.game_id = s.game_id AND f.team_id = s.team_id
LEFT JOIN fold fo ON fo.game_id = s.game_id AND fo.team_id = s.opp_team_id
LEFT JOIN halves h ON h.game_id = s.game_id AND h.side = s.side
