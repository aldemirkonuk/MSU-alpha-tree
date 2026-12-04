# Market collector on this Mac

`install_agent.sh` sets up a launchd user agent, label `com.msualpha.markets`, that keeps
`python -m msu_alpha.markets run` alive: it starts at login and is restarted after a crash or a reboot.
`uninstall_agent.sh` stops it and removes the plist; the data stays.

## The Mac must be awake

launchd runs nothing while the Mac sleeps, so nothing is collected in that time and a snapshot that fell due
then is lost (a closing line can still be read back afterwards from a source that reports it; in-play values
cannot). The loop makes the missing stretch visible: when a cycle comes later than it was due, it writes a
`GAP` line to `logs/collector.log` and a line to `logs/gaps.jsonl` with the last cycle, the due time and the
seconds missed. On game days keep the Mac on power with sleep off (System Settings, or `caffeinate -s`).

## What is where

| What | Where |
|---|---|
| Virtual environment (pyyaml, pyarrow only) | `~/MSU-Alpha-3-private/venv-markets` |
| Data: raw responses, snapshot tables, game lines, quarantine, review queue | `~/MSU-Alpha-3-private/markets/` |
| Logs: `collector.log` (rotating), `gaps.jsonl`, `agent.out.log`, `agent.err.log` | `~/MSU-Alpha-3-private/markets/logs/` |
| Run records of the loop (counts only, requests per source) | `~/MSU-Alpha-3-private/markets/run_records/` |
| Which sources this Mac collects | `~/MSU-Alpha-3-private/markets/host.yaml` |
| The plist as installed | `~/Library/LaunchAgents/com.msualpha.markets.plist` |

Nothing here is written into the repository, and no key is in the repository, the plist or any file.

## Switching a source on or off

`config/markets.yaml` ships every source disabled and holds the decision text for each. This Mac switches a
source on in `host.yaml`:

```yaml
sources:
  kalshi: {enabled: true}
  polymarket: {enabled: true}
  cbbd: {enabled: true}
```

Only `enabled` can be set there. A source whose decision in `config/markets.yaml` starts with `pending` or
`blocked` stays refused whatever `host.yaml` says. The loop re-reads both files when they change.

## The CBBD key

The key lives in the login keychain (account `msu-alpha`, service `CBBD_API_KEY`). `run_collector.sh` reads
it into the environment of the collector process only. To replace it:

```sh
security add-generic-password -U -a msu-alpha -s CBBD_API_KEY -w
launchctl kickstart -k gui/$(id -u)/com.msualpha.markets
```

## Commands

Run them through the launcher, so the environment and the key are the same as for the agent:

```sh
tools/markets/run_collector.sh status
tools/markets/run_collector.sh collect --source kalshi --once
tools/markets/run_collector.sh backfill --source cbbd --season 2027
tools/markets/run_collector.sh resume --source kalshi      # after a stop that a person has looked at
launchctl print gui/$(id -u)/com.msualpha.markets | grep -E "state|pid"
tail -f ~/MSU-Alpha-3-private/markets/logs/collector.log
```

A source that answers 401, 403, 451 or keeps answering 429 is stopped and stays stopped until `resume`. A
source that has used its request budget for the day (`budget` in `config/markets.yaml`) stops until the next
UTC day. Both are written to the log.
