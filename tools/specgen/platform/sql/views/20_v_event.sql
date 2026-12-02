-- view: v_event
-- layer: grain
-- grain: event
-- key: game_id, event_id
-- reads: b_events, v_game
-- filters: period, side, team_id, event_type_code, scoring_play
-- clock: period, game_clock_s
-- gate: pbp_status
-- served: yes
-- One row per play-by-play event. team_id is read from the game row by side, not from the source's team field.
-- pbp_status is the gate result of the game; the entry point reads only rows of a game that passed (ALG-QL-2).
-- Not served yet (columns of the change set): player_id_1, player_id_2, possession_key, chance_key (see the pack).
SELECT
  e.game_id,
  e.event_id,
  e.period,
  e.seconds_remaining AS game_clock_s,
  e.order_index,
  e.side,
  CASE e.side WHEN 'home' THEN g.home_team_id WHEN 'away' THEN g.away_team_id END AS team_id,
  e.play_type AS event_type_code,
  e.score_value,
  e.scoring_play,
  e.home_score AS home_score_after,
  e.away_score AS away_score_after,
  e.pass,
  g.pbp_status,
  g.state_version,
  g.known_at_utc
FROM b_events e
JOIN v_game g ON g.game_id = e.game_id
