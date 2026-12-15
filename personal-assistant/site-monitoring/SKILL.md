---
name: site-monitoring
description: Check the HKRSA All-Age Rope Skipping Competition page for the 22 November 2026 individual-event results. Use for a manual check or a Hermes cron job that alerts when the 成績 link appears.
---

# Site monitoring

Run `python3 scripts/check_results.py` from this skill's directory. The script
fetches https://www.hkropeskipping.org/all-age and looks for the link labelled
`成績` in the `2026年11月22日(星期日) 個人項目` section. The example PDF
for the team event is a different result. Use the URL returned by the script.

- If the script prints a notification, return it as written.
- If it exits successfully with empty stdout, return only `[SILENT]` in an agent-backed cron run.
- If it fails, use the error for troubleshooting. Treat the results status as unknown.

## Hermes cron

Copy `scripts/check_results.py` into the scheduling profile's
`$HERMES_HOME/scripts/` directory (default `~/.hermes/scripts/`). The script
uses Python's standard library. Register a script-only job using the desired
schedule and delivery target. For example, this checks hourly and delivers
results to the profile's configured Telegram home channel.

```sh
hermes cron create "every 1h" --name "HKRSA individual results" --no-agent --script check_results.py --deliver telegram --failure-deliver local
```

Hermes delivers the script's stdout when a match exists and stays quiet when
stdout is empty. The alert appears on every matching run. Pause the job after
receiving the result if further checks are unnecessary.
