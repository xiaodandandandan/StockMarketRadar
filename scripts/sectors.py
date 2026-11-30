# -*- coding: utf-8 -*-
"""
「走势结构 + 资金流向」模块。

标的：
  板块  银行 / 煤炭 / 电力 / 通信 / 半导体（同花顺一级行业板块）
  期货  原油主连（上期能源 SC0）
  海外  纳斯达克 / 日经225 / 韩国综合

数据源：
  板块日线    同花顺 d.10jqka.com.cn/v6/line/bk_XXXXXX/01/{year}.js（含成交额）
  期货日线    新浪 InnerFuturesNewService.getDailyKLine（含成交量、持仓量）
  行业资金流  同花顺 data.10jqka.com.cn/funds/hyzjl（SSR 表格，当日流入/流出/净额/领涨股）
  期货资金    持仓量变化 + 成交额估算（期货没有「主力净流入」口径，持仓才是资金）
  纳指        腾讯 web.ifzq.gtimg.cn fqkline（us.IXIC）
  日经225     新浪外盘 GlobalFuturesService（NK，SGX 日经连续）
  韩国综合    Naver m.stock.naver.com/api/index/KOSPI/price（每页 60 条，需翻页）

海外指数没有「行业资金流」，也不适用境内主力资金口径，因此不填 flow，
改为给近 5/10/20/60 日区间表现。

注意：三个海外指数的抓取函数与 GLOBALS 清单在 sources.py，collect.py 评分也要用同一份，
改源就去 sources.py 改，别在这里复制一遍。

输出：public/sectors.json（供前端 fetch）
用法：
    python scripts/sectors.py
    python scripts/sectors.py --years 3        # 多取几年日线
    python scripts/sectors.py --no-global      # 只抓境内板块
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chanlun_core as K
import sources as src
from collect import chan_analysis

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(BASE, "public")
os.makedirs(PUBLIC, exist_ok=True)
OUT = os.path.join(PUBLIC, "sectors.json")

S = src.S
TS = src.TS

# 同花顺板块代码 → 资金流表里的行业名
SECTORS = [
    {"key": "bank",    "name": "银行",     "ths": "881155", "flow_name": "银行"},
    {"key": "coal",    "name": "煤炭",     "ths": "881105", "flow_name": "煤炭开采加工"},
    {"key": "power",   "name": "电力",     "ths": "881145", "flow_name": "电力"},
    {"key": "telecom", "name": "通信",     "ths": "881129", "flow_name": "通信设备"},
    {"key": "semi",    "name": "半导体",   "ths": "881121", "flow_name": "半导体"},
    {"key": "oil",     "name": "原油主连", "fut": "SC0"},
]

# 海外指数：抓取与清单都放在 sources.py，collect.py 评分也要用同一份，避免两处各抓一遍
GLOBALS = src.GLOBALS


# ---------------------------------------------------------------- 行情
def fetch_ths_multi_year(code: str, years: int = 2):
    """同花顺板块日线按年分文件，拼接后去重排序。"""
    from datetime import datetime
    y = datetime.now().year
    bars = []
    for yr in range(y - years + 1, y + 1):
        part = src.fetch_ths_board(code, year=yr)
        if part:
            bars.extend(part)
    seen, out = set(), []
    for b in sorted(bars, key=lambda x: x["date"]):
        if b["date"] not in seen:
            seen.add(b["date"])
            out.append(b)
    return out


def fetch_futures(symbol: str):
    """新浪期货日线：d/o/h/l/c/v(成交量)/p(持仓量)。"""
    url = ("https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20t=/"
           f"InnerFuturesNewService.getDailyKLine?symbol={symbol}")
    r = S.get(url, timeout=20,
              headers={"Referer": "https://finance.sina.com.cn/"})
    m = re.search(r"(\[\{.*\}\])", r.text, re.S)
    if not m:
        return []
    raw = json.loads(m.group(1))
    bars = []
    for x in raw:
        try:
            o, c = float(x["o"]), float(x["c"])
            if o <= 0 or c <= 0:
                continue
            bars.append({
                "date": x["d"], "open": o, "high": float(x["h"]), "low": float(x["l"]),
                "close": c, "volume": float(x.get("v") or 0),
                "amount": 0.0, "hold": float(x.get("p") or 0), "pct": 0.0,
            })
        except (KeyError, ValueError):
            continue
    for i in range(1, len(bars)):
        prev = bars[i - 1]["close"]
        bars[i]["pct"] = (bars[i]["close"] / prev - 1) * 100 if prev else 0
    return bars


fetch_tencent_global = src.fetch_tencent_global
fetch_sina_global_fut = src.fetch_sina_global_fut
fetch_naver_index = src.fetch_naver_index


# ---------------------------------------------------------------- 资金流
CELL_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
TAG_RE = re.compile(r"<[^>]+>")


def _num(s: str):
    try:
        return float(str(s).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return None


def fetch_ths_industry_flow(pages: int = 3) -> dict:
    """同花顺行业资金流当日快照。列：序号|行业|指数|涨跌幅|流入|流出|净额|家数|领涨股|领涨涨幅|领涨价"""
    out = {}
    for pg in range(1, pages + 1):
        url = "http://data.10jqka.com.cn/funds/hyzjl/"
        if pg > 1:
            url += f"page/{pg}/"
        try:
            r = TS.get(url, timeout=15)
        except Exception as e:
            print(f"  [warn] 资金流 page{pg}: {type(e).__name__}")
            break
        r.encoding = "gbk"
        t = r.text
        if "<tbody" not in t:
            break
        body = t[t.find("<tbody"): t.find("</tbody>")]
        rows = ROW_RE.findall(body)
        got = 0
        for rw in rows:
            cells = [TAG_RE.sub("", c).strip() for c in CELL_RE.findall(rw)]
            if len(cells) < 8:
                continue
            name = cells[1]
            if not name:
                continue
            out[name] = {
                "price": _num(cells[2]),
                "pct": _num(cells[3]),
                "inflow": _num(cells[4]),
                "outflow": _num(cells[5]),
                "net": _num(cells[6]),
                "n": int(_num(cells[7]) or 0),
                "lead": cells[8] if len(cells) > 8 else "",
                "lead_pct": _num(cells[9]) if len(cells) > 9 else None,
            }
            got += 1
        if got == 0:
            break
        time.sleep(0.6)
    return out


def futures_flow(bars):
    """期货没有主力净流入，资金＝持仓。给出持仓量、持仓变化、估算成交额（SC：1000 桶/手）。"""
    if len(bars) < 2:
        return None
    last, prev = bars[-1], bars[-2]
    hold, hold_prev = last.get("hold") or 0, prev.get("hold") or 0
    vol = last.get("volume") or 0
    mult = 1000.0                       # 上期能源原油：1000 桶/手
    amt = vol * mult * (last["high"] + last["low"]) / 2 / 1e8   # 亿元
    hold_amt = hold * mult * last["close"] / 1e8
    return {
        "kind": "futures",
        "hold": hold, "hold_prev": hold_prev, "hold_chg": hold - hold_prev,
        "volume": vol, "amount": round(amt, 2), "hold_amount": round(hold_amt, 2),
        "mult": int(mult),
    }


# ---------------------------------------------------------------- 主流程
def _streak(bars):
    """末尾连续同向天数：+3 表示三连涨，-2 表示两连跌。"""
    n = 0
    if len(bars) < 2:
        return 0
    sign = 1 if bars[-1]["pct"] > 0 else (-1 if bars[-1]["pct"] < 0 else 0)
    if sign == 0:
        return 0
    for i in range(len(bars) - 1, 0, -1):
        p = bars[i]["pct"]
        if (p > 0 and sign > 0) or (p < 0 and sign < 0):
            n += 1
        else:
            break
    return sign * n


def _build(meta: dict, bars, code: str, kind: str, flow_obj):
    if not bars or len(bars) < 60:
        print(f"  [!] {meta['name']} 日线不足（{len(bars) if bars else 0} 根），跳过")
        return None

    bars[-1]["pct"] = (bars[-1]["close"] / bars[-2]["close"] - 1) * 100 if len(bars) > 1 else 0

    # 复用 collect.py 的结构口径，保证与指数区完全同源
    a = chan_analysis(meta["name"], code, bars)
    if not a:
        return None

    item = {k: a[k] for k in ("name", "code", "price", "pct", "zg", "zd", "pos",
                              "zs_count", "bi_count", "bi_dir", "macd",
                              "ret20", "ret60", "vol_ratio", "vol_unit", "sig", "hist")}
    item["key"] = meta["key"]
    item["kind"] = kind
    item["group"] = "global" if kind == "指数" else "board"
    item["market"] = meta.get("market")
    item["ths"] = meta.get("ths")
    item["symbol"] = meta.get("fut") or meta.get("sym")
    item["flow"] = flow_obj

    ret5 = (bars[-1]["close"] / bars[-6]["close"] - 1) * 100 if len(bars) > 6 else None
    item["ret5"] = round(ret5, 2) if ret5 is not None else None
    item["streak"] = _streak(bars)

    # K 线（与指数同格式，前端可直接用同一套绘图）
    # dates 必须与 pack 的 n 对齐：pack 只保留最后 lookback 根，若 dates 仍给全量，
    # 前端按 dates[end] 取日期会整体前移（纳指 520 根会被读成半年前的日期）。
    pack = K.pack(bars, lookback=180)
    item["kline"] = pack
    item["dates"] = [b["date"] for b in bars][-pack["n"]:]
    item["bars_tail"] = [{"d": b["date"], "c": round(b["close"], 2),
                          "a": b.get("amount") or 0, "v": b.get("volume") or 0}
                         for b in bars[-30:]]
    extra = (f"资金 {(flow_obj or {}).get('net')}" if kind != "指数"
             else f"近5日 {item['ret5']:+.2f}%  连{abs(item['streak'])}日"
                  f"{'涨' if item['streak'] > 0 else '跌'}")
    print(f"  ok {meta['name']:<6} {a['price']:>10.2f} {a['pct']:+6.2f}%  "
          f"位置 {a['pos']:<6} 中枢[{a['zd']},{a['zg']}]  笔{a['bi_count']}  {extra}")
    return item


def build_item(meta: dict, flow: dict, years: int):
    if meta.get("fut"):
        bars = fetch_futures(meta["fut"])
        code = "FUT" + meta["fut"]
    else:
        bars = fetch_ths_multi_year(meta["ths"], years)
        code = "BK" + meta["ths"]

    # 资金
    if meta.get("fut"):
        fl = futures_flow(bars)
    else:
        f = flow.get(meta["flow_name"]) or {}
        fl = None
        if f:
            fl = {
                "kind": "board",
                "inflow": f.get("inflow"), "outflow": f.get("outflow"),
                "net": f.get("net"), "n": f.get("n"),
                "lead": f.get("lead"), "lead_pct": f.get("lead_pct"),
                "net_ratio": round((f.get("net") or 0) / f["inflow"] * 100, 2) if f.get("inflow") else None,
                "date": None,
            }
    return _build(meta, bars, code, "期货" if meta.get("fut") else "板块", fl)


def build_global(meta: dict, gcache: dict | None = None):
    """海外指数：优先复用 collect.py 刚抓好的日线（cache/globals.json），
    缓存缺失或过期才回源 —— pipeline 里这两步是串行的，同批请求发两遍没有意义。"""
    bars = (gcache or {}).get(meta["key"]) or []
    reused = bool(bars)
    if not reused:
        src_ = meta["src"]
        if src_ == "tencent":
            bars = fetch_tencent_global(meta["sym"])
        elif src_ == "sina":
            bars = fetch_sina_global_fut(meta["sym"])
        elif src_ == "naver":
            bars = fetch_naver_index(meta["sym"])
        else:
            return None
    code = "GLB" + meta["key"].upper()
    # 海外指数不套用境内「主力净流入」口径，flow 恒为 None
    it = _build(meta, bars, code, "指数", None)
    if it and reused:
        print(f"      {meta['name']}：复用 collect 缓存，跳过抓取")
    return it


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, default=2, help="板块日线取几年")
    ap.add_argument("--no-global", action="store_true", help="只抓境内板块，跳过海外指数")
    args = ap.parse_args()

    t0 = time.time()
    print("[1/2] 行业资金流（同花顺）…")
    flow = fetch_ths_industry_flow(pages=3)
    print(f"      拿到 {len(flow)} 个行业")

    print("[2/2] 标的日线与结构…")
    items = []
    for meta in SECTORS:
        try:
            it = build_item(meta, flow, args.years)
        except Exception as e:
            print(f"  [!] {meta['name']} 异常: {type(e).__name__} {e}")
            it = None
        if it:
            items.append(it)
        time.sleep(0.4)

    if not args.no_global:
        gcache = src.read_globals_cache()
        print(f"      海外指数…（缓存命中 {len(gcache)}/3）")
        for meta in GLOBALS:
            try:
                it = build_global(meta, gcache)
            except Exception as e:
                print(f"  [!] {meta['name']} 异常: {type(e).__name__} {e}")
                it = None
            if it:
                items.append(it)
            # 命中缓存时没有网络请求，不必等
            if not gcache.get(meta["key"]):
                time.sleep(0.5)

    if not items:
        print("[x] 一个都没拿到")
        return 1

    # 只取 A 股板块的日期：SGX 日经连续合约在北京时间当晚就有"次日"K 线，
    # 放进 max() 会让页头的交易日显示成未来日期。
    trade_date = max((it["dates"][-1] for it in items if it.get("group") != "global"), default="")
    payload = {
        "updated": time.strftime("%Y-%m-%d %H:%M"),
        "trade_date": trade_date,
        "items": items,
        "note": ("板块＝同花顺一级行业；资金流为当日快照（流入/流出/主力净额，单位亿元），"
                 "非历史累计。原油主连取上期能源 SC0，期货无「主力净流入」口径，"
                 "以持仓量变化与估算成交额代表资金。海外指数不适用境内资金流口径。"),
    }
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    print(f"\n✓ public/sectors.json {os.path.getsize(OUT)/1024:.0f} KB · {len(items)} 个标的 · 用时 {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
