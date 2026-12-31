# Azizx Grow Castle Auto-Bot (LDPlayer)

A Python script that plays the battle part of **Grow Castle** for you on the
LDPlayer Android emulator. It uses ADB to tap the screen and to take
screenshots. It does not read or change game files or game memory.

> **Warning:** Grow Castle's loading screen says *"AUTO BOT, BUG ABUSE,
> CHEATING LEADS TO BAN."* Using this bot breaks the game's rules, and your
> account can be banned. Use it at your own risk, preferably on a spare
> account. The authors are not responsible for lost accounts.

## Features

- Taps hero and troop skills in a set order, again and again, during battle
- Sees when a wave ends and taps **BATTLE** to start the next one
- Closes popups and paid offers using their **X** button only, never a buy button
- On the "Are you sure want to exit?" dialog it always taps **CONTINUE**, never EXIT
- **Smith II repair** when castle HP drops below 45% (you can change the limit)
- Taps the **mimic chest** (gold and diamond bonus) when it appears
- When diamonds reach **MAX**, it spends them on upgrades of Pure Wizard or a hero you choose
- Plays the **"WHERE IS THE DIAMOND?"** mini-game and knows about its cooldown
- Warns you when the screen freezes
- Counts cycles, chests, repairs and upgrades, and keeps a log file for every instance
- Runs on several LDPlayer instances at the same time, one copy per instance
- Works at any emulator resolution, because coordinates scale from 1280x720

See [ROADMAP.md](ROADMAP.md) for the planned features.

## Requirements

| What | Version |
|------|---------|
| Windows | 10 or 11 (uses `msvcrt`) |
| [LDPlayer](https://www.ldplayer.net/) | 9 or newer |
| [Python](https://www.python.org/downloads/) | 3.9 or newer, with "Add python.exe to PATH" ticked during install |
| Grow Castle | installed inside the LDPlayer instance |

## Setup

1. **Download** this repo: green **Code** button, then **Download ZIP**, then unzip it.
   You can also clone it:
   ```
   git clone https://github.com/odam-0/azizx-growcastle-bot.git
   ```
2. **LDPlayer settings:** open your instance, go to *Settings*, then *Other settings*,
   and set **ADB debugging** to *Open local connection*. Restart the instance.
   A resolution of **1280x720** or **1600x900** is recommended (see the notes below).
3. **Run `run.bat`** by double-clicking it. The first time, it creates `config.json` and stops.
4. **Edit `config.json`:**
   ```json
   {
     "instance_name": "LDPlayer",
     "ldplayer_dir": "C:\\LDPlayer\\LDPlayer9",
     "tap_points": [[452, 364], [372, 364], ...],
     ...
   }
   ```
   - `instance_name`: the instance name as it appears in LDMultiPlayer. To list
     the names, run `python growcastle_bot.py --list`.
   - `ldplayer_dir`: the folder that holds `ldconsole.exe` and `adb.exe`. If the
     path is wrong, the bot checks the usual install folders.
   - `tap_points`: where your heroes sit on the castle, as `[x, y]` pairs in
     1280x720 coordinates, in the order they should be cast. Read the next section.
5. **Run `run.bat` again.** It installs Pillow if needed, starts the instance and
   the game, and begins playing. Press **Ctrl+C** to stop.

### Setting your hero positions

The default `tap_points` match one particular castle layout, so set your own:

1. Open the castle in the game.
2. Run `python growcastle_bot.py --pick`. A window with a screenshot opens; the
   grey dots are the points used until now.
3. Click every hero tile you want cast, in cast order. Leave Smith II out,
   because the bot casts him only when HP is low. A right click takes the last
   point back, **New picture** takes another screenshot.
4. Press **Save**. The points go to `tap_points`, everything else in
   `config.json` stays as it is.

### More settings

All of these are optional. Points are in 1280x720 coordinates at any resolution.

| Setting | Default | What it does |
|---------|---------|--------------|
| `smith_point` | `[440, 168]` | Where Smith II sits |
| `smith_below_percent` | `45` | Castle HP, in percent, below which Smith II repairs |
| `diamond_hero_point` | `[372, 276]` | The hero that gets the diamonds when they are at MAX |
| `diamond_hero_name` | `"Pure Wizard"` | Its name in the messages |
| `features` | all `true` | `smith`, `chest`, `diamond_game` and `diamond_upgrade` can be set to `false` |

Upgrading was tried with Pure Wizard. For any hero the bot first checks that the
LV UP button is on the screen and does nothing if it is not. With `diamond_game`
off, the bot can stay on that mini-game screen until you close it yourself.

A mistake in `config.json` stops the bot at the start with a message that says what is wrong.

## Command line

```
python growcastle_bot.py                    # uses config.json
python growcastle_bot.py --instance "Acc 2" # another instance, same config
python growcastle_bot.py --ldplayer "D:\LDPlayer\LDPlayer9"
python growcastle_bot.py --list             # show instance names and exit
python growcastle_bot.py --pick             # click the hero positions on a screenshot
python growcastle_bot.py --reports off      # error reports: on or off
```

**Two accounts at once:** open two terminals and run one copy per instance
with `--instance`. Two copies on the **same** instance take turns, so their
taps never collide.

## Notes and limits

- The **HP reader** (and so the Smith II repair) works only at **1600x900**,
  because the digit templates match exact pixels. At any other resolution it
  turns itself off, and the rest of the bot still works.
- At 2x or 3x game speed some screenshots are skipped on purpose. Skipping a
  frame is safer than acting on a bad read.
- A game update can move buttons. If something stops working, check the
  coordinates near the top of `growcastle_bot.py`. All of them are in 1280x720.
- The bot taps only X buttons on popups, but you can also turn off one-tap
  purchases on the Google account for extra safety.

## Troubleshooting

| Message | Fix |
|---------|-----|
| `LDPlayer was not found` | Set `ldplayer_dir` to the folder that holds `ldconsole.exe` |
| `LDPlayer instance '...' not found` | Run `--list` and copy the exact name into `instance_name` |
| `Could not find '...' in adb devices` | Turn on ADB debugging in the settings of that LDPlayer instance and restart it |
| `config.json, line ...` or `config.json: ...` | Correct that place in the file. In a path every `\` is written twice |
| `Python was not found` | Reinstall Python with "Add to PATH" ticked |
| Bot taps the wrong heroes | Set them again with `--pick` |
| `Another copy is already driving ...` | Another copy is running on that instance. Close it or use `--instance` |

## How it works

At startup the bot finds the instance by name through `ldconsole`, starts it
if needed, gets its ADB serial and screen size, and scales every stored
1280x720 coordinate to that size. Each cycle it then:

1. Spends diamonds on the chosen hero when they are at MAX
2. Checks a pixel in the WAVE bar, which is pure white only during battle. If
   it is not white, the bot closes popups and taps BATTLE until the battle is back
3. Taps the known X close spots to remove paid offers
4. Reads HP and casts Smith II if HP is low
5. Looks for the pink tongue colour of the mimic chest and taps the chest
6. Taps every point in `tap_points`

A background thread hashes screenshots and warns you when the screen stops changing.

Messages also go to `growcastle_bot_<instance>.log` next to the script. The file stays on your
computer, and only the last 2 MB are kept.

## Tests

```
python -m unittest -b
```

They need no emulator: the screens are drawn by the tests. GitHub runs them on every push.

## Related

- [grow-castle-progress-tracker](https://github.com/miglioDev/grow-castle-progress-tracker):
  a separate, open-source progress tracker for Grow Castle by another author.
  It is not part of this repo, but it works well alongside the bot.

## Terms and privacy

By downloading or installing you accept the [terms of use](TERMS.md). The program can send the author a report when an error happens. It asks
first and sends nothing until you say yes. A report has no name, no files and no paths; [PRIVACY.md](PRIVACY.md) lists what is in it.

## License

[MIT](LICENSE). Grow Castle is a trademark of Raon Games. This project has no
connection to Raon Games and is not endorsed by them.
