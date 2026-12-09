# -*- coding: utf-8 -*-
"""从扫描结果读取磁力，用迅雷“仅选此项”批量下载主电影（自动过滤广告/其他文件）。

典型用法（Agent 在“帮我下载”场景下调用）：
  python scripts/download_movies.py --exclude scan_history/2026-12-04_1313/last_result.json

支持：
  --input       结果 JSON（默认 skill 根目录 last_result.json）
  --exclude     上一次扫描结果的 JSON，命中其中的磁力 hash 会跳过（增量去重）
  --magnets     直接指定磁力 hash，逗号分隔，用于只下指定的几部
  --dry-run     只列出将要下载的项目，不真正调用迅雷
"""
import argparse
import ctypes
import json
import re
import subprocess
import sys
import time
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = SKILL_DIR / "config.json"
DEFAULT_THUNDER = [
    r"C:\Program Files (x86)\Thunder Network\Thunder\program\thunder.exe",
    r"C:\Program Files\Thunder Network\Thunder\program\thunder.exe",
]
user32 = ctypes.windll.user32


def load_config():
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


def find_thunder(cfg):
    exe = cfg.get("thunder_exe")
    if exe and Path(exe).exists():
        return exe
    for p in DEFAULT_THUNDER:
        if Path(p).exists():
            return p
    return None


def extract_code(title):
    m = re.match(r"\s*([A-Z]{2,6}-\d{2,5})", title, re.I)
    if m:
        return m.group(1).upper()
    m = re.search(r"\b([A-Z]{2,6}-\d{2,5})\b", title, re.I)
    return m.group(1).upper() if m else title[:24]


def hashes_from(data):
    """从一份 last_result.json 结构里取出所有磁力 hash（大写）。"""
    out = set()
    for item in data.get("matched", []):
        for magnet in item.get("magnets", []):
            m = re.search(r"btih:([0-9A-Fa-f]{40})", magnet)
            if m:
                out.add(m.group(1).upper())
    return out


def collect_movies(data, exclude_hashes):
    seen = set()
    out = []
    for item in data.get("matched", []):
        code = extract_code(item.get("title", ""))
        actors = "、".join(item.get("matched_names") or item.get("actors") or [])
        for magnet in item.get("magnets", []):
            m = re.search(r"btih:([0-9A-Fa-f]{40})", magnet)
            if not m:
                continue
            h = m.group(1).upper()
            if h in seen or h in exclude_hashes:
                continue
            seen.add(h)
            out.append((code, h, actors))
    return out


def click(rect, x, y):
    user32.SetCursorPos(rect.left + x, rect.top + y)
    time.sleep(0.25)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.1)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.5)


def wait_window(title, timeout=15):
    from pywinauto import Desktop
    for _ in range(timeout * 2):
        try:
            w = Desktop(backend="uia").window(title=title)
            if w.exists() and w.is_visible():
                return w
        except Exception:
            pass
        time.sleep(0.5)
    return None


def add_one(exe, ui, code, h):
    from pywinauto import Desktop
    subprocess.Popen([exe, f"magnet:?xt=urn:btih:{h}"])
    w = wait_window("新建任务")
    if not w:
        return False, "新建任务窗口未出现（可能已存在或已添加过）"
    user32.BringWindowToTop(w.handle)
    user32.SetForegroundWindow(w.handle)
    time.sleep(0.6)
    r = w.rectangle()
    row_y = ui.get("movie_row_y", 451)
    # 悬停主电影行，让“仅选此项”浮出来
    user32.SetCursorPos(r.left + 194, r.top + row_y)
    time.sleep(0.6)
    click(r, ui.get("only_this_x", 820), row_y)
    bx, by = ui.get("download_btn", [1000, 1130])
    click(r, bx, by)
    time.sleep(1.5)
    return True, "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(SKILL_DIR / "last_result.json"))
    ap.add_argument("--exclude", help="上一次扫描结果 JSON，其中的磁力会被跳过")
    ap.add_argument("--magnets", help="直接指定磁力 hash，逗号分隔")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))

    exclude = set()
    if args.exclude and Path(args.exclude).exists():
        exclude = hashes_from(json.loads(Path(args.exclude).read_text(encoding="utf-8")))

    movies = collect_movies(data, exclude)
    if args.magnets:
        wanted = {h.strip().upper() for h in args.magnets.split(",") if h.strip()}
        movies = [m for m in movies if m[1] in wanted]

    print(f"待下载 {len(movies)} 部（已排除 {len(exclude)} 条上次结果）" + (" [dry-run]" if args.dry_run else ""), flush=True)
    for code, h, actors in movies:
        print(f"  {code} | {actors} | {h}", flush=True)
    if args.dry_run:
        return

    exe = find_thunder(cfg)
    if not exe:
        print("未找到迅雷 thunder.exe，请在 config.json 中设置 thunder_exe", flush=True)
        sys.exit(1)

    # 写入本次归集白名单，collect_videos.py 只会动这些番号的目录
    pending = {"codes": sorted({m[0] for m in movies}), "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (SKILL_DIR / "pending_collect.json").write_text(
        json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")

    ui = cfg.get("ui", {})
    ok = 0
    for i, (code, h, actors) in enumerate(movies, 1):
        print(f"[{i}/{len(movies)}] {code} ...", flush=True)
        success, msg = add_one(exe, ui, code, h)
        print(f"  {'[ok]' if success else '[skip]'} {msg}", flush=True)
        ok += bool(success)
    print(f"批量添加完成：{ok}/{len(movies)}", flush=True)
    print(f"归集白名单已写入 pending_collect.json（{len(pending['codes'])} 个番号）", flush=True)


if __name__ == "__main__":
    main()
