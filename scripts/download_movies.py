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
_kernel32 = ctypes.windll.kernel32


def set_clipboard(text):
    """用 Win32 API 把文本写入剪贴板（纯 ctypes，64 位安全）。"""
    from ctypes import wintypes
    k = _kernel32
    k.GlobalAlloc.restype = wintypes.HANDLE
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalLock.restype = wintypes.LPVOID
    k.GlobalLock.argtypes = [wintypes.HANDLE]
    k.GlobalUnlock.argtypes = [wintypes.HANDLE]
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    if not user32.OpenClipboard(0):
        raise OSError("OpenClipboard failed")
    try:
        user32.EmptyClipboard()
        data = text.encode("utf-16-le") + b"\x00\x00"
        h = k.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        p = k.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k.GlobalUnlock(h)
        user32.SetClipboardData(13, h)  # CF_UNICODETEXT
    finally:
        user32.CloseClipboard()


def key_tap(vk):
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(vk, 0, 2, 0)


def set_download_path(rect, ui, path):
    """在“新建任务”窗口里把“下载到”栏强制设为 path。

    该栏是 CEF 自绘的可编辑文本框：点击会自动全选，Ctrl+A 后粘贴路径、回车即可。
    必须用反斜杠路径（正斜杠会被迅雷判为“请输入正确的路径”并禁用下载按钮）。
    """
    if not path:
        return True, "未配置 download_path，跳过设置（沿用迅雷记忆路径）"
    # 归一化：统一成反斜杠，去掉首尾空白
    path = str(path).strip().replace("/", chr(92))
    set_clipboard(path)
    time.sleep(0.2)
    px, py = ui.get("path_field", [300, 870])
    user32.SetCursorPos(rect.left + px, rect.top + py)
    time.sleep(0.2)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.08)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.25)
    # 全选并粘贴
    user32.keybd_event(0x11, 0, 0, 0)  # Ctrl down
    key_tap(0x41)  # A
    user32.keybd_event(0x11, 0, 2, 0)  # Ctrl up
    time.sleep(0.15)
    user32.keybd_event(0x11, 0, 0, 0)
    key_tap(0x56)  # V
    user32.keybd_event(0x11, 0, 2, 0)
    time.sleep(0.4)
    key_tap(0x0D)  # Enter
    time.sleep(0.4)
    return True, "path=" + path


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


def add_one(exe, ui, code, h, download_path=""):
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
    # 强制设置“下载到”路径（每个色花堂任务单独设，不动迅雷全局默认）
    try:
        pok, pmsg = set_download_path(r, ui, download_path)
    except Exception as e:
        pok, pmsg = False, "设置路径失败: %s" % e
        return False, pmsg
    bx, by = ui.get("download_btn", [1000, 1130])
    click(r, bx, by)
    time.sleep(1.5)
    return True, "ok; " + pmsg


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

    # 只下载，不归集：用户自己整理电影，下完就停在迅雷下的位置。
    # collect_videos.py 及 pending_collect.json 相关逻辑已停用（脚本文件保留备用）。

    ui = cfg.get("ui", {})
    download_path = cfg.get("download_path", "")
    if download_path:
        print(f"下载路径（每个任务强制设置）：{download_path}", flush=True)
    else:
        print("警告：config.json 未设置 download_path，将沿用迅雷记忆路径（可能下错）", flush=True)
    ok = 0
    for i, (code, h, actors) in enumerate(movies, 1):
        print(f"[{i}/{len(movies)}] {code} ...", flush=True)
        success, msg = add_one(exe, ui, code, h, download_path)
        print(f"  {'[ok]' if success else '[skip]'} {msg}", flush=True)
        ok += bool(success)
    print(f"批量添加完成：{ok}/{len(movies)}（不自动归集，请自行整理下载目录）", flush=True)


if __name__ == "__main__":
    main()
