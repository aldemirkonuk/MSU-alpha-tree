-- view: v_player_game
-- layer: team_keyed
-- grain: player_game
-- key: game_id, team_id, player_id
-- reads: b_player_box, b_player_game_pbp, v_team_game, v_game
-- filters: season, site, side, box_source
-- cut: tip_scheduled_utc
-- served: yes
-- One row per player and game. Box numbers (DD-QL-4): the official player box when the session holds one for the
-- player's team and game, else the counts of the fold (only of a game that passed the game gate). Minutes of a fold row are null when the game's lineups did
-- not pass the gate (lineup_status is not ok): the stored seconds are kept, the view does not serve them.
-- A player rate needs the totals of his team and of the other team, so the row carries them (team_ and opp_ columns,
-- relative to the row's team) and the length of the game. Added to the change set's column list by the reference prototype:
-- season, tip_scheduled_utc, game_minutes, team_fga, team_fta, team_tov, team_oreb, opp_dreb (proposal PP-QL-2).
WITH box AS (
  SELECT 'official' AS box_source, p.game_id, p.team_id, p.player_id, CAST(p.minutes AS DOUBLE) AS minutes,
         p.points, p.fgm, p.fga, p.fg3m, p.fg3a, p.ftm, p.fta, p.oreb, p.dreb, p.ast, p.stl, p.blk, p.tov, p.pf
  FROM b_player_box p
  UNION ALL
  SELECT 'pbp_fold' AS box_source, f.game_id, f.team_id, f.player_id,
         CASE WHEN g.lineup_status = 'ok' THEN CAST(f.seconds_played AS DOUBLE) / 60 END AS minutes,
         f.points, f.fgm, f.fga, f.fg3m, f.fg3a, f.ftm, f.fta, f.oreb, f.dreb, f.ast, f.stl, f.blk, f.tov, f.pf
  FROM b_player_game_pbp f
  JOIN v_game g ON g.game_id = f.game_id
  WHERE g.pbp_status IN ('ok', 'ok_with_gaps')
    AND NOT EXISTS (SELECT 1 FROM b_player_box p WHERE p.game_id = f.game_id AND p.team_id = f.team_id)
)
SELECT
  b.game_id,
  b.team_id,
  b.player_id,
  t.side,
  t.site,
  b.box_source,
  b.minutes,
  b.points, b.fgm, b.fga, b.fg3m, b.fg3a, b.ftm, b.fta, b.oreb, b.dreb, b.ast, b.stl, b.blk, b.tov, b.pf,
  t.season,
  t.tip_scheduled_utc,
  t.game_minutes,
  t.fga AS team_fga,
  t.fta AS team_fta,
  t.tov AS team_tov,
  t.oreb AS team_oreb,
  t.opp_dreb,
  t.known_at_utc
FROM box b
JOIN v_team_game t ON t.game_id = b.game_id AND t.team_id = b.team_id
