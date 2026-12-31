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
- **Smith II repair** when castle HP drops below 45%
- Taps the **mimic chest** (gold and diamond bonus) when it appears
- When diamonds reach **MAX**, it spends them on Pure Wizard upgrades
- Plays the **"WHERE IS THE DIAMOND?"** mini-game and knows about its cooldown
- Warns you when the screen freezes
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
     "tap_points": [[452, 364], [372, 364], ...]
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

The default `tap_points` match one particular castle layout. Your heroes are
probably in other slots, so here is how to get the right points:

1. Set the LDPlayer resolution to **1280x720**.
2. In Android, turn on *Developer options*, then *Pointer location*. You can also
   take a screenshot and open it in Paint, which shows the pixel under the mouse.
3. Write down the centre `x, y` of every hero tile you want cast, in cast order.
4. Put them in `tap_points`. Leave Smith II out, because the bot casts him only
   when HP is low (he sits at `440, 168` by default).

If your tower is laid out differently, also check `SMITH_TAP_POINT_BASE` and
`PURE_WIZARD_TAP_BASE` near the top of `growcastle_bot.py`.

## Command line

```
python growcastle_bot.py                    # uses config.json
python growcastle_bot.py --instance "Acc 2" # another instance, same config
python growcastle_bot.py --ldplayer "D:\LDPlayer\LDPlayer9"
python growcastle_bot.py --list             # show instance names and exit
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
| `Could not find the ADB serial` | Turn on ADB debugging in LDPlayer settings and restart the instance |
| `Python was not found` | Reinstall Python with "Add to PATH" ticked |
| Bot taps the wrong heroes | Fix `tap_points` (see "Setting your hero positions") |
| `Another copy is already driving ...` | Another copy is running on that instance. Close it or use `--instance` |

## How it works

At startup the bot finds the instance by name through `ldconsole`, starts it
if needed, gets its ADB serial and screen size, and scales every stored
1280x720 coordinate to that size. Each cycle it then:

1. Spends diamonds on Pure Wizard when they are at MAX
2. Checks a pixel in the WAVE bar, which is pure white only during battle. If
   it is not white, the bot closes popups and taps BATTLE until the battle is back
3. Taps the known X close spots to remove paid offers
4. Reads HP and casts Smith II if HP is low
5. Looks for the pink tongue colour of the mimic chest and taps the chest
6. Taps every point in `tap_points`

A background thread hashes screenshots and warns you when the screen stops changing.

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
