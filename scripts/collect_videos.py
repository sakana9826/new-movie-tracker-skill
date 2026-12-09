# -*- coding: utf-8 -*-
"""把迅雷下载目录里“已完成”的电影视频归集到目标目录，只搬视频文件。

用法：
  python scripts/collect_videos.py              # 常驻监控，每 20 秒扫一次
  python scripts/collect_videos.py --once        # 只扫一次
  python scripts/collect_videos.py --src X --dst Y --once

路径默认读 config.json 的 download_path / collect_path（download_path 也可以是数组 download_paths）。
如果 skill 目录存在 pending_collect.json（download_movies.py 自动写入），则只归集
目录名以这些番号开头的子目录——避免误动下载目录里用户自己的其他电影。
种子、txt、html、广告小文件一律不碰；目标已存在同名文件会跳过。
"""
import argparse
import json
import shutil
import time
from datetime import datetime
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = SKILL_DIR / "config.json"
PENDING_PATH = SKILL_DIR / "pending_collect.json"
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".ts", ".m4v", ".rmvb", ".webm"}
TEMP_MARKERS = (".xltd", ".!ut", ".part", ".td", ".download")


def load_config():
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def is_downloading(folder):
    for p in folder.rglob("*"):
        if p.is_file() and any(m in p.name.lower() for m in TEMP_MARKERS):
            return True
    return False


def stable_size(p, wait=3):
    try:
        s1 = p.stat().st_size
        time.sleep(wait)
        return p.stat().st_size == s1 and s1 > 0
    except Exception:
        return False


def move_videos(folder, dst):
    moved = 0
    for v in folder.iterdir():
        if not v.is_file() or v.suffix.lower() not in VIDEO_EXTS:
            continue
        target = dst / v.name
        if target.exists():
            log(f"  跳过（目标已存在）: {v.name}")
            continue
        if not stable_size(v):
            log(f"  跳过（文件仍在写入）: {v.name}")
            continue
        try:
            shutil.move(str(v), str(target))
            log(f"  已归集: {v.name} ({target.stat().st_size / 1024**3:.2f} GB)")
            moved += 1
        except Exception as e:
            log(f"  归集失败（稍后重试）: {v.name} -> {e}")
    return moved


def load_pending():
    """本次要归集的番号白名单；没有就返回 None（表示不加限制）。"""
    if PENDING_PATH.exists():
        try:
            data = json.loads(PENDING_PATH.read_text(encoding="utf-8"))
            codes = [c.upper() for c in data.get("codes", [])]
            return codes or None
        except Exception:
            return None
    return None


def allowed(folder_name, codes):
    if not codes:
        return True
    up = folder_name.upper()
    return any(up.startswith(c) or c in up for c in codes)


def scan_once(src, dst, codes=None):
    if not src.exists():
        return
    for folder in src.iterdir():
        if not folder.is_dir():
            continue
        if not allowed(folder.name, codes):
            continue
        if is_downloading(folder):
            continue
        move_videos(folder, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", help="迅雷下载目录（默认读 config.json 的 download_path）")
    ap.add_argument("--dst", help="视频归集目录（默认读 config.json 的 collect_path）")
    ap.add_argument("--interval", type=int, default=20)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--all", action="store_true", help="忽略 pending_collect.json 白名单，归集全部")
    args = ap.parse_args()

    cfg = load_config()
    dst = Path(args.dst or cfg.get("collect_path", ""))
    if args.src:
        srcs = [Path(args.src)]
    elif cfg.get("download_paths"):
        srcs = [Path(p) for p in cfg["download_paths"]]
    else:
        srcs = [Path(cfg.get("download_path", ""))]
    srcs = [p for p in srcs if str(p)]
    if not srcs or not str(dst):
        print("请先在 config.json 配置 download_path(s) / collect_path，或用 --src / --dst 指定", flush=True)
        return
    dst.mkdir(parents=True, exist_ok=True)
    codes = load_pending() if not args.all else None
    log(f"监控启动: {', '.join(str(s) for s in srcs)} -> {dst}（仅视频文件）")
    if codes:
        log(f"番号白名单（{len(codes)}）: {', '.join(codes)}")
    else:
        log("番号白名单: 无（将归集目录内全部完成的视频）")

    while True:
        for s in srcs:
            try:
                scan_once(s, dst, codes)
            except Exception as e:
                log(f"扫描异常 {s}: {e}")
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
