import { defineConfig, type Connect, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'
import { spawn, execFileSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import path from 'node:path'

const ROOT = fileURLToPath(new URL('.', import.meta.url))

/* ------------------------------------------------------------------ 重扫接口
 *
 * 前端是静态页，跑不了 Python；「重新扫描」按钮通过 dev / preview 服务器的
 * 一个中间件去 spawn 采集脚本。做法是同步排队、异步执行、前端轮询：
 *
 *   POST /api/rescan          开始（已在跑则 409）
 *   GET  /api/rescan/status   进度 + 日志尾 + 新的 trade_date
 *
 * 只在 `npm run dev` / `npm run preview` 下可用。把 dist/ 丢给纯静态服务器时
 * 这两个端点不存在，前端会退化成一句提示，不影响看数。
 */

interface RescanState {
  running: boolean
  step: string
  ok: boolean | null
  error: string
  startedAt: string
  endedAt: string
  log: string[]
  tradeDate: string
}

const state: RescanState = {
  running: false,
  step: '',
  ok: null,
  error: '',
  startedAt: '',
  endedAt: '',
  log: [],
  tradeDate: '',
}

const now = (): string => new Date().toLocaleTimeString('zh-CN', { hour12: false })

/** 单步采集上限：正常 collect 约 40s、sectors 约 25s，留足余量 */
const STEP_TIMEOUT = 180_000

const pushLog = (line: string): void => {
  const t = line.replace(/\r/g, '').trimEnd()
  if (!t) return
  state.log.push(t)
  // 只留尾部，避免长时间挂着把内存吃满
  if (state.log.length > 240) state.log.splice(0, state.log.length - 240)
}

/** 找可用的 python：环境变量 > 项目 .venv > WorkBuddy 托管 venv > PATH 里的 python */
/** Node 没有内置 which：跑一次平台自带的查找命令，失败返回 null。 */
function which(cmd: string): string | null {
  try {
    const bin = process.platform === 'win32' ? 'where' : 'which'
    const out = execFileSync(bin, [cmd], {
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
    })
    const first = out
      .split(/\r?\n/)
      .map((s) => s.trim())
      .find(Boolean)
    return first || null
  } catch {
    return null
  }
}

function pythonBin(): string {
  const cands = [
    process.env.MB_PYTHON,
    path.join(ROOT, '.venv', 'Scripts', 'python.exe'),
    path.join(ROOT, '.venv', 'bin', 'python'),
    path.join(homedir(), '.workbuddy', 'binaries', 'python', 'envs', 'default', 'Scripts', 'python.exe'),
    path.join(homedir(), '.workbuddy', 'binaries', 'python', 'envs', 'default', 'bin', 'python'),
  ].filter((x): x is string => !!x)
  for (const c of cands) if (existsSync(c)) return c

  // PATH 兜底：类 Unix 上经常只有 python3 没有 python，Windows 上常是 py。
  const names = process.platform === 'win32' ? ['python', 'py'] : ['python3', 'python']
  for (const n of names) {
    const hit = which(n)
    if (hit) return hit
  }
  return 'python'
}

function runStep(script: string, label: string): Promise<void> {
  return new Promise((resolve, reject) => {
    state.step = label
    pushLog(`$ python scripts/${script}`)
    const p = spawn(pythonBin(), ['-u', path.join('scripts', script)], {
      cwd: ROOT,
      env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
      windowsHide: true,
    })
    // 上游源一旦挂住（连接不返回），不设超时就会把 running 永久钉在 true，
    // 按钮从此锁死、只能重启 dev 服。到点直接 kill，交给 catch 记失败。
    const timer = setTimeout(() => {
      pushLog(`[!] ${script} 超过 ${STEP_TIMEOUT / 1000}s，强制终止`)
      p.kill('SIGKILL')
    }, STEP_TIMEOUT)
    const onData = (b: Buffer): void => {
      b.toString('utf8').split('\n').forEach(pushLog)
    }
    p.stdout?.on('data', onData)
    p.stderr?.on('data', onData)
    p.on('error', (e) => {
      clearTimeout(timer)
      reject(e)
    })
    p.on('close', (code) => {
      clearTimeout(timer)
      if (code === 0) resolve()
      else reject(new Error(`scripts/${script} 退出码 ${code}`))
    })
  })
}

/** 采集完成后把新的交易日带回去，前端据此判断数据是否已换新 */
function readMeta(): void {
  try {
    const j = JSON.parse(readFileSync(path.join(ROOT, 'public', 'data.json'), 'utf8')) as {
      meta?: { trade_date?: string }
    }
    state.tradeDate = j.meta?.trade_date ?? ''
  } catch {
    state.tradeDate = ''
  }
}

async function runAll(): Promise<void> {
  Object.assign(state, {
    running: true,
    step: '准备',
    ok: null,
    error: '',
    startedAt: now(),
    endedAt: '',
    log: [],
  })
  try {
    await runStep('collect.py', '指数 / 成交额 / 海外 / 涨跌停 / 题材')
    await runStep('sectors.py', '板块走势与资金')
    state.ok = true
    state.step = '完成'
  } catch (e) {
    state.ok = false
    state.step = '失败'
    state.error = e instanceof Error ? e.message : String(e)
  } finally {
    state.running = false
    state.endedAt = now()
    readMeta()
  }
}

const snapshot = (): Record<string, unknown> => ({
  running: state.running,
  step: state.step,
  ok: state.ok,
  error: state.error,
  startedAt: state.startedAt,
  endedAt: state.endedAt,
  tradeDate: state.tradeDate,
  log: state.log.slice(-12),
})

function rescanApi(): Plugin {
  const attach = (mid: Connect.Server): void => {
    mid.use((req, res, next) => {
      const url = (req.url ?? '').split('?')[0]
      if (!url.startsWith('/api/rescan')) return next()

      const send = (code: number, body: unknown): void => {
        res.statusCode = code
        res.setHeader('Content-Type', 'application/json; charset=utf-8')
        res.setHeader('Cache-Control', 'no-store')
        res.end(JSON.stringify(body))
      }

      if (url === '/api/rescan/status') return send(200, snapshot())
      if (url === '/api/rescan' && req.method === 'POST') {
        if (state.running) return send(409, { ...snapshot(), error: '已有扫描在进行中' })
        void runAll() // 不 await：立刻返回，让前端轮询进度
        return send(202, snapshot())
      }
      return send(404, { error: 'not found' })
    })
  }

  return {
    name: 'mb-rescan-api',
    configureServer(server) {
      attach(server.middlewares)
    },
    configurePreviewServer(server) {
      attach(server.middlewares)
    },
  }
}

export default defineConfig({
  plugins: [vue(), rescanApi()],
  base: './',
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    open: false,
  },
  preview: {
    port: 4173,
  },
  build: {
    outDir: 'dist',
    assetsDir: 'assets',
    chunkSizeWarningLimit: 1200,
  },
})
