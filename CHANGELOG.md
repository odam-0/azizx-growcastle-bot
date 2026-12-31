# Changelog

## 1.2.0 - 2027-01-01
- Fixed: with several LDPlayer instances running, the bot could drive the wrong one. It now uses the device of the chosen instance or stops.
- `--pick`: click the hero positions on a screenshot instead of writing coordinates by hand.
- `config.json`: single features can be switched off; the place of Smith II, his HP limit and the hero that gets the diamonds can be set.
- Mistakes in `config.json` are explained at the start. An unknown command-line flag is now an error.
- Log file for every instance, and a count of cycles, chests, repairs and upgrades.
- Tests without an emulator.

## 1.1.0 - 2026-12-30
- Error reports to the author. The bot asks once and sends nothing without a yes; change it with `--reports on` or `--reports off`.
- Terms of use and privacy page.

## 1.0.0 - 2026-12-28
First public release.
- Settings moved to `config.json` (instance name, LDPlayer folder, hero tap points).
- LDPlayer folder is found automatically if not set.
- `--instance`, `--ldplayer` and `--list` command-line flags.
- `run.bat` one-click start (creates config, installs Pillow).
- All console messages in English.
