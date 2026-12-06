# -*- coding: utf-8 -*-
"""把迅雷下载目录里“已完成”的电影视频归集到目标目录，只搬视频文件。

用法：
  python scripts/collect_videos.py              # 常驻监控，每 20 秒扫一次
  python scripts/collect_videos.py --once        # 只扫一次
  python scripts/collect_videos.py --src X --dst Y --once

路径默认读 config.json 的 download_path / collect_path。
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


def scan_once(src, dst):
    if not src.exists():
        log(f"下载目录不存在: {src}")
        return
    for folder in src.iterdir():
        if folder.is_dir() and not is_downloading(folder):
            move_videos(folder, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", help="迅雷下载目录（默认读 config.json 的 download_path）")
    ap.add_argument("--dst", help="视频归集目录（默认读 config.json 的 collect_path）")
    ap.add_argument("--interval", type=int, default=20)
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    src = Path(args.src or cfg.get("download_path", ""))
    dst = Path(args.dst or cfg.get("collect_path", ""))
    if not str(src) or not str(dst):
        print("请先在 config.json 配置 download_path / collect_path，或用 --src / --dst 指定", flush=True)
        return
    dst.mkdir(parents=True, exist_ok=True)
    log(f"监控启动: {src} -> {dst}（仅视频文件）")

    while True:
        try:
            scan_once(src, dst)
        except Exception as e:
            log(f"扫描异常: {e}")
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
