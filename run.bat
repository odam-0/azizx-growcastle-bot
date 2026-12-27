@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Python was not found. Install Python 3.9+ from python.org and tick "Add to PATH". & pause & exit /b 1)
if not exist config.json (
  copy config.example.json config.json >nul
  echo Created config.json - open it, set "instance_name" and "ldplayer_dir", then run this again.
  echo Tip: run "python growcastle_bot.py --list" to see your LDPlayer instance names.
  pause
  exit /b 0
)
python -c "import PIL" 2>nul || python -m pip install -r requirements.txt
python growcastle_bot.py %*
