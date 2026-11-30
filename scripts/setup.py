# -*- coding: utf-8 -*-
"""
环境自检与依赖安装 —— 让「下载代码 → 出网页」不依赖任何本机约定。

    python scripts/setup.py             只检查，报告缺什么（不改动环境）
    python scripts/setup.py --install   缺什么装什么

检查五项：Python 版本 / requests / node / npm / node_modules/vite。
任何一项不满足都会打印可直接复制的修复命令，并以退出码 1 结束，
方便在 CI 或别的脚本里判断「这台机器能不能跑」。

设计上刻意不写死任何路径：
  - 项目根由 __file__ 推导
  - Python 用 sys.executable（谁在跑就用谁）
  - node 复用 pipeline.find_node()，路径查找与主流程完全一致
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys

# Windows 控制台默认 GBK，中文/符号会炸；统一转 UTF-8
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except Exception:
        pass

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(BASE, "scripts")
MIN_PY = (3, 9)
DO_INSTALL = "--install" in sys.argv

sys.path.insert(0, SCRIPTS)
from pipeline import find_node  # noqa: E402  与主流程共用同一套探测

OK, WARN, BAD, INFO = "OK", "WARN", "BAD", "INFO"
_MARK = {OK: "[ok]  ", WARN: "[!]   ", BAD: "[x]   ", INFO: "[·]   "}


def say(level: str, msg: str) -> None:
    print(f"{_MARK[level]}{msg}")


def py_cmd() -> str:
    """回显给用户的 Python 命令。

    只在「PATH 里的同名命令确实指向当前解释器」时才用短名 —— 否则必须给完整路径。
    本机常见陷阱：PATH 里的 python 是系统 Python（没装 requests），
    而真正在跑的是某个 venv，这时候回显 `python scripts/pipeline.py` 会直接失败。
    """
    exe = os.path.abspath(sys.executable)
    for name in ("python", "python3", "py"):
        hit = shutil.which(name)
        if hit and os.path.normcase(os.path.abspath(hit)) == os.path.normcase(exe):
            return name
    return f'"{exe}"' if " " in exe else exe


def npm_bin() -> str | None:
    for name in ("npm.cmd", "npm"):
        p = shutil.which(name)
        if p:
            return p
    return None


def run(cmd: list[str]) -> bool:
    print(f"         $ {' '.join(cmd)}")
    # Windows 的 npm 是 .cmd，CreateProcess 不能直接执行，必须过 cmd /c
    if os.name == "nt" and cmd[0].lower().endswith((".cmd", ".bat")):
        cmd = ["cmd", "/c"] + cmd
    try:
        return subprocess.run(cmd, cwd=BASE).returncode == 0
    except OSError as e:
        say(BAD, f"执行失败：{e}")
        return False


def main() -> int:
    print(f"\n项目根  {BASE}")
    print(f"Python  {sys.version.split()[0]}  ({sys.executable})")
    print("─" * 62)

    blocking: list[str] = []   # 必须解决才能跑
    hints: list[str] = []      # 给用户复制的命令

    # ---- 1 Python 版本
    if sys.version_info >= MIN_PY:
        say(OK, f"Python {sys.version_info.major}.{sys.version_info.minor} ≥ {MIN_PY[0]}.{MIN_PY[1]}")
    else:
        say(BAD, f"Python {sys.version_info.major}.{sys.version_info.minor} 过低，需要 ≥ {MIN_PY[0]}.{MIN_PY[1]}")
        hints.append("安装 Python 3.9+ 后重跑：https://www.python.org/downloads/")
        blocking.append("python")

    # ---- 2 requests
    if importlib.util.find_spec("requests"):
        say(OK, "requests 已安装")
    else:
        say(BAD, "requests 未安装（采集层依赖）")
        hints.append(f"{py_cmd()} -m pip install -r requirements.txt")
        blocking.append("requests")

    # ---- 3 node
    node = find_node()
    node_ok = bool(node) and (os.path.exists(node) or shutil.which(node))
    if node_ok:
        try:
            v = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10)
            ver = (v.stdout or "").strip() or "?"
        except Exception:
            ver = "?"
        say(OK, f"node {ver}  ({node})")
    else:
        say(BAD, "找不到 node（构建前端需要 18+）")
        hints.append("安装 Node.js 18+：https://nodejs.org/")
        blocking.append("node")

    # ---- 4 npm
    npm = npm_bin()
    if npm:
        say(OK, f"npm  {npm}")
    else:
        say(BAD, "找不到 npm（随 Node.js 一起安装）")
        hints.append("npm 缺失通常意味着 Node 安装不完整，重装 Node.js 18+")
        blocking.append("npm")

    # ---- 5 前端依赖
    vite_js = os.path.join(BASE, "node_modules", "vite", "bin", "vite.js")
    if os.path.exists(vite_js):
        say(OK, "node_modules 就绪")
    else:
        say(BAD, "node_modules 未安装（构建前端需要）")
        hints.append("npm install")
        blocking.append("node_modules")

    # ---- 安装
    installed: list[str] = []
    if DO_INSTALL and blocking:
        print("\n开始安装缺失项")
        if "requests" in blocking:
            if run([sys.executable, "-m", "pip", "install", "-r",
                    os.path.join(BASE, "requirements.txt")]):
                installed.append("requests")
                blocking.remove("requests")
        if "node_modules" in blocking and npm:
            if run([npm, "install"]):
                installed.append("node_modules")
                blocking.remove("node_modules")
        print()

    # ---- 收尾
    print("─" * 62)
    if not blocking:
        say(OK, "环境就绪" + ("（本次已安装：" + "、".join(installed) + "）" if installed else ""))
        print(f"\n下一步：  {py_cmd()} scripts/pipeline.py\n")
        return 0

    say(BAD, f"还缺 {len(blocking)} 项：{'、'.join(blocking)}")
    if hints:
        print("\n按顺序执行：")
        for h in hints:
            print(f"    {h}")
    if not DO_INSTALL:
        print(f"\n或者让脚本代劳：  {py_cmd()} scripts/setup.py --install")
    print()
    return 1


if __name__ == "__main__":
    sys.exit(main())
