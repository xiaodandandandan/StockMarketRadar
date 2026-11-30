# 大盘入场信号 · 缠论复盘工作台

Vue 3 + TypeScript + Vite 的单页看板：两市成交额 + 上证 / 深证 / 创业板 / 科创50 / 沪深300 的缠论结构
  
→ 判断当前空仓者该不该进场；
  
再叠加涨跌停生态、题材热度、板块走势与资金、海外联动。

职责边界很硬：**Python 只负责采集与计算，前端只负责展示**。
  
两侧的契约是 `public/data.json` 与 `public/sectors.json`（字段定义见 `src/types/market.ts`）。

## 从零部署

前置：**Python 3.9+**、**Node 18+**。Windows / macOS / Linux 均可，不需要预先装任何 Python 包。

```bash
git clone <仓库地址> market-dashboard
cd market-dashboard

python scripts/setup.py --install   # 自检环境 + 装 pip / npm 依赖
python scripts/pipeline.py          # 采集 → 构建 → 打包，出单文件网页
```

`setup.py` 只做三件事：确认 Python 与 Node 版本够、`pip install -r requirements.txt`、`npm install`。
它不写任何全局配置，依赖只落在项目内的 `node_modules/` 和当前解释器的 site-packages 里。
想隔离环境就先 `python -m venv .venv` 并激活，脚本会优先识别项目下的 `.venv/`。

三个平台的命令写法：

| 平台 | Python 命令 | 备注 |
|---|---|---|
| Windows | `py scripts\setup.py --install` | 也可能是 `python`，取决于安装方式 |
| macOS / Linux | `python3 scripts/setup.py --install` | 系统通常只有 `python3` |

版本不够或依赖缺失时，`setup.py` 会直接告诉你缺哪项、该敲什么命令，退出码非 0。

## 一键出网页

```bash
python scripts/pipeline.py          # 采集 → 构建 → 打包，约 45–60 秒
```

产物 `dist/market-signal.html`：JS / CSS / 两份 JSON 全部内联，**双击即开**，可以直接发给别人。
不想重新构建时用 `python scripts/pipeline.py --data`，只重采数据。

## 启动（改代码时）

```bash
npm install      # 首次
npm run dev      # 开发：http://localhost:5173
npm run build    # vue-tsc 类型检查 + 打包到 dist/
npm run preview  # 预览构建产物
```

> 从 v2 起不再支持双击 `index.html` 直接看：入口是 ES module 且前端用 `fetch` 读 JSON，
> `file://` 协议下都会被 CORS 拦住。要「拷走就能开」的形态，用上面那条 `pipeline.py`。

URL 参数：`?theme=light|dark`、`?open=000001` / `?open=nasdaq`（直接弹出某个标的大图，指数可用代码、板块可用短名）、
`?probe=1|3|4|5|6|9`（自检探针）。

## 图表交互

五个指数（上证 / 深证 / 创业板 / 科创50 / 沪深300）都有独立的缠论图，两种入口：

- **缠论结构总览**：五张小图并排，各自画出 K 线、笔、中枢与最后笔端点，卡片底部标出
    
  位置、量比、是否有买点。点击任一 → 弹窗放大。
- **主图**：顶部 tab 或上方指数卡片切换，右侧「结构读数」「历史信号复盘」跟随切换。

主图与弹窗共享同一个视窗状态（在弹窗里移动，关掉后主图停在同一位置）：

| 操作             | 效果                      |
| -------------- | ----------------------- |
| 按住拖拽           | 左右平移                    |
| 滚轮             | 以光标位置为锚点缩放（18 ~ 全部 K 线） |
| ◀ ▶ / ← →      | 按 20%~40% 视窗宽度翻页        |
| ＋ － / ↑ ↓      | 缩放                      |
| 单击图表           | 弹窗放大（拖拽后不触发）            |
| 双击 / 全览 / Home | 复位到全部 K 线               |
| Esc            | 关闭弹窗                    |

弹窗内顶部也能直接切换指数，底部显示当前区间与总根数。

## 刷新数据

采集与前端解耦：Python 只产出 JSON，前端启动时 `fetch`。

### 页面上点「重新扫描」

页头右上角有一个 **重新扫描** 按钮，点一下就会依次重跑 `collect.py` 与 `sectors.py`，
跑完自动重新拉取 JSON 并刷新全页，不用切终端。

它靠 `vite.config.ts` 里的一个中间件实现（前端是静态页，自己跑不了 Python）：

| 端点 | 作用 |
|---|---|
| `POST /api/rescan` | 开始一次扫描；已在跑则返回 409 |
| `GET /api/rescan/status` | 进度、日志尾、新的 `trade_date` |

- 只在 `npm run dev` / `npm run preview` 下可用。把 `dist/` 丢给纯静态服务器时端点不存在，
  按钮会提示「请用 npm run dev」，不影响看数。
- Python 解释器按顺序找：`MB_PYTHON` 环境变量 → 项目内 `.venv` → WorkBuddy 托管 venv → `python`。
  本机系统 `python` 没有 requests，所以走按钮比手敲命令更省事。
- 页头的「交易日」胶囊在数据距今超过 3 天时会变金色，提示该点了。

### 命令行

```bash
pip install -r requirements.txt   # 只有 requests；缠论内核是纯标准库

python scripts/collect.py     # 指数/成交额/海外/涨跌停/题材 → public/data.json   约 20–40 秒
python scripts/sectors.py     # 板块与海外 K 线 → public/sectors.json   约 13 秒（海外走缓存）

npm run refresh               # 上面两条顺序跑（短别名）
```

`collect.py` 抓完海外三指数会把完整日线写进 `cache/globals.json`，`sectors.py` 在 15 分钟内直接复用，
省掉 3 次跨境请求。单独跑 `sectors.py` 时缓存过期会自动回源。

也可以走 npm 脚本：`npm run collect` / `npm run collect:sectors`（内部调 `python`，
所以要求 `python` 在 PATH 且已装 requests；本机系统 python 没装 requests，
直接调 `~/.workbuddy/binaries/python/envs/default/Scripts/python.exe` 更稳）。

两个脚本的数据源不同，`sectors.py` 跑挂不影响主看板（页面会显示引导而不是报错）。
建议每个交易日 15:30 之后各跑一次，或直接点页头那个按钮。

> 板块扫描（479 个板块排行的表 + 代码空间探测）已删除：它要并发抓 1000+ 个同花顺
> 板块日线，慢且易被限流，而且任一板块漏抓会让当日成交额少一大截。量能维度改为
> 「上证综指 + 深证成指」的成交额之和，两个请求搞定。

## 自检

改完组件或样式后，用无头浏览器跑一遍，比人工翻 9 张 canvas 靠谱：

```bash
npm run build && npm run preview        # 或 npm run dev
chrome --headless=new --virtual-time-budget=9000 \
  --dump-dom "http://localhost:4173/?probe=1" | grep -o "<title>.*</title>"
```

| 探针         | 断言                                                                       |
| ---------- | ------------------------------------------------------------------------ |
| `?probe=1` | 区块计数（4 维 / 5 卡 / 9 板块卡 / 5 缩略图 / 8 联动芯片 / 涨跌停行数）、主图 canvas 尺寸、横向溢出、JS 错误 |
| `?probe=3` | 视窗接口：平移 → 缩放 → 全览 → 切标的 → 开弹窗 → 弹窗 canvas 尺寸                             |
| `?probe=4` | 真实指针事件：单击开弹窗（拖拽不误触）、拖拽平移、滚轮缩放、方向键翻页、缩略图点击                                |
| `?probe=5` | 板块卡与联动判定：卡片数、判定文案、卡片点击开弹窗、弹窗内切标的                                         |
| `?probe=6` | 「重新扫描」按钮：POST /api/rescan 与轮询链路是否接通                                       |
| `?probe=9` | 重绘基准：60 次 `drawChart` 期间 `getComputedStyle` 的调用次数（取色缓存生效时应为 **0**）           |

探针只在带参数时动态加载（独立 chunk，约 4 KB），正常访问不加载、不影响首屏。
**单文件版（`dist/market-signal.html`）里探针不可用** —— 它靠动态 import 加载独立 chunk，
`file://` 下取不到。要自检就开 dev 服。

`chanlun_core.py` 来自 `chanlun-kline` 技能，纯标准库，无第三方依赖。

## 踩过的坑

- `.up` / `.down` 曾只写了 `.tag.up` 的样式，没有裸类定义，于是 `cls()` 返回的 `up/down`
    
  在指数卡与联动带里**一直不上色**——页面看着"正常"，只是涨跌幅都是正文色。
    
  现在 `styles/base.css` 里有 `.up / .down / .neu` 三条裸类（A 股口径涨红跌绿）。
    
  改样式时不要只改 `.tag.*`。
- 成交额曾用「一级行业板块成交额加总」近似：只要当天有一部分板块抓取失败（同花顺并发限流很常见），
  总额就会掉到真实值的零头（实测出现 1329 亿，真实约 1.4 万亿），量能维度直接判成「显著缩量」。
  改成两家交易所旗舰指数相加后不再依赖批量抓取，当天就能对得上。
- 情绪维曾两次出问题：先是 0:0（无样本）按 0.5 计成「中性」白送 7 分；后来改成反向计分，
  又变成「同一批标题换个分档就能得出相反结论」。最终整维删除 —— 不可靠的分数比没有分数更糟。


- **`dates` 与 `pack.n` 必须对齐**。`K.pack(bars, lookback=180)` 只保留最后 180 根，
  而 `item["dates"]` 曾写成全量 `[b["date"] for b in bars]`；前端按 `dates[end]` 取日期，
  纳指（520 根）的弹窗就直接显示成半年前 —— 用户看到的就是「纳斯达克 K 线显示 2025.6.10」。
  现在后端按 `pack["n"]` 截 dates，前端 `datesOf()` 再兜一层 `slice(-n)`。
- Vue 里 `openModal()` 之后立刻查 DOM 会查不到（异步更新），探针必须 `await nextTick()`。
- **不要在用 `getComputedStyle` 的循环里画图**。`cssv()` 取色会强制样式重算，原先写在 K 线
  与分型的循环内（每根 2 次 × 90 根 × 9 张画布），拖拽一帧就要算上千次。现在改成
  `palette()` 在 `drawChart` 开头取全 7 个颜色、按 `dataset.theme` 缓存，`?probe=9`
  可复核：60 次重绘期间 `getComputedStyle` 应为 0 次。
- 拖拽重绘走 `requestAnimationFrame` 合并（`ChanChart.vue` 的 `schedule`），不是直接调 `draw`。
  `pointermove` 在 120Hz 屏上每秒过百次，同步画会把同一帧重复绘很多遍。改探针断言画面前记得先等一帧。

## 两个已知边界

1. **一类买点的引擎口径不等于缠论严格定义**：只比较最后两组下跌段，不含「必须是趋势」
     
   （≥2 个同级别中枢依次下移）这一要件，创新低的盘整背驰会被计入。
2. **图上「当前信号」≠「历史出现过」**：`detect()` 是随新 K 线右移的滑动窗口，信号会过期消失。
     
   历史信号走 `scan_signals()` 逐根切片复算，两者在页面上分开呈现。
