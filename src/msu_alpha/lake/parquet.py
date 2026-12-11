"""The one partition writer and reader of the lake (cross_item.layout.file_rules, rule X-1).

One Parquet file and one row group per partition; rows sorted by the table's key; a fixed column list and type per
table, so every file of a table has the same schema; footer metadata schema_version, output_key, config_hash,
code_version, content_hash; nothing of the run inside. Two builds of the same input give byte-equal files.
"""
from __future__ import annotations

import json

from msu_alpha.lake import keys
from msu_alpha.lake.paths import ensure_private

SCHEMA_VERSION = "0.1.0"
COMPRESSION = "zstd"                  # query_layer.params.parquet_compression
STATS = ("points", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf")
_I = [(s, "i") for s in STATS]
# type letters: s text, i 64-bit integer, f double, b boolean, j a list or object stored as canonical JSON text
TABLES = {
    "pbp_plays": {"stage": "pbp_parse", "order": lambda r: r["file_index"], "columns": [
        ("source", "s"), ("game_id", "s"), ("pbp_version_id", "s"), ("file_index", "i"), ("source_play_id", "s"),
        ("occurrence", "i"), ("period", "i"), ("seconds_remaining", "i"), ("source_order_index", "i"),
        ("row_sha256", "s"), ("fold_input_sha256", "s"), ("body", "s")]},
    "games": {"stage": "games_ingest", "order": lambda r: r["game_id"], "id": "game_id", "columns": [
        ("game_id", "s"), ("season", "i"), ("season_type", "s"), ("status", "s"), ("home_team_id", "i"),
        ("away_team_id", "i"), ("neutral_site", "b"), ("home_away_source", "s"), ("home_score", "i"),
        ("away_score", "i"), ("overtime_periods", "i"), ("conference_game", "b"), ("tip_scheduled_utc", "s")]},
    "team_box": {"stage": "team_box_ingest", "order": lambda r: str(r["team_id"]), "columns": [
        ("game_id", "s"), ("team_id", "i"), ("source", "s"), *_I, ("team_tov", "i"), ("tech_fouls", "i"),
        ("flagrant_fouls", "i"), ("largest_lead", "i"), ("game_minutes", "f"), ("possessions_source", "f")]},
    "player_box": {"stage": "player_box_ingest", "order": lambda r: (str(r["team_id"]), str(r["player_id"])), "columns": [
        ("game_id", "s"), ("team_id", "i"), ("player_id", "i"), ("source", "s"), ("minutes", "f"), *_I,
        ("starter", "b")]},
    "events": {"stage": "events_from_pbp", "id": "event_id",
               "order": lambda r: (r["period"], -r["seconds_remaining"], r["source_order_index"]), "columns": [
        ("game_id", "s"), ("pass", "s"), ("event_id", "s"), ("source_play_id", "s"), ("occurrence", "i"),
        ("period", "i"), ("seconds_remaining", "i"), ("source_order_index", "i"), ("order_index", "i"),
        ("order_source", "s"), ("play_type", "s"), ("side", "s"), ("team_id", "i"), ("home_score", "i"),
        ("away_score", "i"), ("scoring_play", "b"), ("shooting_play", "b"), ("score_value", "i"), ("play_text", "s"),
        ("participant_ids", "j"), ("shot", "j"), ("floor_home", "j"), ("floor_away", "j"), ("floor_unknown", "i")]},
    "state_transitions": {"stage": "state_fold", "id": "transition_id",
                          "order": lambda r: (r["period"], -r["game_clock_ds"], r["order_index"]), "columns": [
        ("game_id", "s"), ("pass", "s"), ("transition_id", "s"), ("ttype", "s"), ("subtype", "s"), ("period", "i"),
        ("game_clock_ds", "i"), ("order_index", "i"), ("team", "s"), ("flow_from", "s"), ("flow_to", "s"),
        ("changes", "j"), ("player_ids", "j"), ("source_event_id", "s"), ("dq", "s")]},
    "state_segments": {"stage": "state_fold", "id": "segment_id", "order": lambda r: r["segment_id"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("segment_id", "s"), ("dimension", "s"), ("dim_key", "s"), ("value", "s"),
        ("from_period", "i"), ("from_gc_ds", "i"), ("from_order", "i"), ("to_period", "i"), ("to_gc_ds", "i"),
        ("to_order", "i"), ("opened_by_transition_id", "s"), ("src", "s"), ("dq", "s")]},
    "game_gate_results": {"stage": "game_gate", "id": "game_id", "order": lambda r: r["game_id"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("untyped_transitions", "i"), ("segment_breaks", "i"),
        ("view_cells_differ", "i"), ("minority_side_share", "f"), ("periods_missing", "i"), ("clock_gap_max_s", "i"),
        ("final_score_equal", "b"), ("points_credited_equal", "b"), ("possession_diff_max", "i"),
        ("breaks_spec_fault", "i"), ("breaks_source_gap", "i"), ("breaks_label_fault", "i"), ("breaks_lineup", "i"),
        ("breaks_unclassified", "i"), ("unknown_floor_labels", "i"), ("pbp_status", "s"), ("lineup_status", "s"),
        ("state_version", "s")]},
    "possessions": {"stage": "possessions_chances", "id": "possession_key", "order": lambda r: r["possession_key"],
                    "columns": [
        ("game_id", "s"), ("pass", "s"), ("possession_key", "s"), ("possession_id", "i"), ("side", "s"),
        ("start_transition_id", "s"), ("end_transition_id", "s"), ("period", "i"), ("from_gc_ds", "i"),
        ("to_gc_ds", "i"), ("score_home_start", "i"), ("score_away_start", "i"), ("points_home", "i"),
        ("points_away", "i"), ("n_chances", "i")]},
    "chances": {"stage": "possessions_chances", "id": "chance_key", "order": lambda r: r["chance_key"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("chance_key", "s"), ("chance_id", "i"), ("possession_key", "s"),
        ("side", "s"), ("start_transition_id", "s"), ("end_transition_id", "s"), ("period", "i"), ("from_gc_ds", "i"),
        ("to_gc_ds", "i"), ("points_home", "i"), ("points_away", "i")]},
    "lineup_stints": {"stage": "lineup_stints", "id": "stint_key", "order": lambda r: r["stint_key"], "columns": [
        ("game_id", "s"), ("pass", "s"), ("stint_key", "s"), ("stint_num", "i"), ("side", "s"), ("lineup", "s"),
        ("n_players", "i"), ("start_transition_id", "s"), ("end_transition_id", "s"), ("from_period", "i"),
        ("from_gc_ds", "i"), ("to_period", "i"), ("to_gc_ds", "i"), ("duration_ds", "i")]},
    "team_game_pbp": {"stage": "box_from_pbp", "id": "row_id", "order": lambda r: r["row_id"], "columns": [
        ("row_id", "s"), ("game_id", "s"), ("pass", "s"), ("team_id", "i"), ("side", "s"), *_I,
        ("points_by_period", "j"), ("team_tov", "i"), ("possessions", "i"), ("largest_lead", "i"),
        ("game_seconds", "i")]},
    "player_game_pbp": {"stage": "box_from_pbp", "id": "row_id", "order": lambda r: r["row_id"], "columns": [
        ("row_id", "s"), ("game_id", "s"), ("pass", "s"), ("team_id", "i"), ("player_id", "i"), ("side", "s"),
        ("seconds_played", "i"), *_I]},
}


class SchemaError(ValueError):
    """Rows that do not fit the column list of their table."""


def json_columns(table: str) -> tuple:
    return tuple(c for c, t in TABLES[table]["columns"] if t == "j")


def arrow_schema(table: str):
    import pyarrow as pa

    types = {"s": pa.string(), "i": pa.int64(), "f": pa.float64(), "b": pa.bool_(), "j": pa.string()}
    return pa.schema([(c, types[t]) for c, t in TABLES[table]["columns"]])


def flatten(table: str, rows: list) -> list:
    """Rows in the table's order and column order; a list or object column as canonical JSON text."""
    spec = TABLES[table]
    cols = [c for c, _ in spec["columns"]]
    known, js = set(cols), set(json_columns(table))
    rows = sorted(rows, key=spec["order"])
    for r in rows:
        extra = set(r) - known
        if extra:
            raise SchemaError(f"{table}: columns {sorted(extra)} are not in the table's column list")
    if spec.get("id"):
        ids = [r[spec["id"]] for r in rows]
        if len(ids) != len(set(ids)):
            raise SchemaError(f"{table}: row ids collide")
    floats = {c for c, t in spec["columns"] if t == "f"}
    out = []
    for r in rows:
        flat = {}
        for c in cols:
            v = r.get(c)
            if v is not None and c in js:
                v = keys.canonical_json(v).decode("utf-8")
            elif v is not None and c in floats:
                v = float(v)
            flat[c] = v
        out.append(flat)
    return out


def decode(table: str, flat: list) -> list:
    js = json_columns(table)
    if not js:
        return flat
    return [{k: (json.loads(v) if k in js and v is not None else v) for k, v in r.items()} for r in flat]


def write(path, table: str, rows: list, output_key: str, code_version: str, config_hash: str) -> dict:
    """-> {rows (as stored, decoded), n_rows, bytes, content_hash, file_sha256}. Temp name, then rename."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    flat = flatten(table, rows)
    content = keys.content_hash(flat)
    meta = {"schema_version": SCHEMA_VERSION, "output_key": output_key, "content_hash": content,
            "config_hash": config_hash, "code_version": code_version}
    try:
        tbl = pa.Table.from_pylist(flat, schema=arrow_schema(table))
    except (pa.ArrowInvalid, pa.ArrowTypeError, TypeError, ValueError) as e:
        raise SchemaError(f"{table}: a value does not fit its column type ({type(e).__name__})") from None
    path = ensure_private(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(".part-0.parquet.tmp")
    pq.write_table(tbl.replace_schema_metadata(meta), tmp, row_group_size=max(1, len(flat)), compression=COMPRESSION)
    tmp.replace(path)
    back = pq.read_table(path).to_pylist()
    if back != flat:
        raise SchemaError(f"{table}: the stored rows do not read back as written")
    return {"rows": decode(table, back), "n_rows": len(flat), "bytes": path.stat().st_size, "content_hash": content,
            "file_sha256": keys.file_sha256(path)}


def read(path, table: str) -> list:
    import pyarrow.parquet as pq

    return decode(table, pq.read_table(path).to_pylist())


def n_rows(path) -> int:
    import pyarrow.parquet as pq

    return pq.ParquetFile(path).metadata.num_rows
