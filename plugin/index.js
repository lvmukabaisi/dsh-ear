/**
 * dsh-ear —— 一只耳朵
 * 把 dsh-ear\prototype 里已经跑通的测量，包成 16 个 Host 工具：
 *   ear_analyze   总入口：抽音轨 → 拆轨 → 并行量 → 听感卡
 *   ear_probe     快速探针：不拆轨、不用 GPU（响度 / 明暗 / 速度 / 调与和声）
 *   ear_listen    听感卡（单独重生成）
 *   ear_split / ear_notes / ear_structure / ear_color / ear_degree / ear_card /
 *   ear_chord / ear_harmony / ear_rhythm / ear_articulation / ear_timbre /
 *   ear_motif / ear_skeleton      （逐个重跑某一项）
 * 只做测量、不做判断；返回摘要 + 产物路径（原始 json/csv 留在 outdir 里）。
 * 走的是本机 python（venv）里已有的 librosa/parselmouth——不装新依赖。
 * ⚠️ 2026-12-22 21:32：乐器只分清「哪一轨在响（人声/鼓/贝斯/其它）」，不做乐器名识别——
 *    AST/AudioSet 的 ear_instruments 已撤（省时省内存）；prototype\30_instruments.py 留作实验记录。
 */
import fs from 'node:fs'
import fsp from 'node:fs/promises'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'

export const name = 'dsh-ear'
export const inject = ['tools']

const TEXT_OUT = {
  schema: { type: 'object', properties: { text: { type: 'string' } }, additionalProperties: false },
  render: (_args, value) => [{ type: 'text', text: String(value?.text ?? '') }],
}

// 2026-12-22 第 38 轮：不再把本机绝对路径写死在 JS 里。
// 默认值：相对 plugin/ 推算（prototype/、plugin-out/ 是它的兄弟目录）+ 环境变量 DSH_EAR_* 覆盖；
// 机器相关路径（python、分离模型）写在 cordis.patch.yml 的 config 里，或给环境变量。
const EAR_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const envOr = (k, dflt) => (process.env[k] && String(process.env[k]).trim() ? String(process.env[k]).trim() : dflt)

const DEFAULTS = {
  python: envOr('DSH_EAR_PYTHON', 'python'),
  prototypeDir: envOr('DSH_EAR_PROTOTYPE', path.join(EAR_DIR, 'prototype')),
  outRoot: envOr('DSH_EAR_OUT', path.join(EAR_DIR, 'plugin-out')),
  numbaCache: envOr('DSH_EAR_NUMBA_CACHE', ''),
  ffmpeg: envOr('DSH_EAR_FFMPEG', 'ffmpeg'),
  timeoutMs: 20 * 60 * 1000,
  maxCardChars: 6000,
  sep: {
    polarformerScript: envOr('DSH_EAR_POLARFORMER_SCRIPT', ''),
    polarformerDir: envOr('DSH_EAR_POLARFORMER_DIR', ''),
    polarformerYaml: envOr('DSH_EAR_POLARFORMER_YAML', ''),
    polarformerCkpt: envOr('DSH_EAR_POLARFORMER_CKPT', ''),
    htdemucsScript: envOr('DSH_EAR_HTDEMUCS_SCRIPT', ''),
    htdemucsDir: envOr('DSH_EAR_HTDEMUCS_DIR', ''),
    htdemucsCfg4: envOr('DSH_EAR_HTDEMUCS_CFG4', 'configs/config_musdb18_htdemucs.yaml'),
    htdemucsCfg6: envOr('DSH_EAR_HTDEMUCS_CFG6', 'configs/config_htdemucs_6stems.yaml'),
    htdemucsCkpt: envOr('DSH_EAR_HTDEMUCS_CKPT', ''),
    htdemucs6Ckpt: envOr('DSH_EAR_HTDEMUCS6_CKPT', ''),
    stringsScript: envOr('DSH_EAR_STRINGS_SCRIPT', ''),
    stringsDir: envOr('DSH_EAR_STRINGS_DIR', ''),
    stringsYaml: envOr('DSH_EAR_STRINGS_YAML', ''),
    stringsCkpt: envOr('DSH_EAR_STRINGS_CKPT', ''),
  },
}

function runCmd(cmd, args, options = {}) {
  return new Promise((resolve) => {
    let p
    try {
      p = spawn(cmd, args, { cwd: options.cwd, env: { ...process.env }, windowsHide: true })
    } catch (e) {
      resolve({ code: -1, out: '', err: String(e?.message ?? e) })
      return
    }
    let out = ''
    let err = ''
    p.stdout.on('data', (d) => { out += d })
    p.stderr.on('data', (d) => { err += d })
    p.on('error', (e) => resolve({ code: -1, out, err: err + '\n' + e.message }))
    p.on('close', (code) => resolve({ code, out, err }))
  })
}

function stamp() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`
}

function runPy(cfg, script, args, options = {}) {
  return new Promise((resolve) => {
    const scriptPath = path.isAbsolute(script) ? script : path.join(cfg.prototypeDir, script)
    const cwd = options.cwd || cfg.prototypeDir
    const env = { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' }
    if (cfg.numbaCache) env.NUMBA_CACHE_DIR = cfg.numbaCache
    let p
    try {
      p = spawn(cfg.python, ['-u', scriptPath, ...args], { cwd, env, windowsHide: true })
    } catch (e) {
      resolve({ code: -1, out: '', err: String(e?.message ?? e) })
      return
    }
    let out = ''
    let err = ''
    p.stdout.setEncoding('utf8')
    p.stdout.on('data', (d) => { out += d })
    p.stderr.setEncoding('utf8')
    p.stderr.on('data', (d) => { err += d })
    const timer = setTimeout(() => { try { p.kill() } catch { /* ignore */ } }, cfg.timeoutMs)
    p.on('error', (e) => { clearTimeout(timer); resolve({ code: -1, out, err: err + '\n' + e.message }) })
    p.on('close', (code) => { clearTimeout(timer); resolve({ code, out, err }) })
  })
}

function readJson(p) {
  try { return JSON.parse(fs.readFileSync(p, 'utf8')) } catch { return null }
}

function parseCsv(text) {
  const lines = String(text || '').trim().split(/\r?\n/)
  if (lines.length < 2) return []
  const head = lines[0].split(',')
  return lines.slice(1).map((l) => {
    const cells = l.split(',')
    const o = {}
    head.forEach((h, i) => { o[h.trim()] = (cells[i] ?? '').trim() })
    return o
  })
}

const num = (v) => { const n = Number(v); return Number.isFinite(n) ? n : null }
const median = (arr) => {
  const a = arr.filter((x) => x !== null).sort((x, y) => x - y)
  if (!a.length) return null
  return a[Math.floor(a.length / 2)]
}

function csvSummaryStems(rows) {
  const skip = new Set(['t0', 't1'])
  const cols = rows.length ? Object.keys(rows[0]).filter((k) => !skip.has(k)) : []
  const meds = {}
  for (const c of cols) meds[c] = median(rows.map((r) => num(r[c])))
  const out = cols.filter((c) => c !== 'mix').map((c) => {
    const m = meds[c]
    return `${c} ${m === null ? '?' : m.toFixed(1)}`
  })
  return { cols, meds, text: out.join(' | ') }
}

function toolError(label, r) {
  const tail = (r.err || r.out || '').trim().split(/\r?\n/).slice(-6).join('\n')
  return `❌ ${label}失败（exit ${r.code}）\n${tail}`.slice(0, 1500)
}

export function apply(ctx, rawConfig) {
  const cfg = { ...DEFAULTS, ...(rawConfig || {}) }

  const getOutdir = (given, prefix) => {
    const d = given && String(given).trim()
      ? path.resolve(String(given))
      : path.join(cfg.outRoot, `${prefix}-${stamp()}`)
    return d
  }

  ctx.effect(() => ctx.tools.register({
    name: 'ear_notes',
    description: '用 dsh-ear 的「耳朵」听一条人声 wav（干声或分离出的人声轨）：提音符表、张力曲线、逐音音高偏移，返回摘要与产物目录。耗时约 1–3 分钟（pyin + Praat）。',
    parameters: {
      type: 'object',
      properties: {
        wav: { type: 'string', description: '人声 wav 的绝对路径（建议用 htdemucs 的人声轨：低频泄漏少）' },
        outdir: { type: 'string', description: '产物目录（可选；默认 outRoot/notes-<时间>）' },
        label: { type: 'string', description: '逐音音高文件名用的标签（可选，默认 song）' },
        tension: { type: 'boolean', description: '是否算张力曲线（默认 true；v1 权重拍脑袋，只作参考）' },
        intonation: { type: 'boolean', description: '是否算逐音音高偏移（Praat，默认 true）' },
      },
      required: ['wav'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const wav = path.resolve(String(args.wav))
      if (!fs.existsSync(wav)) return { text: `找不到 wav：${wav}` }
      const outdir = getOutdir(args.outdir, 'notes')
      const label = String(args.label || 'song').replace(/[^\p{L}\p{N}._-]/gu, '_')
      await fsp.mkdir(outdir, { recursive: true })
      const r1 = await runPy(cfg, '03_notes_v2.py', [wav, outdir])
      if (r1.code !== 0) return { text: toolError('音符', r1) }
      const sum = readJson(path.join(outdir, 'summary_v2.json')) || {}
      const lines = []
      lines.push(`dsh-ear · 人声音符（${path.basename(wav)}）`)
      lines.push(`音符 ${sum.notes ?? '?'}｜中位 ${sum.med_dur ?? '?'}s｜p5 ${sum.p5 ?? '?'}｜p95 ${sum.p95 ?? '?'}｜${sum.min ?? '?'}–${sum.max ?? '?'}`)
      if (args.tension !== false) {
        const r2 = await runPy(cfg, '10_tension_curve.py', [path.join(outdir, 'notes_v2.jsonl'), outdir])
        if (r2.code === 0) {
          const peaks = /top tension peaks: (\[.*\])/.exec(r2.out)
          const mean = /mean tension ([\d.]+)/.exec(r2.out)
          lines.push(`张力 v1：均值 ${mean ? mean[1] : '?'}｜峰 ${peaks ? peaks[1] : '?'}（权重拍脑袋，只当参考）`)
        } else {
          lines.push(`（张力失败 exit ${r2.code}）`)
        }
      }
      if (args.intonation !== false) {
        const r3 = await runPy(cfg, '17_praat_intonation.py', [wav, path.join(outdir, 'notes_v2.jsonl'), outdir, '--label', label])
        if (r3.code === 0) {
          const it = readJson(path.join(outdir, `praat_intonation_${label}.json`))
          const a = it && it.all
          if (a) lines.push(`逐音音高（Praat）：|偏移|中位 ${a.abs_dev_med}c｜>15c ${Math.round(a.frac_gt15 * 100)}%｜>25c ${Math.round(a.frac_gt25 * 100)}%`)
        } else {
          lines.push(`（逐音音高失败 exit ${r3.code}）`)
        }
      }
      lines.push(`产物：${outdir}（notes_v2.jsonl / tension.csv / praat_intonation_${label}.json）`)
      return { text: lines.join('\n') }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_structure',
    description: '看编曲结构：给一个分轨目录（vocals/drums/bass/other[/guitar/piano].wav）和 mix，出每 5 秒各轨 dB 表 + 人声在唱/空段，返回摘要与 CSV 路径。',
    parameters: {
      type: 'object',
      properties: {
        stems: { type: 'string', description: '分轨目录（含 vocals.wav 等）' },
        mix: { type: 'string', description: '混音 wav（可选；省了就没有 mix 列）' },
        outdir: { type: 'string', description: '产物目录（可选）' },
        win: { type: 'number', description: '窗口秒数（默认 5）' },
      },
      required: ['stems'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const stems = path.resolve(String(args.stems))
      if (!fs.existsSync(stems)) return { text: `找不到分轨目录：${stems}` }
      const outdir = getOutdir(args.outdir, 'structure')
      await fsp.mkdir(outdir, { recursive: true })
      const a = ['--dir', stems, '--outdir', outdir, '--win', String(args.win || 5)]
      if (args.mix) a.push('--mix', path.resolve(String(args.mix)))
      const r = await runPy(cfg, '11_structure_probe.py', a)
      if (r.code !== 0) return { text: toolError('结构', r) }
      const csv = fs.readFileSync(path.join(outdir, 'structure.csv'), 'utf8')
      const rows = parseCsv(csv)
      const { meds } = csvSummaryStems(rows)
      let loud = null
      for (const row of rows) {
        const m = num(row.mix)
        if (m !== null && (!loud || m > loud.v)) loud = { v: m, t: row.t0 }
      }
      const voiceLine = (/人声段（在唱）[：:]\s*(.+)/.exec(r.out) || [])[1] || '(没解析到)'
      const lines = []
      lines.push(`dsh-ear · 结构（${path.basename(stems)}）`)
      lines.push(`各轨中位 dB：${Object.entries(meds).filter(([k]) => k !== 'mix' && k !== 't0' && k !== 't1').map(([k, v]) => `${k} ${v === null ? '?' : v.toFixed(1)}`).join(' | ')}`)
      if (loud) lines.push(`最响窗口：${loud.t}s 起（mix ${loud.v.toFixed(1)} dB）`)
      lines.push(`人声段：${voiceLine}`)
      lines.push(`产物：${path.join(outdir, 'structure.csv')}`)
      return { text: lines.join('\n') }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_color',
    description: '「色彩」代理量：给 mix wav（可带 stems 目录）→ 亮度（频谱质心）、高频占比、平坦度、chroma 熵、onset 密度、有响轨数。把「缤纷/亮」翻成可查的数。',
    parameters: {
      type: 'object',
      properties: {
        mix: { type: 'string', description: '混音 wav（或任意要量的 wav）' },
        stems: { type: 'string', description: 'stems 目录（可选，用来数有响轨数）' },
        outdir: { type: 'string', description: '产物目录（可选）' },
        label: { type: 'string', description: '标签（可选，默认 song）' },
      },
      required: ['mix'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const mix = path.resolve(String(args.mix))
      if (!fs.existsSync(mix)) return { text: `找不到 wav：${mix}` }
      const outdir = getOutdir(args.outdir, 'color')
      await fsp.mkdir(outdir, { recursive: true })
      const label = String(args.label || 'song').replace(/[^\p{L}\p{N}._-]/gu, '_')
      const j = path.join(outdir, `color_${label}.json`)
      const a = [mix, j, '--label', label]
      if (args.stems) a.push('--stems-dir', path.resolve(String(args.stems)))
      const r = await runPy(cfg, '18_color_probe.py', a)
      if (r.code !== 0) return { text: toolError('色彩', r) }
      const c = readJson(j)
      if (!c) return { text: '色彩脚本跑完了但没读到 json' }
      const lines = [
        `dsh-ear · 色彩代理量（${path.basename(mix)}）`,
        `质心中位 ${c.centroid_med} Hz｜rolloff85 ${c.rolloff85_med}｜平坦度 ${c.flatness_med}｜ZCR ${c.zcr_med}`,
        `2-4k ${(c.band_2_4k * 100).toFixed(2)}%｜4-8k ${(c.band_4_8k * 100).toFixed(2)}%｜chroma 熵 ${c.chroma_entropy}`,
        `onset ${c.onset_per_s}/s｜BPM ${c.bpm}｜动态 ${c.rms_dyn_db} dB`,
      ]
      if (c.stems_active) lines.push(`有响的轨 ${c.stems_active.length} 条：${c.stems_active.join(', ')}`)
      lines.push(`产物：${j}`)
      return { text: lines.join('\n') }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_card',
    description: '把一份分析目录汇成「时间轴卡片」：要 outdir 里有 notes_v2.jsonl、tension.csv、chords.csv、structure.csv（ear_notes / ear_structure 产物）。',
    parameters: {
      type: 'object',
      properties: {
        outdir: { type: 'string', description: '分析目录（含 notes_v2.jsonl 等）' },
        win: { type: 'number', description: '卡片每行秒数（默认 15）' },
      },
      required: ['outdir'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const outdir = path.resolve(String(args.outdir))
      if (!fs.existsSync(path.join(outdir, 'notes_v2.jsonl'))) return { text: `找不到 notes_v2.jsonl：${outdir}` }
      const r = await runPy(cfg, '15_song_card.py', [outdir, '--win', String(args.win || 15)])
      if (r.code !== 0) return { text: toolError('卡片', r) }
      const cardPath = path.join(outdir, 'card.txt')
      if (!fs.existsSync(cardPath)) return { text: '卡片脚本跑了，但没找到 card.txt' }
      let card = fs.readFileSync(cardPath, 'utf8')
      if (card.length > cfg.maxCardChars) card = card.slice(0, cfg.maxCardChars) + '\n…（截断，完整见 card.txt）'
      return { text: `dsh-ear · 时间轴卡片（${path.basename(outdir)}）\n${card}\n产物：${cardPath}` }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_degree',
    description: '「程度」代理量：给 mix + vocals + 一个含 notes_v2.jsonl/tension.csv 的分析目录 → 动态、人声音量级差、音高摆幅、张力统计（「多不平」，量「小忧伤 vs 纠结」）。',
    parameters: {
      type: 'object',
      properties: {
        mix: { type: 'string', description: '混音 wav' },
        vocals: { type: 'string', description: '人声 wav' },
        outdir: { type: 'string', description: '含 notes_v2.jsonl 与 tension.csv 的分析目录（ear_notes 产出的 outdir）' },
        label: { type: 'string', description: '标签（可选，默认 degree）' },
        color: { type: 'string', description: '可选：色彩 JSON 路径（加亮度波动）' },
      },
      required: ['mix', 'vocals', 'outdir'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const outdir = path.resolve(String(args.outdir))
      const mix = path.resolve(String(args.mix))
      const vocals = path.resolve(String(args.vocals))
      const notes = path.join(outdir, 'notes_v2.jsonl')
      const tension = path.join(outdir, 'tension.csv')
      for (const p of [mix, vocals, notes, tension]) {
        if (!fs.existsSync(p)) return { text: `找不到：${p}` }
      }
      const label = String(args.label || 'degree').replace(/[^\p{L}\p{N}._-]/gu, '_')
      const j = path.join(outdir, `degree_${label}.json`)
      const a = [label, mix, vocals, notes, tension, j]
      if (args.color) a.push('--color-json', path.resolve(String(args.color)))
      const r = await runPy(cfg, '19_degree_probe.py', a)
      if (r.code !== 0) return { text: toolError('程度', r) }
      const d = readJson(j)
      if (!d) return { text: '程度脚本跑完了，但没读到 json' }
      const lines = [
        `dsh-ear · 程度代理量（${path.basename(mix)}）`,
        `mix 动态 ${d.mix_dyn_db} dB｜人声动态 ${d.vocal_dyn_db} dB｜音符音量差 ${d.note_rms_dyn_db} dB｜人声音高摆幅 ${d.vocal_pitch_span_st} 半音｜音符中位 ${d.note_med_dur}s`,
        `张力：均 ${d.tension_mean}｜p90 ${d.tension_p90}｜max ${d.tension_max}｜std ${d.tension_std}｜>0.3 占 ${Math.round((d['tension_gt_0.3'] || 0) * 100)}%`,
      ]
      if (d.centroid_std_over_med !== undefined) lines.push(`亮度波动 ${d.centroid_std_over_med}｜平坦度 ${d.flatness_med}`)
      lines.push(`产物：${j}`)
      return { text: lines.join('\n') }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_chord',
    description: '和弦/调性探针（粗）：给一个 wav → chroma → 24 个三和弦模板 → 2 秒一窗的和弦时间轴 + 调性猜测（Krumhansl）。模板粗（不管转位/七和弦），别当精确和声分析；调性优先在 other 轨做。',
    parameters: {
      type: 'object',
      properties: {
        wav: { type: 'string', description: '混音 wav（或任意 wav）' },
        outdir: { type: 'string', description: '产物目录（可选；默认 outRoot/chord-<时间>）' },
        win: { type: 'number', description: '窗口秒数（默认 2）' },
      },
      required: ['wav'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const wav = path.resolve(String(args.wav))
      if (!fs.existsSync(wav)) return { text: `找不到 wav：${wav}` }
      const outdir = getOutdir(args.outdir, 'chord')
      await fsp.mkdir(outdir, { recursive: true })
      const r = await runPy(cfg, '12_chord_probe.py', [wav, outdir, '--win', String(args.win || 2)])
      if (r.code !== 0) return { text: toolError('和弦', r) }
      const csvPath = path.join(outdir, 'chords.csv')
      const keyLine = ((/key guess: (.+)/.exec(r.out) || [])[1] || '').trim()
      let rows = []
      try { rows = parseCsv(fs.readFileSync(csvPath, 'utf8')) } catch { /* noop */ }
      const dur = {}
      for (const row of rows) {
        const a = Number(row.t0)
        const b = Number(row.t1)
        const d = Number.isFinite(b - a) && b > a ? b - a : 0
        dur[row.chord] = (dur[row.chord] || 0) + d
      }
      const top = Object.entries(dur).sort((x, y) => y[1] - x[1]).slice(0, 6)
        .map(([k, v]) => `${k} ${v.toFixed(0)}s`).join(' | ')
      const lines = [
        `dsh-ear · 和弦/调性（粗）（${path.basename(wav)}）`,
        `调性猜测：${keyLine || '(没解析到)'}`,
        `出现最多：${top || '(没读到)'}（共 ${rows.length} 窗）`,
        `产物：${csvPath}`,
      ]
      return { text: lines.join('\n') }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_timbre',
    description: '音色轨迹：给人声 wav，按窗（默认 10s）量质心/平坦度/H1–H2/tilt/HNR/响度——看「音色在时间上怎么变」（越来越实？越来越亮？）。',
    parameters: {
      type: 'object',
      properties: {
        wav: { type: 'string', description: '人声 wav（建议 htdemucs 人声轨）' },
        outdir: { type: 'string', description: '产物目录（可选）' },
        win: { type: 'number', description: '窗口秒数（默认 10）' },
        label: { type: 'string', description: '标签（可选，默认 song）' },
      },
      required: ['wav'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const wav = path.resolve(String(args.wav))
      if (!fs.existsSync(wav)) return { text: `找不到 wav：${wav}` }
      const outdir = getOutdir(args.outdir, 'timbre')
      await fsp.mkdir(outdir, { recursive: true })
      const label = String(args.label || 'song').replace(/[^\p{L}\p{N}._-]/gu, '_')
      const r = await runPy(cfg, '20_timbre_track.py', [wav, outdir, '--win', String(args.win || 10), '--label', label])
      if (r.code !== 0) return { text: toolError('音色轨迹', r) }
      const rows = readJson(path.join(outdir, `timbre_track_${label}.json`)) || []
      if (!rows.length) return { text: '音色轨迹跑完了但没读到 json' }
      const mean = (a) => {
        const v = a.filter((x) => typeof x === 'number' && Number.isFinite(x))
        return v.length ? v.reduce((s, x) => s + x, 0) / v.length : null
      }
      const k = Math.max(1, Math.floor(rows.length / 3))
      const first = rows.slice(0, k)
      const last = rows.slice(-k)
      const f = (v) => (v === null ? '?' : (Math.round(v * 100) / 100))
      const line = (key) => `${key} ${f(mean(first.map((x) => x[key])))} → ${f(mean(last.map((x) => x[key])))}`
      const lines = [
        `dsh-ear · 音色轨迹（${path.basename(wav)}，${rows.length} 窗 × ${args.win || 10}s）`,
        `前 1/3 → 后 1/3：${line('rms_db')}｜${line('h1h2')}｜${line('tilt')}｜${line('centroid')}｜${line('hnr')}`,
      ]
      const loud = rows.reduce((best, x) => (best === null || (x.centroid !== null && x.centroid > best.centroid) ? x : best), null)
      if (loud) lines.push(`最亮的窗：${loud.t0}s（centroid ${loud.centroid}）`)
      lines.push(`产物：${path.join(outdir, `timbre_track_${label}.csv`)}`)
      return { text: lines.join('\n') }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_motif',
    description: '主题/动机重复：给 notes_v2.jsonl，找重复出现的音程动机（平移不变，n 个音的串）——验「主题贯穿」。',
    parameters: {
      type: 'object',
      properties: {
        notes: { type: 'string', description: 'notes_v2.jsonl 路径（ear_notes 产物）' },
        n: { type: 'number', description: '动机含几个音（默认 4）' },
        top: { type: 'number', description: '列前几个（默认 10）' },
      },
      required: ['notes'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const notes = path.resolve(String(args.notes))
      if (!fs.existsSync(notes)) return { text: `找不到 notes_v2.jsonl：${notes}` }
      const r = await runPy(cfg, '21_motif_repeat.py', [notes, '--n', String(args.n || 4), '--top', String(args.top || 10)])
      if (r.code !== 0) return { text: toolError('动机重复', r) }
      let out = (r.out || '').trim()
      if (out.length > 4000) out = out.slice(0, 4000) + '\n…（截断）'
      return { text: `dsh-ear · 主题/动机重复\n${out}` }
    },
  }))

  // ---- 2026-12-22 19:35：拆轨提速（默认只跑 htdemucs6s，别的按需）+ 乐器提示 + 全量分析 ----

  const sepMissing = (keys) => keys.filter((k) => !cfg.sep[k])

  ctx.effect(() => ctx.tools.register({
    name: 'ear_split',
    description: '拆轨（GPU，串行；一次只能跑一个模型）：默认 htdemucs6s → vocals/drums/bass/other/piano/guitar（124s 歌约 65s）。strings=true 再出弦乐轨（bowed strings，+约 60s）；polar=true 才跑 PolarFormer（人声 AB 用）；four=true 才跑 htdemucs 4 轨；six=false 改跑 4 轨。⚠️ 8GB 显存不能同时跑两个模型（实测顶满显存+内存、还慢 3 倍）。',
    parameters: {
      type: 'object',
      properties: {
        wav: { type: 'string', description: '要拆的 wav（建议立体声）' },
        name: { type: 'string', description: '输出名（默认取文件名）' },
        six: { type: 'boolean', description: '是否跑 htdemucs_6s（默认 true；false 则改跑 4 轨）' },
        strings: { type: 'boolean', description: '是否跑 bowed strings 弦乐轨（默认 false，+1 分钟）' },
        polar: { type: 'boolean', description: '是否跑 PolarFormer 人声（对比用，默认 false）' },
        four: { type: 'boolean', description: '是否另外跑 htdemucs 4 轨（默认 false）' },
      },
      required: ['wav'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const wav = path.resolve(String(args.wav))
      if (!fs.existsSync(wav)) return { text: `找不到 wav：${wav}` }
      const base = String(args.name || path.basename(wav, path.extname(wav))).replace(/[^\p{L}\p{N}._-]/gu, '_')
      const sep = cfg.sep
      const outRoot = path.join(cfg.outRoot || path.dirname(wav), 'split')
      const inDir = path.join(outRoot, 'in_' + base)
      const want6 = args.six !== false
      const want4 = args.four === true || !want6
      const wantPolar = args.polar === true
      const wantStrings = args.strings === true
      await fsp.rm(inDir, { recursive: true, force: true })
      await fsp.mkdir(inDir, { recursive: true })
      await fsp.copyFile(wav, path.join(inDir, base + '.wav'))

      const lines = [`dsh-ear · 拆轨（${base}）`]
      const times = []
      if (want6) {
        const miss = sepMissing(['htdemucsScript', 'htdemucsDir', 'htdemucsCfg6', 'htdemucs6Ckpt'])
        if (miss.length) return { text: `ear_split 没配好：config.sep 缺 ${miss.join('、')}` }
        const t = Date.now()
        const r = await runPy(cfg, sep.htdemucsScript,
          ['--model_type', 'htdemucs', '--config_path', sep.htdemucsCfg6,
            '--start_check_point', sep.htdemucs6Ckpt, '--input_folder', inDir,
            '--store_dir', path.join(outRoot, 'htdemucs6s'), '--device_ids', '0'],
          { cwd: sep.htdemucsDir })
        const stem6 = path.join(outRoot, 'htdemucs6s', base)
        if (r.code !== 0 || !fs.existsSync(path.join(stem6, 'vocals.wav'))) return { text: toolError('htdemucs 6 轨', r) }
        const sec = ((Date.now() - t) / 1000).toFixed(0)
        times.push(`htdemucs6s ${sec}s`)
        lines.push(`htdemucs 6 轨（${sec}s）：${stem6}（vocals/drums/bass/other/piano/guitar）`)
      }
      if (want4) {
        const miss = sepMissing(['htdemucsScript', 'htdemucsDir', 'htdemucsCfg4', 'htdemucsCkpt'])
        if (miss.length) return { text: `ear_split 没配好：config.sep 缺 ${miss.join('、')}` }
        const t = Date.now()
        const r = await runPy(cfg, sep.htdemucsScript,
          ['--model_type', 'htdemucs', '--config_path', sep.htdemucsCfg4,
            '--start_check_point', sep.htdemucsCkpt, '--input_folder', inDir,
            '--store_dir', path.join(outRoot, 'htdemucs4'), '--device_ids', '0'],
          { cwd: sep.htdemucsDir })
        const stem4 = path.join(outRoot, 'htdemucs4', base)
        if (r.code !== 0 || !fs.existsSync(path.join(stem4, 'vocals.wav'))) return { text: toolError('htdemucs 4 轨', r) }
        const sec = ((Date.now() - t) / 1000).toFixed(0)
        times.push(`htdemucs4 ${sec}s`)
        lines.push(`htdemucs 4 轨（${sec}s）：${stem4}（vocals/drums/bass/other）`)
      }
      if (wantPolar) {
        const miss = sepMissing(['polarformerScript', 'polarformerDir', 'polarformerYaml', 'polarformerCkpt'])
        if (miss.length) lines.push(`（没跑 PolarFormer：config.sep 缺 ${miss.join('、')}）`)
        else {
          const t = Date.now()
          const r = await runPy(cfg, sep.polarformerScript,
            ['--model_type', 'bs_roformer', '--config_path', sep.polarformerYaml,
              '--start_check_point', sep.polarformerCkpt, '--input_folder', inDir,
              '--store_dir', path.join(outRoot, 'polarformer'), '--device_ids', '0'],
            { cwd: sep.polarformerDir })
          const vocalP = path.join(outRoot, 'polarformer', base, 'vocals.wav')
          if (r.code !== 0 || !fs.existsSync(vocalP)) return { text: toolError('PolarFormer', r) }
          const sec = ((Date.now() - t) / 1000).toFixed(0)
          times.push(`PolarFormer ${sec}s`)
          lines.push(`PolarFormer 人声（${sec}s）：${vocalP}`)
        }
      }
      if (wantStrings) {
        const miss = sepMissing(['stringsScript', 'stringsDir', 'stringsYaml', 'stringsCkpt'])
        if (miss.length) lines.push(`（没跑弦乐：config.sep 缺 ${miss.join('、')}）`)
        else {
          const t = Date.now()
          const r = await runPy(cfg, sep.stringsScript,
            ['--model_type', 'bs_roformer', '--config_path', sep.stringsYaml,
              '--start_check_point', sep.stringsCkpt, '--input_folder', inDir,
              '--store_dir', path.join(outRoot, 'bowedstrings'), '--device_ids', '0'],
            { cwd: sep.stringsDir })
          const stringsP = path.join(outRoot, 'bowedstrings', base, 'strings.wav')
          if (r.code !== 0 || !fs.existsSync(stringsP)) return { text: toolError('bowed strings 弦乐', r) }
          const sec = ((Date.now() - t) / 1000).toFixed(0)
          times.push(`strings ${sec}s`)
          lines.push(`弦乐轨（${sec}s）：${stringsP}`)
        }
      }
      lines.push('提示：音符/张力用 htdemucs6s 人声轨（polarformer 有低频泄漏）；要弦乐层得 strings=true。')
      lines.push(`总用时：${times.join('，') || '—'}（串行）`)
      return { text: lines.join('\n') }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_analyze',
    description: '一站到底：给一首歌/一段视频 → 音频不是 wav 先用 ffmpeg 抽（视频直接抽音轨）→ 串行拆轨（htdemucs6s）→ 弦乐闸门（3 段 8 秒试听，判有弦乐才跑 strings）→ 并行量全部分析（音符/张力/逐音音高/结构/色彩/程度/和声/节奏/句法/articulation/音色轨迹/动机/卡片）→ 听感卡（前三层：初听/骨架/过程 + 关键点 + 怎么读）→ 返回读稿与产物目录。2 分钟歌总墙钟约 2.4–2.6 分钟（不跑弦乐 ≈1.5 分钟；不含模型首次下载）。乐器只分「哪一轨在响」（人声/鼓/贝斯/铺底/钢琴/吉他/弦乐），不做乐器名识别。',
    parameters: {
      type: 'object',
      properties: {
        wav: { type: 'string', description: '音频或视频文件路径（wav/mp3/m4a/mp4/mkv…）' },
        name: { type: 'string', description: '输出名（默认取文件名，只留字母数字汉字 . _ -）' },
        outdir: { type: 'string', description: '产物目录（可选；给已有分轨的目录会复用分轨、只重跑量）' },
        strings: { type: 'boolean', description: '弦乐轨：默认先闸门（3 段 8 秒试听，判有没有弦乐再决定跑不跑）；true=不闸直接跑全曲；false=不跑' },
        jobs: { type: 'number', description: '并行分析路数（默认 6）' },
      },
      required: ['wav'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const src = path.resolve(String(args.wav))
      if (!fs.existsSync(src)) return { text: `找不到文件：${src}` }
      const base = String(args.name || path.basename(src, path.extname(src))).replace(/[^\p{L}\p{N}._-]/gu, '_') || 'song'
      const outdir = getOutdir(args.outdir, base)
      await fsp.mkdir(outdir, { recursive: true })
      const sep = cfg.sep
      const notes = []

      // 1) 不是 wav → ffmpeg 抽音轨（视频直接抽）
      let wav = src
      if (path.extname(src).toLowerCase() !== '.wav') {
        wav = path.join(outdir, base + '.audio.wav')
        if (!fs.existsSync(wav)) {
          const r = await runCmd(cfg.ffmpeg, ['-y', '-i', src, '-vn', '-ac', '2', '-ar', '44100', wav])
          if (r.code !== 0 || !fs.existsSync(wav)) return { text: `ffmpeg 抽音轨失败（exit ${r.code}）\n${String(r.err || '').slice(-600)}` }
          notes.push('ffmpeg 抽音轨 ✓')
        }
      }

      // 2) 分轨（串行；已有就复用）
      const stemsRoot = path.join(outdir, 'stems')
      const stemDir = path.join(stemsRoot, 'htdemucs6s', base)
      const inDir = path.join(stemsRoot, 'in_' + base)
      if (!fs.existsSync(path.join(stemDir, 'vocals.wav'))) {
        const miss = sepMissing(['htdemucsScript', 'htdemucsDir', 'htdemucsCfg6', 'htdemucs6Ckpt'])
        if (miss.length) return { text: `ear_analyze 没配好：config.sep 缺 ${miss.join('、')}` }
        await fsp.rm(inDir, { recursive: true, force: true })
        await fsp.mkdir(inDir, { recursive: true })
        await fsp.copyFile(wav, path.join(inDir, base + '.wav'))
        const t = Date.now()
        const r = await runPy(cfg, sep.htdemucsScript,
          ['--model_type', 'htdemucs', '--config_path', sep.htdemucsCfg6,
            '--start_check_point', sep.htdemucs6Ckpt, '--input_folder', inDir,
            '--store_dir', path.join(stemsRoot, 'htdemucs6s'), '--device_ids', '0'],
          { cwd: sep.htdemucsDir })
        if (r.code !== 0 || !fs.existsSync(path.join(stemDir, 'vocals.wav'))) return { text: toolError('htdemucs 6 轨', r) }
        notes.push(`htdemucs6s ${((Date.now() - t) / 1000).toFixed(0)}s`)
      } else notes.push('分轨复用已有')

      // 3) 弦乐轨（串行，一次一个 GPU 模型）；默认先跑闸门（3 段 8 秒），strings=true 直接跑
      let stringsWav = ''
      if (args.strings !== false) {
        const sdir = path.join(stemsRoot, 'bowedstrings', base)
        const sp = path.join(sdir, 'strings.wav')
        if (fs.existsSync(sp)) {
          stringsWav = sp
        } else {
          const miss = sepMissing(['stringsScript', 'stringsDir', 'stringsYaml', 'stringsCkpt'])
          if (miss.length) notes.push(`弦乐跳过（config.sep 缺 ${miss.join('、')}）`)
          else {
            let runStrings = true
            if (args.strings !== true) {
              const g = await runPy(cfg, '37_strings_gate.py',
                [wav, '--workdir', path.join(outdir, '_gate'), '--script', sep.stringsScript,
                  '--cwd', sep.stringsDir, '--yaml', sep.stringsYaml, '--ckpt', sep.stringsCkpt])
              const line = /GATE:\s*(run|skip)[^\n]*/i.exec(g.out || '')
              if (line) {
                notes.push(`弦乐闸 ${line[0].replace(/^GATE:\s*/i, '').trim()}`)
                runStrings = line[1].toLowerCase() === 'run'
              } else notes.push('弦乐闸没回话（保守跑全曲）')
            }
            if (runStrings) {
              if (!fs.existsSync(inDir)) {
                await fsp.mkdir(inDir, { recursive: true })
                await fsp.copyFile(wav, path.join(inDir, base + '.wav'))
              }
              const t = Date.now()
              const r = await runPy(cfg, sep.stringsScript,
                ['--model_type', 'bs_roformer', '--config_path', sep.stringsYaml,
                  '--start_check_point', sep.stringsCkpt, '--input_folder', inDir,
                  '--store_dir', path.join(stemsRoot, 'bowedstrings'), '--device_ids', '0'],
                { cwd: sep.stringsDir })
              if (r.code === 0 && fs.existsSync(sp)) {
                stringsWav = sp
                notes.push(`strings ${((Date.now() - t) / 1000).toFixed(0)}s`)
              } else notes.push('弦乐轨失败（继续）')
            }
          }
        }
      }

      // 4) 并行全量分析
      const a = [wav, stemDir, outdir, '--label', base, '--jobs', String(args.jobs || 6)]
      if (stringsWav) a.push('--strings', stringsWav)
      const t = Date.now()
      const r = await runPy(cfg, '31_analyze_all.py', a)
      const sumPath = path.join(outdir, 'analyze_summary.txt')
      let summary = fs.existsSync(sumPath) ? fs.readFileSync(sumPath, 'utf8') : (r.out || '')
      if (r.code !== 0) {
        return { text: `dsh-ear · 全量分析有失败（exit ${r.code}，${((Date.now() - t) / 1000).toFixed(0)}s）\n${summary || toolError('全量分析', r)}`.slice(0, 9000) }
      }
      // 5) 听感卡（31 末尾已生成；附在末尾）
      const cardPath = path.join(outdir, '听感卡.txt')
      const card = fs.existsSync(cardPath) ? fs.readFileSync(cardPath, 'utf8') : ''
      const head = `dsh-ear · 全量分析完成（${base}；拆轨：${notes.join('，')}；量：${((Date.now() - t) / 1000).toFixed(0)}s）`
      let out = head + '\n' + summary + (card ? '\n\n' + card : '')
      if (out.length > 14000) out = out.slice(0, 14000) + '\n…（截断）'
      return { text: out }
    },
  }))

  // ---- 2026-12-22 21:05 定：听感卡（前三层 + 关键点 + 怎么读 + 留给你；不出结论） ----
  ctx.effect(() => ctx.tools.register({
    name: 'ear_listen',
    description: '听感卡：吃一个分析目录（outdir）→ 前三层（初听 / 骨架 / 过程）+ 关键点 + 怎么读 + 【留给你】。只写量出来的和常见参照，不出结论（命名、意义、记忆留给读卡的人）。ear_analyze 末尾会自动附卡；这个是单独重生成。',
    parameters: {
      type: 'object',
      properties: {
        outdir: { type: 'string', description: '分析目录（有 structure.csv / notes_v2.jsonl / chords.csv 等）' },
        label: { type: 'string', description: '标签（可选；默认从 outdir 里认）' },
        stems: { type: 'string', description: '分轨目录（可选；给的话量鼓骨架）' },
      },
      required: ['outdir'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const outdir = path.resolve(String(args.outdir))
      if (!fs.existsSync(outdir)) return { text: `找不到目录：${outdir}` }
      const a = [outdir]
      if (args.label) a.push('--label', String(args.label).replace(/[^\p{L}\p{N}._-]/gu, '_'))
      if (args.stems) a.push('--stems', path.resolve(String(args.stems)))
      const r = await runPy(cfg, '36_listen_card.py', a)
      if (r.code !== 0) return { text: toolError('听感卡', r) }
      const p = path.join(outdir, '听感卡.txt')
      let out = fs.existsSync(p) ? fs.readFileSync(p, 'utf8') : (r.out || '')
      if (out.length > 6000) out = out.slice(0, 6000) + '\n…（截断）'
      return { text: out }
    },
  }))

  // ---- 2026-12-23 取长补短：快速探针（不拆轨、不用 GPU）----
  ctx.effect(() => ctx.tools.register({
    name: 'ear_probe',
    description: '快速探针（不拆轨、不用 GPU，约 20–30 秒）：只看响度（EBU R128）/ 明暗 / 起音密度 / BPM（单估计器）/ 调性与和声框架。没有「谁在响 / 音符 / 旋律 / 句法 / 鼓骨架 / 听感卡」——要全套用 ear_analyze（2.4–2.7 分钟）。',
    parameters: {
      type: 'object',
      properties: {
        wav: { type: 'string', description: '音频或视频文件（非 wav 先 ffmpeg 抽音轨）' },
        name: { type: 'string', description: '输出名（默认取文件名）' },
        outdir: { type: 'string', description: '产物目录（可选）' },
      },
      required: ['wav'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const src = path.resolve(String(args.wav))
      if (!fs.existsSync(src)) return { text: `找不到文件：${src}` }
      const base = String(args.name || path.basename(src, path.extname(src))).replace(/[^\p{L}\p{N}._-]/gu, '_') || 'song'
      const outdir = getOutdir(args.outdir, base)
      await fsp.mkdir(outdir, { recursive: true })
      let wav = src
      if (path.extname(src).toLowerCase() !== '.wav') {
        wav = path.join(outdir, base + '.audio.wav')
        if (!fs.existsSync(wav)) {
          const r = await runCmd(cfg.ffmpeg, ['-y', '-i', src, '-vn', '-ac', '2', '-ar', '44100', wav])
          if (r.code !== 0 || !fs.existsSync(wav)) return { text: `ffmpeg 抽音轨失败（exit ${r.code}）\n${String(r.err || '').slice(-600)}` }
        }
      }
      const t = Date.now()
      const r = await runPy(cfg, '39_quick_probe.py', [wav, outdir, '--label', base, '--ffmpeg', String(cfg.ffmpeg || 'ffmpeg')])
      if (r.code !== 0) return { text: toolError('快速探针', r) }
      const p = path.join(outdir, `quick_${base}.txt`)
      let out = fs.existsSync(p) ? fs.readFileSync(p, 'utf8') : (r.out || '')
      if (out.length > 8000) out = out.slice(0, 8000) + '\n…（截断）'
      return { text: `dsh-ear · 快速探针完成（${base}；${((Date.now() - t) / 1000).toFixed(0)}s）\n` + out }
    },
  }))

  // ---- 2026-12-22 第 43 轮：写歌视角的三把尺（和声框架 / 跳音连音 / 节奏动机） ----

  ctx.effect(() => ctx.tools.register({
    name: 'ear_harmony',
    description: '和声框架：吃 chords.csv（ear_chord 产物）→ 调性（Krumhansl） + 级数进行 + 和声节奏 + 30s 段 + 出现最多的 4 连 + 终止式（V→I）。',
    parameters: {
      type: 'object',
      properties: {
        chords: { type: 'string', description: 'chords.csv 路径（ear_chord 一样每 2 秒一个和弦）' },
        key: { type: 'string', description: '可选：指定调（如 "D# major" / "A minor"）；不给就自己估' },
        label: { type: 'string', description: '标签（可选，默认 song）' },
        outdir: { type: 'string', description: '产物目录（可选；给的话写 harmony_frame_<label>.json）' },
        block: { type: 'number', description: '段落块秒数（默认 30）' },
      },
      required: ['chords'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const chords = path.resolve(String(args.chords))
      if (!fs.existsSync(chords)) return { text: `找不到 chords.csv：${chords}` }
      const label = String(args.label || 'song').replace(/[^\p{L}\p{N}._-]/gu, '_')
      const a = [chords, '--label', label, '--block', String(args.block || 30)]
      if (args.key) a.push('--key', String(args.key))
      if (args.outdir) a.push('--outdir', path.resolve(String(args.outdir)))
      const r = await runPy(cfg, '25_harmony_frame.py', a)
      if (r.code !== 0) return { text: toolError('和声框架', r) }
      let out = (r.out || '').trim()
      if (out.length > 3500) out = out.slice(0, 3500) + '\n…（截断）'
      return { text: out }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_articulation',
    description: '跳音/连音：给一条声部轨（钢琴/唢呐/人声）→ duty、on-run 中位、gap 中位、staccato 指数（gap/on-run）。',
    parameters: {
      type: 'object',
      properties: {
        wav: { type: 'string', description: '一条声部轨（钢琴/唢呐/人声…）' },
        label: { type: 'string', description: '标签（可选）' },
        rel: { type: 'number', description: '阈值 = 95 分位 − rel dB（默认 25）' },
      },
      required: ['wav'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const wav = path.resolve(String(args.wav))
      if (!fs.existsSync(wav)) return { text: `找不到 wav：${wav}` }
      const a = [wav]
      if (args.label) a.push('--label', String(args.label))
      if (args.rel) a.push('--rel', String(args.rel))
      const r = await runPy(cfg, '26_articulation.py', a)
      if (r.code !== 0) return { text: toolError('articulation', r) }
      return { text: `dsh-ear · 跳音/连音\n${(r.out || '').trim()}` }
    },
  }))

  ctx.effect(() => ctx.tools.register({
    name: 'ear_rhythm',
    description: '节奏动机：给鼓轨 → 起音间隔（IOI）音型（3 个 IOI 一串，1/4 拍一格）→ 出现最多的节奏细胞与覆盖。',
    parameters: {
      type: 'object',
      properties: {
        drums: { type: 'string', description: '鼓轨 wav（htdemucs drums.wav）' },
        label: { type: 'string', description: '标签（可选）' },
        outdir: { type: 'string', description: '产物目录（可选）' },
        n: { type: 'number', description: '几个 IOI 一串（默认 3）' },
      },
      required: ['drums'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const drums = path.resolve(String(args.drums))
      if (!fs.existsSync(drums)) return { text: `找不到鼓轨：${drums}` }
      const label = String(args.label || 'song').replace(/[^\p{L}\p{N}._-]/gu, '_')
      const a = [drums, '--label', label, '--n', String(args.n || 3)]
      if (args.outdir) a.push('--outdir', path.resolve(String(args.outdir)))
      const r = await runPy(cfg, '27_rhythm_motif.py', a)
      if (r.code !== 0) return { text: toolError('节奏动机', r) }
      let out = (r.out || '').trim()
      if (out.length > 3000) out = out.slice(0, 3000) + '\n…（截断）'
      return { text: out }
    },
  }))

  // ---- 第 50 轮（goal）：骨架卡——把五把尺拼成一张卡（读法-02 / 骨架卡-01） ----

  ctx.effect(() => ctx.tools.register({
    name: 'ear_skeleton',
    description: '骨架卡：给一个分析目录（chords.csv / notes_v2.jsonl / structure.csv）+ 可选 stems/lead/drums/color → 一条命令跑「和声框架 / 句法 / articulation / 节奏动机 / 织体」并拼成一张卡。',
    parameters: {
      type: 'object',
      properties: {
        outdir: { type: 'string', description: '分析目录（含 chords.csv / notes_v2.jsonl / structure.csv 的）' },
        stems: { type: 'string', description: '分轨目录（可选；用来推 lead/drums）' },
        lead: { type: 'string', description: '主奏/人声轨 wav（articulation；可选，默认 stems 里的 vocals/piano/drums）' },
        drums: { type: 'string', description: '鼓/节奏轨 wav（节奏动机；可选，默认 stems/drums.wav）' },
        color: { type: 'string', description: 'color json 路径（可选）' },
      },
      required: ['outdir'],
      additionalProperties: false,
    },
    output: TEXT_OUT,
    execute: async (args) => {
      const outdir = path.resolve(String(args.outdir))
      const stems = args.stems ? path.resolve(String(args.stems)) : ''
      const lines = [`dsh-ear · 骨架卡（${path.basename(outdir)}）`]

      // ① 和声框架
      const chords = path.join(outdir, 'chords.csv')
      if (fs.existsSync(chords)) {
        const r = await runPy(cfg, '25_harmony_frame.py', [chords, '--label', 'skeleton'])
        if (r.code === 0) {
          const L = r.out.split(/\r?\n/)
          const keyL = (L.find((s) => s.includes('调性')) || '').replace(/^.*?:\s*/, '').replace(/^调性\s*/, '')
          const rhL = (L.find((s) => s.includes('和声节奏')) || '').replace(/^.*?；/, '')
          const iTop = L.findIndex((s) => s.includes('出现最多的'))
          const top = iTop >= 0 ? L.slice(iTop + 1, iTop + 4).map((s) => s.trim()).join(' / ') : ''
          const cadL = (L.find((s) => /V→[Ii]/.test(s)) || '').trim()
          lines.push(`【和声框架】调性 ${keyL}｜${rhL}`)
          if (top) lines.push(`  套路：${top}`)
          if (cadL) lines.push(`  ${cadL}`)
        } else lines.push('（和声框架失败）')
      } else lines.push('【和声框架】没有 chords.csv（先跑 ear_chord）')

      // ② 句法
      const notes = path.join(outdir, 'notes_v2.jsonl')
      if (fs.existsSync(notes)) {
        const r = await runPy(cfg, '29_phrase_probe.py', [notes, '--label', 'skeleton'])
        if (r.code === 0) {
          const L = r.out.split(/\r?\n/).filter((s) => /句数|句长|气口/.test(s)).map((s) => s.trim())
          lines.push(`【句法】${L.join(' ｜ ')}`)
        }
      } else lines.push('【句法】没有 notes_v2.jsonl（先跑 ear_notes）')

      // ④ articulation
      let lead = args.lead ? path.resolve(String(args.lead)) : ''
      if (!lead && stems) {
        for (const f of ['vocals', 'piano', 'other', 'guitar']) {
          const p = path.join(stems, f + '.wav')
          if (fs.existsSync(p)) { lead = p; break }
        }
      }
      if (lead && fs.existsSync(lead)) {
        const r = await runPy(cfg, '26_articulation.py', [lead, '--label', 'skeleton'])
        if (r.code === 0) {
          const L = r.out.split(/\r?\n/).find((s) => s.includes('duty')) || ''
          lines.push(`【articulation】${path.basename(lead)}｜${L.trim()}`)
        }
      } else lines.push('【articulation】（没给 lead / stems）')

      // ③ 节奏动机
      let drums = args.drums ? path.resolve(String(args.drums)) : ''
      if (!drums && stems) {
        const p = path.join(stems, 'drums.wav')
        if (fs.existsSync(p)) drums = p
      }
      if (drums && fs.existsSync(drums)) {
        const r = await runPy(cfg, '27_rhythm_motif.py', [drums, '--label', 'skeleton'])
        if (r.code === 0) {
          const L = r.out.split(/\r?\n/).filter((s) => s.trim())
          lines.push(`【节奏动机】${(L[1] || '').trim()}`)
          lines.push(`  ${L.slice(2, 5).map((s) => s.trim()).join(' / ')}`)
          const cov = L.find((s) => s.includes('覆盖'))
          if (cov) lines.push(`  ${cov.trim()}`)
        }
      } else lines.push('【节奏动机】（没有 drums 轨）')

      // ⑤ 织体
      const st = path.join(outdir, 'structure.csv')
      if (fs.existsSync(st)) {
        const rows = parseCsv(fs.readFileSync(st, 'utf8'))
        if (rows.length) {
          const cols = Object.keys(rows[0]).filter((k) => k !== 't0' && k !== 't1')
          const meds = cols.map((c) => [c, median(rows.map((r) => num(r[c])))])
          const sorted = meds.filter(([, v]) => v !== null && v > -60).sort((a, b) => b[1] - a[1])
          let loud = null
          for (const row of rows) {
            const m = num(row.mix)
            if (m !== null && (!loud || m > loud.v)) loud = { v: m, t: row.t0 }
          }
          lines.push(`【织体】${sorted.slice(0, 4).map(([c, v]) => `${c} ${v.toFixed(1)}`).join(' ｜ ')}` + (loud ? `｜最响 ${loud.t}s（mix ${loud.v.toFixed(1)}）` : ''))
        }
      }
      if (args.color && fs.existsSync(path.resolve(String(args.color)))) {
        const c = readJson(path.resolve(String(args.color))) || {}
        lines.push(`【色彩】质心 ${c.centroid_med}｜平坦度 ${c.flatness_med}｜动态 ${c.rms_dyn_db}｜chroma 熵 ${c.chroma_entropy}`)
      }
      return { text: lines.join('\n') }
    },
  }))
}
