---
name: new-movie-tracker
description: Scan sehuatang.org forums for recent posts and match them against a maintained actor list to identify new releases, extract magnet links, and optionally batch-download the movies via Thunder. Use when the user asks about actor updates, new movies, sehuatang monitoring, checking favorite actors for new works, forum post filtering, magnet link extraction, or downloading the found movies.
---

# New Movie Tracker

## Purpose
Monitor sehuatang.org forums for posts published in the last N days, match post titles against an actor list, and report which actors have new releases. Optionally open matched threads to extract magnet links.

## When to Use
- The user asks to check sehuatang for updates
- The user wants to know which favorite actors have new works
- The user mentions filtering forum posts by actor names
- The user asks for magnet links from matched posts
- The user wants to add, remove, or manage their actor watchlist
- The user asks to find updates **and download** them, e.g. "查看截至上次查询有更新的演员的电影，帮我下载" / "查更新并下载"

## Actor List Management

The skill maintains its own actor list in `actors.json` inside the skill directory. Actors can be provided in several ways:

1. **Maintained JSON file** (default) — `actors.json` in the skill directory.
2. **Folder directory** — Folder names are treated as actor names (e.g., `E:\sakana`).
3. **Direct argument** — Pass names directly via `--actors`.

### Japanese / Chinese Name Aliases

Forum titles may use Chinese names while users provide Japanese names, or the reverse. When adding or updating actors:

- Always try to maintain the Japanese and Chinese names together.
- Store the user's primary tracking list in `actors.json`.
- Store cross-language aliases in `aliases.json` or as per-actor `aliases` entries in `actors.json`.
- If only one language is known, keep that name and add the other language later when it is discovered from search results or user input.

Supported alias formats:

```json
{
  "actors": [
    {
      "name": "三上悠亜",
      "aliases": ["三上悠亚"]
    }
  ]
}
```

or:

```json
{
  "aliases": {
    "三上悠亜": ["三上悠亚"]
  }
}
```

The scanner also generates a few safe variants automatically, such as `々` expansion (`佐々木` -> `佐佐木`) and common Japanese/traditional character simplifications (`亜` -> `亚`, `桜` -> `樱`).

### Initializing or Updating the List

If the user provides actor names verbally or via chat, update `actors.json` directly:
```bash
python scripts/scan.py --actors 佐々木さき 楪カレン 五日市芽依 --save-actors
```

To import from a folder and save to JSON:
```bash
python scripts/scan.py --actors-dir "<your-actor-folder>" --save-actors
```

To view the current list, read `actors.json`.

## Prerequisites
- Python 3.9+ installed on Windows
- `playwright` Python package (for scanning)
- `pywinauto` Python package (for Thunder download automation)
- Google Chrome and Thunder (迅雷) installed

## Workflow

### 1. Verify Environment
Check that `scripts/scan.py` exists in the skill directory. If the user has not installed dependencies, instruct them to run:
```bash
pip install playwright
python -m playwright install
```

### 2. Ensure Actor List Exists
Check `actors.json` in the skill directory. If it is missing or empty, ask the user for their actor list or guide them to initialize it from a directory or direct arguments.

If the user provides Japanese-only or Chinese-only names, add the known cross-language aliases to `aliases.json` when available. Do not delete the original name just because an alias was added.

### 3. Run Scan
Execute the utility script from the skill directory. Default invocation scans both forum-103 and forum-36:
```bash
python scripts/scan.py --days 3 --fetch-magnets
```

If the user wants to override actors for a single run:
```bash
python scripts/scan.py --actors 佐々木さき 楪カレン --days 3
```

### 4. Handle Cloudflare & Age Gate
- The forum's age-confirmation page (old "满18岁，请点此进入" / new "确认访问 / Continue" div button since 2026-12) is clicked automatically via `scripts/sehuatang_common.py` — no manual action needed.
- If the script reports a Cloudflare challenge:
  - In headed mode (default), a Chrome window opens. Advise the user to complete any manual verification if prompted. The script waits up to 90 seconds.
  - A timeout on the first run is common with a fresh session — simply rerun once; it usually passes on the second attempt.
  - After the first successful pass, cookies persist in `chrome_profile/` inside the output directory, making later runs smoother.
- When reporting results over multiple runs, dedupe by **code + magnet hash**, not code alone: the forum re-releases the same title as LTX-model cracks, self-rips, and fan translations with different magnets.

### 5. Report Results
Read `result.txt` from the output directory (default: current working directory) and present matched results. Include post date, title, matched actors, link, and **magnet links** when available. Present magnet links directly in the chat response so the user can copy them immediately.

## Scan + Download Workflow

Triggered when the user wants updates **downloaded**, not just listed (e.g. "查看截至上次查询有更新的演员的电影，帮我下载"). Execute these steps in order:

### 0. First-run: configure download path
On first use (or if `config.json` is missing / `download_path` is empty), **ask the user for their default download path** before doing anything, and write it to `config.json` under `download_path`. Do not guess. Store the path exactly as given. This path is **only for tracked-movie downloads** — do NOT change Thunder's own global default download path, because the user may save other things manually to a different location. A known value for this user is `E:\sakana\_appreciation`, but still confirm on a fresh install.

`config.json` keys:
- `download_path` — the default folder for tracked-movie downloads (each movie gets its own subfolder). Not Thunder's global default; tracked movies are gathered here via `collect_path`.
- `collect_path` — where finished movies are gathered; for this user it is the same folder `E:\sakana\_appreciation`, so movies land directly there.
- `thunder_exe` — full path to `thunder.exe` (auto-detected if omitted).
- `ui` — coordinates of Thunder's "新建任务" window relative to its top-left corner (only change if resolution/DPI differs).

### 1. Snapshot last run
Before scanning, copy the current `result.txt` + `last_result.json` into `scan_history/<timestamp>/` so the previous query can be diffed. This is the "上次查询" baseline.

### 2. Scan
Determine `--days` from the baseline date, then run:
```bash
python scripts/scan.py --days N --fetch-magnets
```
Follow the Cloudflare / age-gate handling in section 4. Read `last_result.json` for structured results.

### 3. Diff against last run
Call the download script in dry-run mode with the snapshot as exclude, so only new items are listed:
```bash
python scripts/download_movies.py --exclude scan_history/<timestamp>/last_result.json --dry-run
```
Dedupe by **magnet hash**, not code alone (the forum re-releases the same title with different magnets / subtitle groups). Confirm the list with the user if the count looks off; otherwise proceed.

### 4. Batch-download via Thunder
```bash
python scripts/download_movies.py --exclude scan_history/<timestamp>/last_result.json
```
This opens each magnet in Thunder, clicks "仅选此项" on the main movie row, and starts the download — **advertising clips, txt and html are never downloaded**. Requires `pywinauto` and Google Chrome/Thunder installed:
```bash
pip install pywinauto
```
Pywinauto automates the Thunder "新建任务" window using screen coordinates defined in `config.json > ui`. If the window layout differs (different resolution/DPI), adjust `ui.movie_row_y`, `ui.only_this_x`, `ui.download_btn`.

### 5. Collect finished movies (optional)
If `collect_path` is set, run the collector so each movie is moved out of its download subfolder into a single watch folder once complete — **video files only**, torrents/txt/html are left untouched:
```bash
python scripts/collect_videos.py            # background monitor, checks every 20s
python scripts/collect_videos.py --once      # single pass
```
- `download_movies.py` writes `pending_collect.json` with this batch's codes; the collector only touches folders whose names match those codes, so unrelated movies in the same download folder are never moved.
- Thunder often saves to its "last used path", which may differ from `download_path`. Put every possible location in `config.json` → `download_paths` (array); the collector monitors all of them.
- Leave it running in the background; it gathers each movie as it finishes.

### 6. If Thunder is not running
`subprocess.Popen(thunder.exe, magnet)` may fail silently when Thunder is closed (its permission check kills the process). Start Thunder via explorer so it runs like a normal user double-click:
```powershell
Start-Process explorer.exe -ArgumentList '"C:\Program Files (x86)\Thunder Network\Thunder\program\thunder.exe"'
```
Wait for the "迅雷X" main window before batch-adding.

### 7. Report
Summarize: how many new movies, actors + codes, how many were added to Thunder, and where files land. Mention that the collector is running if so.

## Output Files
- `config.json` — Download/collect paths and Thunder UI coordinates (set on first run)
- `result.txt` — Human-readable report (overwritten each run)
- `last_result.json` — Structured data for downstream use
- `scan_history/<timestamp>/` — Snapshots of previous runs for incremental diffing
- `screenshots/` — Debug screenshots if errors occur
- `chrome_profile/` — Persistent browser session (do not delete)

## Additional Resources
- For installation, Task Scheduler setup, and detailed parameter reference, see [reference.md](reference.md)
