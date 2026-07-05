# Price Watcher

Daily tool that captures paired full-page screenshots of GOAT and StockX
product listings for price comparison.

## Key facts

- `capture.py`: Playwright (async), persistent Chrome profile in `./browser-profile`,
  headed mode on purpose — GOAT/StockX bot detection blocks headless
- Filename convention: `<site>_<item-name>_<YYYY-MM-DD_HHMM>.png` (do not change)
- Block pages get a `_BLOCKED` suffix; check `capture.log` for history
- `config.json`: same `"name"` for matching items on both sites so pairs sort together
- Scheduling: launchd plist (`com.pricewatcher.daily.plist`), not cron
- Runs on macOS, personal machine, once daily — pacing is slow/human-like
  (random 20–45s pauses between page visits, gentle scrolling)

## Setup

Requires Google Chrome installed — the script drives your real Chrome
(`channel="chrome"`), so no `playwright install` browser download is needed.

```bash
pip3 install playwright
```

1. **Warmup** — establishes the persistent profile. Browse around like a human,
   complete any Press & Hold challenge, accept cookie banners, optionally log in:

   ```bash
   python3 capture.py --warmup
   ```

2. **Add real URLs** to `config.json`. Use the same `name` for the matching item
   on both sites:

   ```json
   {
     "screenshot_dir": "screenshots",
     "items": [
       {
         "name": "jordan-4-black-cat",
         "goat_url": "https://www.goat.com/sneakers/...",
         "stockx_url": "https://stockx.com/..."
       }
     ]
   }
   ```

3. **Test run** with a single item:

   ```bash
   python3 capture.py --item jordan-4-black-cat
   ```

   Screenshots land in `./screenshots/`, one pair per item per run, sharing the
   same timestamp. Check `capture.log` if anything comes back `_BLOCKED` —
   usually re-running `--warmup` and passing the challenge manually fixes it.

## Daily scheduling (launchd)

Edit `com.pricewatcher.daily.plist` first: replace both `REPLACE_ME` paths with
the absolute path to this directory, and set the python3 path to the output of
`which python3` (the one you ran `pip3 install playwright` with). Then:

```bash
cp com.pricewatcher.daily.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.pricewatcher.daily.plist
```

To trigger a run immediately for testing:

```bash
launchctl start com.pricewatcher.daily
```

To stop the schedule:

```bash
launchctl unload ~/Library/LaunchAgents/com.pricewatcher.daily.plist
```

Notes:
- The job is limited to the GUI session (`LimitLoadToSessionType Aqua`) because
  the browser runs headed — the machine must be awake and logged in at run time.
- launchd output goes to `launchd.log` / `launchd.err.log`; capture history goes
  to `capture.log`.

## Phase 2 (not started)

- Extract price text into CSV during the same run for trend charts
