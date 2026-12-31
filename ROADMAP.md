# Roadmap

## Done (v1.0)
- [x] Auto-taps hero skills in a fixed order during battle
- [x] Detects the end of a wave and goes back into battle (BATTLE button)
- [x] Closes popups and real-money offers by their X button only, never a buy button
- [x] Exit dialog: always taps CONTINUE, never EXIT
- [x] Smith II repair when castle HP drops below 45% (1600x900 only)
- [x] Taps the mimic bonus chest
- [x] Spends diamonds on Pure Wizard when they hit MAX
- [x] Plays the "WHERE IS THE DIAMOND?" mini-game, handles its cooldown
- [x] Freeze / lag warning
- [x] Two copies can run on two LDPlayer instances at once
- [x] Works at any resolution (coordinates scale from 1280x720)
- [x] `config.json`, auto-detect LDPlayer, `run.bat`, `--list`

## Done (v1.2)
- [x] Hero positions by clicking on a screenshot (`--pick`)
- [x] On/off switches for each feature in `config.json` (Smith, chest, diamond game, diamond upgrade)
- [x] Upgrade target for diamonds set in config instead of always Pure Wizard
- [x] Log file next to the script
- [x] Session stats: cycles, chests, repairs, diamond upgrades
- [x] Tests that need no emulator

## Later
- [ ] HP reader for more resolutions (currently only 1600x900)
- [ ] Support for other emulators that expose ADB (MuMu, BlueStacks)
- [ ] Simple start/stop window instead of the console

## Ideas, not planned
- Import results into a progress tracker such as
  [grow-castle-progress-tracker](https://github.com/miglioDev/grow-castle-progress-tracker) (separate project by another author)
