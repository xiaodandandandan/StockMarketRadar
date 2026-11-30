# -*- coding: utf-8 -*-
"""
数据源层 —— 多源 + 自动降级

指数 K 线：腾讯（稳定不封） → 东财（含成交额，可能限流）
两市成交额：东财 push2his（上证综指 + 深证成指）
板块 K 线：同花顺 bk_XXXXXX（含成交额，只给 sectors.py 的 6 个固定板块用）

已实测：东财 push2/push2his 行情域存在 IP 级短时限流（RemoteDisconnected），
其余域（datacenter/push2ex/guba）不受影响。因此指数保留腾讯主源，
成交额只发 2 个请求，失败即退化为腾讯成交量口径。

注意：此处不再有「板块代码空间探测」。那套逻辑要并发抓 1000+ 个同花顺板块
日线，慢且容易被限流，产出只服务于已经删掉的板块扫描表。
"""
import os
import re
import json
import time
import random
import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

S = requests.Session()
S.trust_env = False
S.headers.update({"User-Agent": UA})

TS = requests.Session()
TS.trust_env = False
TS.headers.update({"User-Agent": UA, "Referer": "http://q.10jqka.com.cn/"})

_last = [0.0]


def em_get(url, params=None, timeout=12, retry=2, **kw):
    """东财：串行 + 限流 + 退避重试"""
    err = None
    for attempt in range(max(1, retry)):
        wait = 0.55 * (1 + attempt) - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait + random.uniform(0.05, 0.25))
        try:
            r = S.get(url, params=params, timeout=timeout, **kw)
            _last[0] = time.time()
            return r
        except Exception as e:
            err = e
            _last[0] = time.time()
            time.sleep(1.0 * (attempt + 1))
    # retry=0 时循环不进，err 为 None —— 直接 raise 会变成 TypeError
    raise err or RuntimeError(f"东财请求失败：{url}")


def ths_get(url, timeout=12, **kw):
    r = TS.get(url, timeout=timeout, **kw)
    return r


# ============================================================ 指数
TENCENT_IDX = {
    "000001": ("sh000001", "上证指数"),
    "399001": ("sz399001", "深证成指"),
    "399006": ("sz399006", "创业板指"),
    "000688": ("sh000688", "科创50"),
    "000300": ("sh000300", "沪深300"),
}


def fetch_index_tencent(code, lmt=340):
    """腾讯日线：[date, open, close, high, low, volume]。无成交额，量能用 volume。"""
    sym = TENCENT_IDX[code][0]
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    r = S.get(url, params={"param": f"{sym},day,,,{lmt},qfq"}, timeout=12)
    d = r.json().get("data", {}).get(sym, {})
    arr = d.get("day") or d.get("qfqday") or []
    bars = []
    for it in arr:
        if len(it) < 6:
            continue
        bars.append({
            "date": it[0], "open": float(it[1]), "close": float(it[2]),
            "high": float(it[3]), "low": float(it[4]),
            "volume": float(it[5]), "amount": 0.0, "pct": 0.0,
        })
    for i in range(1, len(bars)):
        prev = bars[i - 1]["close"]
        bars[i]["pct"] = (bars[i]["close"] / prev - 1) * 100 if prev else 0
    return {"name": TENCENT_IDX[code][1], "code": code, "bars": bars}


def fetch_index_em(secid, lmt=340):
    """东财日线，含成交额"""
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    p = {"secid": secid, "klt": 101, "fqt": 1,
         "fields1": "f1,f2,f3,f4,f5,f6",
         "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
         "lmt": str(lmt), "end": "20500101"}
    d = em_get(url, params=p).json().get("data")
    if not d or not d.get("klines"):
        return None
    bars = []
    for line in d["klines"]:
        f = line.split(",")
        if len(f) < 7:
            continue
        bars.append({"date": f[0], "open": float(f[1]), "close": float(f[2]),
                     "high": float(f[3]), "low": float(f[4]),
                     "volume": float(f[5]), "amount": float(f[6]),
                     "pct": float(f[8]) if len(f) > 8 and f[8] not in ("", "-") else 0})
    return {"name": d.get("name", ""), "code": d.get("code", ""), "bars": bars}


# ============================================================ 板块（同花顺）
BK_CODE_RE = re.compile(r'^quotebridge_v6_line_bk_(\d{6})_01_\d{4}\(\{"data":"([^"]*)"')


def fetch_ths_board(code, year=None, lmt=None):
    """同花顺板块日线: date,open,high,low,close,volume,amount"""
    year = year or datetime_year()
    url = f"http://d.10jqka.com.cn/v6/line/bk_{code}/01/{year}.js"
    try:
        r = ths_get(url, timeout=10)
    except Exception:
        return None
    if r.status_code != 200 or not r.text:
        return None
    m = BK_CODE_RE.search(r.text)
    if not m:
        return None
    bars = []
    for seg in m.group(2).split(";"):
        f = seg.split(",")
        if len(f) < 7:
            continue
        try:
            bars.append({"date": f"{f[0][:4]}-{f[0][4:6]}-{f[0][6:]}",
                         "open": float(f[1]), "high": float(f[2]), "low": float(f[3]),
                         "close": float(f[4]), "volume": float(f[5]),
                         "amount": float(f[6]), "pct": 0.0})
        except ValueError:
            continue
    for i in range(1, len(bars)):
        prev = bars[i - 1]["close"]
        bars[i]["pct"] = (bars[i]["close"] / prev - 1) * 100 if prev else 0
    return bars[-lmt:] if lmt else bars


def datetime_year():
    import datetime
    return datetime.datetime.now().year


# ---------------------------------------------------------------- 海外指数
# 三个指数各有各的源，没有统一接口：
#   纳斯达克  腾讯 fqkline，只认 us.IXIC（写成 usIXIC 只回 1 根）
#   日经 225  新浪外盘 GlobalFuturesService，symbol=NK 是 SGX 日经连续
#   韩国综合  Naver 移动端，pageSize 硬上限 60，要翻页
# 东财 100.N225 / 100.KS11 长期 ConnectionError，雪球要 token，stooq 要 JS，都不做降级。
GLOBALS = [
    {"key": "nasdaq", "name": "纳斯达克", "src": "tencent", "sym": "us.IXIC", "market": "美股"},
    {"key": "nikkei", "name": "日经225",  "src": "sina",    "sym": "NK",      "market": "日股"},
    {"key": "kospi",  "name": "韩国综合", "src": "naver",   "sym": "KOSPI",   "market": "韩股"},
]


def _fill_pct(bars):
    """按日序补涨跌幅。"""
    for i in range(1, len(bars)):
        prev = bars[i - 1]["close"]
        bars[i]["pct"] = (bars[i]["close"] / prev - 1) * 100 if prev else 0
    return bars


def fetch_tencent_global(sym: str, lmt: int = 520):
    """腾讯全球指数日线：[date, open, close, high, low, volume]，无成交额。"""
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    r = S.get(url, params={"param": f"{sym},day,,,{lmt},qfq"}, timeout=20)
    d = (r.json().get("data") or {}).get(sym) or {}
    arr = d.get("day") or d.get("qfqday") or []
    bars = []
    for it in arr:
        if len(it) < 6:
            continue
        try:
            o, c = float(it[1]), float(it[2])
            if o <= 0 or c <= 0:
                continue
            bars.append({"date": it[0], "open": o, "close": c,
                         "high": float(it[3]), "low": float(it[4]),
                         "volume": float(it[5] or 0), "amount": 0.0,
                         "hold": 0.0, "pct": 0.0})
        except ValueError:
            continue
    bars.sort(key=lambda x: x["date"])
    return _fill_pct(bars)


def fetch_sina_global_fut(sym: str):
    """新浪外盘（NK＝SGX 日经225连续）。外盘走 GlobalFuturesService，
    与国内 InnerFutures 不是同一接口，字段名也不同（全称 vs 缩写）。
    新浪偶发把 open 写成前结算价，越界时用 close 兜底。"""
    url = ("https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20t=/"
           f"GlobalFuturesService.getGlobalFuturesDailyKLine?symbol={sym}")
    r = S.get(url, timeout=25, headers={"Referer": "https://finance.sina.com.cn/"})
    m = re.search(r"(\[\{.*\}\])", r.text, re.S)
    if not m:
        print(f"      [!] 新浪外盘 {sym} 未取到数据")
        return []
    raw = json.loads(m.group(1))
    bars = []
    for x in raw:
        try:
            d = x.get("date") or x.get("d")
            o = float(x.get("open", x.get("o")))
            c = float(x.get("close", x.get("c")))
            h = float(x.get("high", x.get("h")))
            lo = float(x.get("low", x.get("l")))
            if o <= 0 or c <= 0 or not d:
                continue
            bars.append({"date": d, "open": o, "high": h, "low": lo,
                         "close": c, "volume": float(x.get("volume") or x.get("v") or 0),
                         "amount": 0.0,
                         "hold": float(x.get("position") or x.get("p") or 0), "pct": 0.0})
        except (TypeError, ValueError):
            continue
    bars.sort(key=lambda x: x["date"])
    fixed = 0
    for b in bars:
        o = b["open"]
        if o > b["high"] * 1.002 or o < b["low"] * 0.998:
            b["open"] = b["close"]
            fixed += 1
    if fixed:
        print(f"      日经：修正 {fixed} 根 open 越界（换月重合）")
    return _fill_pct(bars)


NAVER_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")
NAVER_PER = 60          # 接口硬上限，超过直接 400


def fetch_naver_index(sym: str = "KOSPI", pages: int = 9):
    """Naver 移动端指数日线。字段为带千分位的字符串，无成交量。"""
    out = {}
    for pg in range(1, max(1, pages) + 1):
        url = f"https://m.stock.naver.com/api/index/{sym}/price"
        try:
            r = S.get(url, params={"pageSize": NAVER_PER, "page": pg},
                      headers={"User-Agent": NAVER_UA}, timeout=15)
        except Exception as e:
            print(f"      Naver p{pg} 失败 {type(e).__name__}")
            break
        if not r.text.strip().startswith("["):
            break
        try:
            arr = r.json()
        except ValueError:
            break
        if not arr:
            break
        for x in arr:
            d = x.get("localTradedAt")
            try:
                c = float(str(x["closePrice"]).replace(",", ""))
                o = float(str(x.get("openPrice") or c).replace(",", ""))
                h = float(str(x.get("highPrice") or c).replace(",", ""))
                lo = float(str(x.get("lowPrice") or c).replace(",", ""))
            except (KeyError, ValueError):
                continue
            if d and c > 0 and d not in out:
                out[d] = {"date": d, "open": o, "close": c, "high": h, "low": lo,
                          "volume": 0.0, "amount": 0.0, "hold": 0.0, "pct": 0.0}
        if len(arr) < NAVER_PER:
            break
        time.sleep(0.25)
    bars = [out[k] for k in sorted(out)]
    return _fill_pct(bars)


def fetch_global_bars(meta: dict):
    """按 meta['src'] 分发到对应源。"""
    kind = meta.get("src")
    if kind == "tencent":
        return fetch_tencent_global(meta["sym"])
    if kind == "sina":
        return fetch_sina_global_fut(meta["sym"])
    if kind == "naver":
        return fetch_naver_index(meta["sym"])
    return []


# ---------------------------------------------------------------- 海外缓存
# collect.py 与 sectors.py 都要三个海外指数的完整日线：前者算评分的 pos/pct，
# 后者画 K 线卡。pipeline 里两者串行，同一批请求没必要发两遍。
# 约定：collect 抓完就落盘，sectors 优先复用 TTL 内的缓存。
CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")
GLOBALS_TTL = 900          # 15 分钟：足够覆盖一次 pipeline，又不至于用到隔夜的盘


def _globals_cache_path() -> str:
    return os.path.join(CACHE_DIR, "globals.json")


def read_globals_cache() -> dict:
    """{key: bars}；文件缺失、损坏或过期都返回空 dict（调用方自行回源）。"""
    try:
        with open(_globals_cache_path(), encoding="utf-8") as f:
            d = json.load(f)
        if time.time() - float(d.get("ts") or 0) > GLOBALS_TTL:
            return {}
        data = d.get("data") or {}
        return {k: v for k, v in data.items() if isinstance(v, list) and len(v) >= 60}
    except Exception:
        return {}


def write_globals_cache(bars_map: dict) -> None:
    """存全量而不是尾部若干根：collect 用全量算位置、sectors 也用同一份，
    两边口径必须一致。截断会让中枢识别基于不同长度的历史，出现「评分为中枢上、
    卡片却画在中枢内」这种自相矛盾。文件约 0.5 MB，只在 cache 目录，不进产物。
    """
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(_globals_cache_path(), "w", encoding="utf-8") as f:
            json.dump({"ts": time.time(), "data": bars_map}, f,
                      ensure_ascii=False, separators=(",", ":"))
    except Exception as e:
        print(f"      [!] 海外缓存写入失败 {type(e).__name__}")
