# -*- coding: utf-8 -*-
"""
把 vite build 的产物打包成**单个 HTML 文件** —— 双击即开，不依赖 http 服务。

为什么需要：
  1. dist/ 里的入口是 ES module，file:// 直接打开会被 CORS 拦（模块脚本要求同源）。
  2. 页面用 fetch('data.json') 取数，file:// 下同样被拦。
  所以把 JS / CSS 内联进 HTML，再把两份 JSON 以 window.__MB_DATA__ /
  window.__MB_SECTORS__ 注入（store.ts 的 loadAll 优先读它）。

用法：
    npm run build            # 先出 dist/
    python scripts/bundle_html.py
    → dist/market-signal.html（约 500 KB，可单独拷给别人）

注意：?probe=N 自检在单文件版里不可用（探针是动态 import 的独立 chunk，
file:// 下加载不到）。要在开发服上看自检。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(BASE, "dist")
PUBLIC = os.path.join(BASE, "public")
OUT = os.path.join(DIST, "market-signal.html")

SCRIPT_RE = re.compile(r'<script[^>]*src="\.?/?([^"]+\.js)"[^>]*></script>', re.S)
STYLE_RE = re.compile(r'<link[^>]*href="\.?/?([^"]+\.css)"[^>]*>', re.S)
HEAD_END = "</head>"


def _read(rel: str) -> str:
    with io.open(os.path.join(DIST, rel), encoding="utf-8") as f:
        return f.read()


def _json_script(var: str, path: str) -> str:
    """把 JSON 塞进 <script>：转义 </ 防止提前闭合，同时保持体积最小。"""
    if not os.path.exists(path):
        return f"<script>window.{var}=null;</script>"
    with io.open(path, encoding="utf-8") as f:
        raw = f.read()
    raw = raw.replace("</", "<\\/")
    return f"<script>window.{var}={raw};</script>"


SCRIPT_CLOSE_RE = re.compile(r"</(script)", re.I)


def _escape_script_close(code: str) -> str:
    """内联进 <script> 的代码里若出现 </script，浏览器会就地闭合标签，整页白屏。

    只转义这一种序列（不是所有 `</`）：`<\\/script` 在字符串与正则里都等价于
    `</script`，而其它位置的 `</` 有可能是合法的除法/正则组合，不该乱动。
    """
    return SCRIPT_CLOSE_RE.sub(r"<\\/\1", code)


def main() -> int:
    index = os.path.join(DIST, "index.html")
    if not os.path.exists(index):
        print("[x] 没有 dist/index.html，先跑 npm run build")
        return 1

    with io.open(index, encoding="utf-8") as f:
        html = f.read()

    n_js = n_css = 0

    def js_repl(m: re.Match) -> str:
        nonlocal n_js
        code = _escape_script_close(_read(m.group(1)))
        # 内联后不再需要 module 的跨域属性；保留 type=module 以免顶层作用域串味
        n_js += 1
        return f'<script type="module">\n{code}\n</script>'

    def css_repl(m: re.Match) -> str:
        nonlocal n_css
        n_css += 1
        return f"<style>\n{_read(m.group(1))}\n</style>"

    html = SCRIPT_RE.sub(js_repl, html)
    html = STYLE_RE.sub(css_repl, html)

    # 数据脚本必须排在应用脚本之前：loadAll() 在 mount 时同步读 window.__MB_DATA__
    payload = (
        _json_script("__MB_DATA__", os.path.join(PUBLIC, "data.json"))
        + _json_script("__MB_SECTORS__", os.path.join(PUBLIC, "sectors.json"))
    )
    if HEAD_END in html:
        html = html.replace(HEAD_END, payload + HEAD_END, 1)
    else:
        html = payload + html

    html = html.replace(
        "<title>", '<meta name="generator" content="market-signal single-file bundle">\n<title>', 1
    )

    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write(html)

    if n_js == 0:
        print("[!] 没匹配到外链 JS —— vite 输出格式变了？检查 dist/index.html")
    print(f"✓ {os.path.relpath(OUT, BASE)}  "
          f"{os.path.getsize(OUT)/1024:.0f} KB  （内联 JS {n_js} / CSS {n_css}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
