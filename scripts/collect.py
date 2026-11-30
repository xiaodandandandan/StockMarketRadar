# -*- coding: utf-8 -*-
"""
大盘空仓入场信号分析复盘工作台 —— 数据采集 + 缠论结构计算 + 评分

数据源（多源自动降级，详见 sources.py）:
  指数日线   腾讯（不封 IP）
  两市成交额 东财 push2his（上证综指 + 深证成指，只 2 个请求）→ 失败退回腾讯成交量
  涨跌停生态 东财 push2ex
  题材热度   zx.10jqka.com.cn 强势股归因

用法:  python collect.py
"""
import os
import sys
import json
import time
from datetime import datetime
from collections import defaultdict

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chanlun_core as K
import sources as src

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(BASE, "cache")
PUBLIC = os.path.join(BASE, "public")
os.makedirs(PUBLIC, exist_ok=True)

UA = src.UA
S = src.S

IDX_LIST = [("000001", "上证指数"), ("399001", "深证成指"),
            ("399006", "创业板指"), ("000688", "科创50"),
            ("000300", "沪深300")]

POS_CN = {"above": "中枢上", "inside": "中枢内", "below": "中枢下"}


# ---------------------------------------------------------------- 海外指数
def fetch_overseas():
    """纳指 / 日经225 / 韩国综合：抓取逻辑在 sources.py，结构与 A 股同源。

    返回极简结构 —— 评分与外圈联动判定只需要位置和当日涨跌。
    这里抓到的完整日线顺手落到 cache/globals.json：sectors.py 要给这三个指数
    画 K 线卡，同一批请求没必要再发一遍。
    """
    out = []
    bars_map = {}
    for meta in src.GLOBALS:
        try:
            bars = src.fetch_global_bars(meta)
        except Exception as e:
            print(f"  [warn] {meta['name']}: {type(e).__name__} {e}")
            continue
        if bars:
            bars_map[meta["key"]] = bars
        a = chan_analysis(meta["name"], "GLB" + meta["key"].upper(), bars)
        if not a:
            continue
        out.append({k: a[k] for k in ("name", "code", "price", "pct", "pos")}
                   | {"key": meta["key"], "market": meta["market"],
                      "date": bars[-1]["date"],
                      "ret20": a.get("ret20"), "zg": a.get("zg"), "zd": a.get("zd")})
        print(f"  {meta['name']}: {a['price']} {a['pct']:+.2f}% "
              f"中枢[{a['zd']},{a['zg']}] {POS_CN.get(a['pos'], '—')}")
        time.sleep(0.4)
    if bars_map:
        src.write_globals_cache(bars_map)
    return out


# ---------------------------------------------------------------- 两市成交额
def _wrap_market(series, idx_data, unit):
    """把「日成交额序列」收成 market 对象：末值 + 近 60 日 + 5/20 日量能比。"""
    if len(series) < 21:
        return {}
    vals = [x["v"] for x in series]
    a5, a20 = sum(vals[-5:]) / 5, sum(vals[-20:]) / 20
    return {"amount": vals[-1], "amount_history": series,
            "vol_ratio": round(a5 / a20, 3) if a20 else 0,
            "avg20": a20, "pct": idx_data[0]["pct"] if idx_data else 0,
            "unit": unit}


def _by_volume(idx_data):
    """降级口径：上证 + 深证成指的成交量之和。量能比仍成立，但绝对值不是金额。"""
    sh = next((x for x in idx_data if x["code"] == "000001"), None)
    sz = next((x for x in idx_data if x["code"] == "399001"), None)
    if not sh or not sz:
        return {}
    m = {b["date"]: b["volume"] for b in sh["bars"]}
    for b in sz["bars"]:
        if b["date"] in m:
            m[b["date"]] += b["volume"]
    return _wrap_market([{"date": d, "v": m[d]} for d in sorted(m)][-60:], idx_data, "volume")


def _turnover_cache_path():
    return os.path.join(CACHE, "turnover.json")


def _read_turnover_cache():
    try:
        with open(_turnover_cache_path(), encoding="utf-8") as f:
            return json.load(f).get("series") or []
    except Exception:
        return []


def _write_turnover_cache(series):
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(_turnover_cache_path(), "w", encoding="utf-8") as f:
            json.dump({"ts": time.time(), "series": series}, f, ensure_ascii=False)
    except Exception:
        pass


def fetch_turnover(idx_data):
    """沪深两市成交额 = 上证综指 + 深证成指的日成交额之和。

    以前用「一级行业板块成交额加总」近似：必须先探测 1000+ 个同花顺板块代码
    （慢、易被限流），且任一板块抓失败当天总额就少一大截（实测曾低到真实值的
    1/15）。改成直接取两家交易所旗舰指数的成交额：2 个请求、口径稳定、
    与指数 K 线严格同日。

    东财 push2his 有 IP 级短时限流，一天里连着重扫几次就可能整域 RemoteDisconnected。
    所以成功一次就把序列落盘，失败时先看缓存里有没有「同一交易日」的金额，
    有就直接用（同一天重复跑不会因为限流降级），没有才退到成交量口径。
    """
    trade_date = idx_data[0]["bars"][-1]["date"] if idx_data else ""
    acc = {}
    for secid, key in (("1.000001", "sh"), ("0.399001", "sz")):
        r = None
        # 三轮递减重试：限流窗口通常几分钟，等一等往往就通了。
        for attempt, wait in enumerate((0, 5, 8)):
            if wait:
                time.sleep(wait)
            try:
                r = src.fetch_index_em(secid)
            except Exception as e:
                print(f"  [warn] 成交额 {secid} 第{attempt + 1}轮: {type(e).__name__}")
                r = None
            if r and r["bars"]:
                break
        if not r or not r["bars"]:
            cached = _read_turnover_cache()
            if cached and cached[-1].get("date") == trade_date:
                print(f"  [!] 东财限流，用本地缓存的 {trade_date} 成交额（同日重跑不降级）")
                return _wrap_market(cached, idx_data, "amount")
            print("  [!] 东财成交额取数失败，量能退化为成交量口径")
            return _by_volume(idx_data)
        acc[key] = {b["date"]: b["amount"] for b in r["bars"] if b.get("amount")}
        time.sleep(0.4)
    dates = sorted(set(acc["sh"]) & set(acc["sz"]))
    series = [{"date": d, "v": acc["sh"][d] + acc["sz"][d]} for d in dates][-60:]
    _write_turnover_cache(series)
    return _wrap_market(series, idx_data, "amount")


# ---------------------------------------------------------------- 涨跌停生态
def fetch_limit_pool(date_str):
    out = {"zt": [], "dt": []}
    for key, api, sort in [("zt", "getTopicZTPool", "fbt:asc"),
                           ("dt", "getTopicDTPool", "fund:asc")]:
        url = f"https://push2ex.eastmoney.com/{api}"
        p = {"ut": "7eea3edcaed734bea9cbfc24409ed989", "dpt": "wz.ztzt",
             "Pageindex": 0, "pagesize": 300, "sort": sort, "date": date_str}
        try:
            d = src.em_get(url, params=p, timeout=10).json()
        except Exception as e:
            print(f"  [warn] limit {key}: {e}")
            continue
        for it in ((d.get("data") or {}).get("pool") or []):
            out[key].append({
                "code": it.get("c"), "name": it.get("n"),
                "pct": round(float(it.get("zdp") or 0), 2),
                "amount": it.get("amount") or 0,
                "lb": it.get("lbc") or 0,
                "first_time": it.get("fbt"), "last_time": it.get("lbt"),
                "reason": (it.get("hybk") or ""),
            })
    return out


# ---------------------------------------------------------------- 题材热度
def fetch_ths_hot():
    d = datetime.now().strftime("%Y-%m-%d")
    url = (f"http://zx.10jqka.com.cn/event/api/getharden/date/{d}"
           f"/orderby/date/orderway/desc/charset/GBK/")
    try:
        j = src.em_get(url, timeout=10).json()
    except Exception as e:
        print(f"  [warn] ths hot: {e}")
        return []
    rows = j.get("data") or []
    out = []
    for r in rows:
        tags = [x.strip() for x in str(r.get("reason", "")).split("+") if x.strip()]
        out.append({"name": r.get("name"), "code": r.get("code"),
                    "pct": r.get("zhangfu"), "tags": tags})
    return out


# ---------------------------------------------------------------- 缠论
def chan_analysis(name, code, bars):
    if not bars or len(bars) < 60:
        return None
    st = K.structure(bars)
    hits = K.detect(bars)
    last = bars[-1]
    zs = st["zs"]
    cur = zs[-1] if zs else None
    zg = cur[3] if cur else None
    zd = cur[2] if cur else None
    price = last["close"]
    pos = "unknown"
    if zg and zd:
        pos = "above" if price > zg else ("below" if price < zd else "inside")

    bi = st["bi"]
    bi_dir = ("up" if bi[-1][2] > bi[-2][2] else "down") if len(bi) >= 2 else None
    md = st["md"]

    ret20 = (price / bars[-21]["close"] - 1) * 100 if len(bars) > 21 else None
    ret60 = (price / bars[-61]["close"] - 1) * 100 if len(bars) > 61 else None

    # 量能：优先成交额，缺失时退回成交量（同源比较，不混用）
    has_amt = any(b["amount"] for b in bars[-25:])
    series = [(b["amount"] if has_amt else b["volume"]) for b in bars]
    s5 = sum(series[-5:]) / 5
    s20 = sum(series[-20:]) / 20
    vol_ratio = s5 / s20 if s20 else None

    sig = None
    if hits:
        h = hits[-1]
        sig = {"type": h["type"], "date": h["date"], "note": h.get("note", ""),
               "why": h.get("why", []), "stop": h.get("stop")}

    hist = []
    try:
        for s in K.scan_signals(bars, min_bars=90,
                                types=("一类买点", "二类买点", "三类买点")):
            hist.append({"type": s["type"], "date": s["sig_date"],
                         "alive": s["alive"], "stop": s.get("stop")})
    except Exception:
        pass

    return {
        "name": name, "code": code, "price": round(price, 2),
        "pct": round(last["pct"], 2),
        "zg": zg, "zd": zd, "pos": pos,
        "zs_count": len(zs), "bi_count": len(bi), "bi_dir": bi_dir,
        "macd": round(md[-1], 2) if md else None,
        "ret20": round(ret20, 2) if ret20 is not None else None,
        "ret60": round(ret60, 2) if ret60 is not None else None,
        "vol_ratio": round(vol_ratio, 3) if vol_ratio else None,
        "vol_unit": "额" if has_amt else "量",
        "sig": sig, "hist": hist[-4:],
        "bars": bars, "structure": st,
    }


# ---------------------------------------------------------------- K 线打包
def _kline_series(ix, lookback=160):
    """dates 与 pack 的 n 对齐 —— 写死 [-160:] 在 bars 不足时会错位。"""
    pk = K.pack(ix["bars"], lookback=lookback)
    return {"name": ix["name"], "pack": pk,
            "dates": [b["date"] for b in ix["bars"]][-pk["n"]:]}


# ---------------------------------------------------------------- 评分
def build_signal(indices, limit, market, overseas=None):
    """四维加权：结构 40 · 量能 25 · 宽度 20 · 外围 15 = 100

    外围（海外三指数）是独立一维：A 股与海外不在同一时区、也不共享资金口径，
    单独给分比塞进「结构」里更能看出是哪一头在拖。

    原来还有一维「社区情绪」（股吧标题多空词频），已删除：词表计数无法区分
    反讽、问句、复述他人观点，也无法区分「讨论热度」和「方向」，实测同一批
    标题换个分档口径就能得出相反结论，不具备判断多空的信息量。宁缺勿滥——
    一维不可靠的分数会污染总分，且复盘时无法归因。
    """
    overseas = overseas or []
    dims = []
    total = 0.0

    # ---- 结构 40（5 个指数各 8 分）
    #   位置是主判据：跌破中枢 = 0 分，站上中枢才给高分。
    #   向上笔只在「中枢内/上方」才加分 —— 跌破中枢后的反弹笔不能算结构改善。
    SIG_BONUS = {"一类买点": 3.4, "二类买点": 3.0, "三类买点": 3.0, "中枢突破": 2.0}
    s_sum, n_idx, reasons = 0.0, 0, []
    for ix in indices:
        if not ix:
            continue
        n_idx += 1
        pos = ix["pos"]
        base = {"above": 5.0, "inside": 3.0}.get(pos, 0.0)
        if ix["bi_dir"] == "up" and pos in ("above", "inside"):
            base += 1.0
        if ix["sig"]:
            t = ix["sig"]["type"]
            base += SIG_BONUS.get(t, 1.0)
            reasons.append(f"{ix['name']} {t}（{ix['sig']['date']}）")
        s_sum += min(8.0, base)
    s_struct = round(s_sum, 1)
    total += s_struct
    if not reasons:
        below_n = sum(1 for x in indices if x and x["pos"] == "below")
        if below_n >= n_idx and n_idx:
            reasons = [f"{below_n}/{n_idx} 个指数收于最后中枢下方，结构仍处下跌段"]
        else:
            reasons = ["五大指数均未出现有效买点信号"]
    dims.append({"key": "结构", "score": s_struct, "max": 40,
                 "text": "；".join(reasons)})

    # ---- 量能 25
    vr = market.get("vol_ratio") or 0
    if vr >= 1.2:
        s_vol, vtxt = 25, f"放量，5日均额/20日均额 {vr:.2f}，资金转入"
    elif vr >= 1.0:
        s_vol, vtxt = 19.5, f"温和放量，量能比 {vr:.2f}"
    elif vr >= 0.85:
        s_vol, vtxt = 12, f"量能持平，量能比 {vr:.2f}"
    elif vr >= 0.7:
        s_vol, vtxt = 7, f"缩量，量能比 {vr:.2f}，观望情绪"
    else:
        s_vol, vtxt = 3.5, f"显著缩量，量能比 {vr:.2f}，存量博弈"
    if market.get("pct", 0) > 0 and vr < 0.85:
        s_vol -= 3
        vtxt += "；价涨量缩，持续性存疑"
    if market.get("pct", 0) < 0 and vr > 1.15:
        s_vol -= 3
        vtxt += "；价跌量增，抛压释放中"
    s_vol = round(max(3.5, s_vol), 1)
    total += s_vol
    dims.append({"key": "量能", "score": s_vol, "max": 25, "text": vtxt})

    # ---- 宽度 20
    zt, dt = len(limit["zt"]), len(limit["dt"])
    lb_max = max([x["lb"] for x in limit["zt"]], default=0)
    if zt >= 80:
        s_br, btxt = 20, f"涨停 {zt} 家，赚钱效应强"
    elif zt >= 50:
        s_br, btxt = 16, f"涨停 {zt} 家，局部活跃"
    elif zt >= 30:
        s_br, btxt = 11, f"涨停 {zt} 家，赚钱效应偏弱"
    else:
        s_br, btxt = 5, f"涨停 {zt} 家，赚钱效应弱"
    if dt >= 20:
        s_br -= 5
        btxt += f"；跌停 {dt} 家，风险释放中"
    if zt and dt and zt > 3 * dt and zt >= 40:
        s_br = min(20, s_br + 3)
        btxt += f"；涨跌停比 {zt}:{dt} 健康"
    s_br = round(max(2.5, s_br), 1)
    total += s_br
    dims.append({"key": "宽度", "score": s_br, "max": 20,
                 "text": btxt + (f"，最高 {lb_max} 连板" if lb_max else "")})

    # ---- 外围 15（纳指 / 日经 / 韩综 各 5 分）
    #   位置给主分，当日红盘再加；三个全跌直接 0 分 —— 这是「全球无风险偏好」的状态，
    #   每个指数还留位置分会让这个口径失去意义。
    n_ov = len(overseas)
    ov_down = sum(1 for g in overseas if (g.get("pct") or 0) < 0)
    ov_up = sum(1 for g in overseas if (g.get("pct") or 0) > 0)
    if not n_ov:
        s_ov, otxt = 0, "海外指数未取到"
    elif ov_down == n_ov:
        s_ov = 0
        otxt = (f"{n_ov} 个海外指数同步下跌（" +
                "、".join(f"{g['name']} {g['pct']:+.2f}%" for g in overseas) +
                "），外围无风险偏好")
    else:
        ov_sum = 0.0
        for g in overseas:
            base = 4.0 if g.get("pos") == "above" else (2.5 if g.get("pos") == "inside" else 0.0)
            if (g.get("pct") or 0) >= 0:
                base += 1.0
            ov_sum += min(5.0, base)
        s_ov = round(ov_sum, 1)
        parts = "、".join(
            f"{g['name']} {POS_CN.get(g.get('pos'), '—')} {(g.get('pct') or 0):+.2f}%"
            for g in overseas)
        otxt = f"{parts}；{ov_up} 涨 {n_ov - ov_up - ov_down} 平 {ov_down} 跌"
    total += s_ov
    dims.append({"key": "外围", "score": s_ov, "max": 15, "text": otxt})

    score = round(total, 1)

    # 结构是硬闸门：量能与宽度再高，也不能在结构没转好时给出「入场」结论。
    # 只约束等级，不篡改总分 —— 分数必须等于四维之和，否则复盘时对不上。
    # 「空仓等待」和「防御」是同一姿态（空仓）的两个严重度：前者是结构没坏、没买点，
    # 后者是结构已坏。两者都写清「空仓」，避免只看到分数就误读成可以试探。
    sr = s_struct / 40.0
    if score >= 72:
        level, tag = "结构转多", "多指数站上中枢且有量能配合，入场条件基本满足"
    elif score >= 55:
        level, tag = "待确认", "结构局部转好，量能或宽度未共振，观察等确认，仍属空仓状态"
    elif score >= 38:
        level, tag = "空仓等待", "结构未破坏但无有效买点，量能不足，维持空仓"
    else:
        level, tag = "防御", "多数指数位于中枢下方或量能萎缩，维持空仓，优先规避回撤"

    if sr < 0.15:
        level, tag = "防御", "指数普遍收于中枢下方，结构处下跌段，维持空仓，反弹不构成入场条件"
    elif sr < 0.40 and level in ("结构转多", "待确认"):
        level, tag = "空仓等待", "结构分化但多数仍在弱势区，宽度活跃不等于结构转多，维持空仓"

    # 外围联动闸门：A 股与海外同步下跌，不再保留「待确认」这种中间态
    a_down = sum(1 for x in indices if x and (x.get("pct") or 0) < 0)
    global_down = bool(n_ov) and ov_down == n_ov and n_idx and a_down == n_idx
    if global_down:
        level, tag = "防御", f"A 股 {a_down} 个指数与海外 {n_ov} 个指数同步下跌，维持空仓"

    POSTURE = {"结构转多": "可入场", "待确认": "观察", "空仓等待": "空仓", "防御": "空仓"}
    posture = POSTURE.get(level, "空仓")

    # ---- 入场条件逐项核对（比总分更有行动指导性）
    above_n = sum(1 for x in indices if x and x["pos"] == "above")
    checks = [
        {"k": "结构", "ok": above_n >= 2,
         "now": f"{above_n}/{n_idx} 个指数站上中枢", "need": "≥2 个"},
        {"k": "量能", "ok": vr >= 1.0,
         "now": f"量能比 {vr:.2f}", "need": "≥1.00"},
        {"k": "宽度", "ok": zt >= 50 and dt <= 20,
         "now": f"涨停 {zt} / 跌停 {dt}", "need": "涨停≥50 且 跌停≤20"},
        {"k": "外围", "ok": bool(n_ov) and ov_down < n_ov,
         "now": f"海外 {ov_down}/{n_ov} 下跌" if n_ov else "未取到",
         "need": "不全跌"},
    ]
    passed = sum(1 for c in checks if c["ok"])

    return {"score": score, "level": level, "posture": posture, "text": tag, "dims": dims,
            "struct_ratio": round(sr, 3),
            "checks": checks, "passed": passed, "check_total": len(checks),
            "overseas": {"n": n_ov, "down": ov_down, "up": ov_up,
                         "all_down": bool(n_ov) and ov_down == n_ov,
                         "global_down": global_down, "score": s_ov, "max": 15}}


# ---------------------------------------------------------------- 主流程
def main():
    t0 = time.time()

    # ---- 1 指数
    print("[1/5] 指数日线（腾讯）…")
    idx_data = []
    for code, nm in IDX_LIST:
        try:
            r = src.fetch_index_tencent(code)
        except Exception as e:
            print(f"  [warn] {nm}: {e}")
            continue
        a = chan_analysis(nm, code, r["bars"])
        if not a:
            continue
        idx_data.append(a)
        print(f"  {nm}: {a['price']} 中枢[{a['zd']},{a['zg']}] {a['pos']} "
              f"信号={a['sig']['type'] if a['sig'] else '无'}")

    # ---- 2 两市成交额
    print("[2/5] 两市成交额（东财 上证综指 + 深证成指）…")
    market = fetch_turnover(idx_data)
    if market:
        print(f"  成交额 {market['amount']/1e8:.0f} 亿 · 量能比 {market['vol_ratio']:.2f}"
              f" · 口径 {market['unit']}")
    else:
        print("  [!] 成交额为空，量能维度按 0 计")

    # ---- 3 海外指数（评分第五维）
    print("[3/5] 海外指数（纳指 / 日经 / 韩综）…")
    overseas = fetch_overseas()
    print(f"  拿到 {len(overseas)} 个")

    # ---- 4 涨跌停
    print("[4/5] 涨跌停生态（东财 push2ex）…")
    limit = fetch_limit_pool(datetime.now().strftime("%Y%m%d"))
    if not limit["zt"]:
        limit = fetch_limit_pool((datetime.now()).strftime("%Y%m%d").replace(
            datetime.now().strftime("%d"), f"{max(1,datetime.now().day-1):02d}"))
    print(f"  涨停 {len(limit['zt'])} / 跌停 {len(limit['dt'])}")

    # ---- 5 题材
    print("[5/5] 题材热度（同花顺）…")
    hot = fetch_ths_hot()
    tag_cnt = defaultdict(int)
    for h in hot:
        for tg in h["tags"]:
            tag_cnt[tg] += 1
    tags = sorted(tag_cnt.items(), key=lambda x: -x[1])[:16]
    print(f"  强势股 {len(hot)} | 题材 {len(tags)}")

    signal = build_signal(idx_data, limit, market, overseas)
    print(f"  信号 {signal['score']} → {signal['level']}")

    out = {
        "meta": {
            "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "trade_date": idx_data[0]["bars"][-1]["date"] if idx_data else "",
            "source": "腾讯指数 · 东财成交额 · 东财涨跌停池 · 同花顺热点",
        },
        "signal": signal,
        "market": market,
        "overseas": overseas,
        "indices": [{k: v for k, v in x.items() if k not in ("bars", "structure")}
                    for x in idx_data],
        "kline": {x["code"]: _kline_series(x) for x in idx_data},
        "limit": {"zt": limit["zt"][:40], "dt": limit["dt"][:20],
                  "zt_n": len(limit["zt"]), "dt_n": len(limit["dt"])},
        "themes": [{"tag": t, "n": n} for t, n in tags],
        "hot": hot[:30],
    }

    out_path = os.path.join(PUBLIC, "data.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"\n✓ public/data.json {os.path.getsize(out_path)/1024:.0f} KB  用时 {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
