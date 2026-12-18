# Anti-Cheat Log Analyzer

A small Windows-friendly desktop utility for reviewing server-side Anti-Cheat logs.

## Features
- Open plain-text `.log` and `.txt` files.
- Group candidate log lines into movement, rotation, placement, and network/lag categories.
- Inspect full log entries.
- Export the filtered entries to CSV.

This is a diagnostic aid only. Keyword matches are not proof of cheating and must be reviewed alongside server version, ping, TPS, plugin configuration, and reproduction steps. It does not automate gameplay, modify clients, or attempt to evade Anti-Cheat systems.

## Run from source
Requires Python 3.10+ with Tkinter (included with standard Windows Python builds):

```powershell
python anticheat_log_analyzer.py
```

## Build
A Windows executable is built automatically by the GitHub Actions workflow in `.github/workflows/build-anticheat-analyzer.yml`.

## License
MIT.