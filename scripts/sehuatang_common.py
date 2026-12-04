# -*- coding: utf-8 -*-
"""
sehuatang.org 自动过年龄确认页的通用函数。

2026-12 改版后按钮为 <div class="button enter-btn">确认访问 / Continue</div>，
不再是 <a> 标签，因此检测/点击统一用 ".enter-btn"（不限标签）。
老版 <a class="enter-btn">满18岁，请点此进入</a> 也兼容。
点击触发 webv3.js 设置 cookie 并跳转，之后持久化 profile 就不再弹。
"""
import re


def is_age_gate(page):
    """判断当前页面是否为年龄确认页（新版 div.enter-btn / 老版 a.enter-btn）"""
    try:
        return page.locator(".enter-btn").count() > 0
    except Exception:
        return False


def pass_age_gate(page, timeout=15):
    """如果当前是年龄确认页，自动点击"确认访问 / Continue"并等待跳转。

    返回 True 表示已处理（或本来就不是确认页），False 表示点击失败。
    """
    if not is_age_gate(page):
        return True  # 不是确认页，无需处理

    print("[gate] 检测到年龄确认页，自动点击进入...")
    try:
        # 新版 <div class="button enter-btn"> / 老版 <a class="enter-btn">
        btn = page.locator(".enter-btn").first
        btn.click(timeout=5000)
        # 等待跳转 / cookie 设置完成
        page.wait_for_load_state("domcontentloaded", timeout=timeout * 1000)
        page.wait_for_timeout(2000)
        # 确认已离开确认页
        if is_age_gate(page):
            # 再试一次直接导航
            page.goto("./", wait_until="domcontentloaded", timeout=timeout * 1000)
            page.wait_for_timeout(2000)
        print("[gate] 已进入论坛")
        return not is_age_gate(page)
    except Exception as e:
        print(f"[gate] 自动点击失败: {e}")
        return False


def ensure_access(page, url, timeout=15):
    """访问 url，若落在年龄确认页则自动点过，返回是否成功进入目标页。"""
    page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
    page.wait_for_timeout(3000)
    if is_age_gate(page):
        pass_age_gate(page, timeout)
        # 重新导航到目标 url
        page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
        page.wait_for_timeout(3000)
    return not is_age_gate(page)
