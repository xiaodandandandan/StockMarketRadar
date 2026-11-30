# -*- coding: utf-8 -*-
"""
一键流水线：采集 → 结构计算 → 构建 → 打包单文件网页。

    python scripts/pipeline.py            # 全流程
    python scripts/pipeline.py --data     # 只重采数据（不重新构建网页）

产物：
    public/data.json / public/sectors.json   —— 数据
    dist/market-signal.html                  —— 单文件网页，双击即开

本脚本自己不抓数据，只负责编排：三步都用当前解释器 / 自动探测的 node 以子进程
方式跑，任何一步非零退出就停，并把 stderr 原样打出来。
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(BASE, "scripts")
PUBLIC = os.path.join(BASE, "public")
OUT_HTML = os.path.join(BASE, "dist", "market-signal.html")


def find_node() -> str:
    """MB_NODE > WorkBuddy 托管 node（取版本号最大的）> PATH 里的 node。

    托管目录里 Windows 叫 node.exe、类 Unix 叫 node，两种都得认：
    只匹配 node.exe 的话，在 macOS / Linux 上会跳过托管目录直接落到 PATH，
    而 PATH 里的 node 版本可能过旧，构建会失败。
    """
    env = os.environ.get("MB_NODE")
    if env and os.path.exists(env):
        return env
    home = os.path.expanduser("~")
    base = os.path.join(home, ".workbuddy", "binaries", "node", "versions")
    cands: list[str] = []
    for exe in ("node.exe", "node"):
        cands += [p for p in glob.glob(os.path.join(base, "*", exe)) if os.path.exists(p)]
    if cands:
        cands.sort(key=lambda p: [int(x) for x in os.path.basename(os.path.dirname(p))
                                  .split("-")[0].split(".") if x.isdigit()] or [0])
        return cands[-1]
    return shutil.which("node") or "node"


def run(step: str, cmd: list[str], quiet: bool = False) -> None:
    t0 = time.time()
    print(f"\n▶ {step}")
    print(f"  $ {' '.join(os.path.basename(c) if i == 0 else c for i, c in enumerate(cmd))}")
    p = subprocess.run(cmd, cwd=BASE, env={**os.environ, "PYTHONIOENCODING": "utf-8",
                                          "PYTHONUTF8": "1"},
                       capture_output=quiet, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        if quiet and p.stderr:
            print(p.stderr.strip()[-2000:])
        raise SystemExit(f"[x] {step} 失败，退出码 {p.returncode}")
    print(f"  ok  {time.time() - t0:.1f}s")


def summary() -> None:
    """把这一期最该被看到的几个数字打出来，省得人再开页面找。"""
    f = os.path.join(PUBLIC, "data.json")
    if not os.path.exists(f):
        return
    with open(f, encoding="utf-8") as fh:
        d = json.load(fh)
    s = d.get("signal") or {}
    meta = d.get("meta") or {}
    m = d.get("market") or {}
    print("\n" + "─" * 58)
    print(f"交易日 {meta.get('trade_date', '—')}   采集于 {meta.get('generated', '—')}")
    print(f"信号   {s.get('score', '—')} 分 · {s.get('level', '—')} · {s.get('posture', '—')}")
    for dim in s.get("dims") or []:
        print(f"  {dim['key']:<3} {dim['score']:>5}/{dim['max']:<3} {dim['text']}")
    if m.get("amount"):
        if m.get("unit") == "amount":
            shown = f"两市成交额 {m['amount']/1e8:,.0f} 亿元"
        else:
            shown = f"两市成交量 {m['amount']/1e8:,.2f} 亿手（金额口径降级）"
        print(f"  {shown} · 量能比 {m.get('vol_ratio')}")
    print("─" * 58)


def main() -> int:
    only_data = "--data" in sys.argv

    run("指数 / 成交额 / 海外 / 涨跌停 / 题材",
        [sys.executable, os.path.join(SCRIPTS, "collect.py")])
    run("板块走势与资金",
        [sys.executable, os.path.join(SCRIPTS, "sectors.py")])
    summary()

    if only_data:
        print("\n（--data：跳过构建）")
        return 0

    node = find_node()
    run("构建静态包", [node, os.path.join(BASE, "node_modules", "vite", "bin", "vite.js"), "build"])
    run("打包单文件", [sys.executable, os.path.join(SCRIPTS, "bundle_html.py")])

    if os.path.exists(OUT_HTML):
        print(f"\n✓ 网页 {os.path.relpath(OUT_HTML, BASE)}  "
              f"{os.path.getsize(OUT_HTML)/1024:.0f} KB —— 双击即开")
    return 0


if __name__ == "__main__":
    sys.exit(main())
