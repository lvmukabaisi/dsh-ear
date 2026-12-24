// dsh-ear 自测：模拟 Host 的 ctx，把工具的真 execute 各跑一遍。
// 路径从本文件位置推算（不写死本机路径）；数据（新歌/、plugin-out/）不在仓库里——clone 后要自己准备。
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { apply } from './index.js'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const EAR = path.resolve(HERE, '..')                       // dsh-ear/
const DSH = path.resolve(EAR, '..')                        // 插件根（…\_声音实验 就在这下面）
const PY = path.join(DSH, '_声音实验', 'voxcpm', '.venv', 'Scripts', 'python.exe')
const NEW = path.join(EAR, '新歌')
const OUT = path.join(EAR, 'plugin-out')
const CLIP = path.join(OUT, 'test_clip.wav')

const tools = new Map()
const ctx = {
  effect: (fn) => fn(),
  tools: { register: (t) => { tools.set(t.name, t); return () => {} } },
}
const SEP = path.join(DSH, '_声音实验', 'sep', 'Music-Source-Separation-Training-main')
const MODELS = path.join(DSH, '_声音实验', 'sep', 'models')
apply(ctx, {
  python: PY,
  prototypeDir: path.join(EAR, 'prototype'),
  outRoot: OUT,
  numbaCache: path.join(DSH, '_声音实验', '_num_cache'),
  sep: {
    htdemucsScript: path.join(SEP, 'inference.py'),
    htdemucsDir: SEP,
    htdemucsCfg6: 'configs/config_htdemucs_6stems.yaml',
    htdemucs6Ckpt: path.join(MODELS, 'htdemucs_6s.th'),
    stringsScript: path.join(SEP, 'inference.py'),
    stringsDir: SEP,
    stringsYaml: path.join(MODELS, 'bowedstrings', 'gilliaan_bsroformer_bowedstrings_v2.yaml'),
    stringsCkpt: path.join(MODELS, 'bowedstrings', 'gilliaan_bsroformer_bowedstrings_v2.ckpt'),
  },
})
console.log('tools:', [...tools.keys()].join(', '))

const call = async (name, args) => {
  console.log('\n===== ' + name + ' =====')
  const t = tools.get(name)
  const t0 = Date.now()
  const r = await t.execute(args)
  console.log(r.text)
  console.log(`(${((Date.now() - t0) / 1000).toFixed(1)}s)`)
}

await call('ear_notes', { wav: CLIP, outdir: path.join(OUT, '_test_notes'), label: 'testclip' })
await call('ear_structure', {
  stems: path.join(NEW, 'sep', 'htdemucs6s', 'wzsy'),
  mix: path.join(NEW, 'wzsy.wav'),
  outdir: path.join(OUT, '_test_structure'),
})
await call('ear_color', {
  mix: path.join(NEW, 'wzsy.wav'),
  stems: path.join(NEW, 'sep', 'htdemucs6s', 'wzsy'),
  outdir: path.join(OUT, '_test_color'), label: 'wzsy',
})
await call('ear_card', { outdir: path.join(NEW, 'out_wzsy') })
await call('ear_degree', {
  mix: path.join(NEW, 'wzsy.wav'),
  vocals: path.join(NEW, 'sep', 'htdemucs6s', 'wzsy', 'vocals.wav'),
  outdir: path.join(NEW, 'out_wzsy'),
  label: 'selftest',
  color: path.join(NEW, 'out_color', 'wzsy.json'),
})
await call('ear_chord', {
  wav: path.join(NEW, 'sep', 'htdemucs4', 'wzsy', 'other.wav'),
  outdir: path.join(OUT, '_test_chord'),
})
await call('ear_timbre', {
  wav: path.join(NEW, 'sep', 'htdemucs6s', 'bufan', 'vocals.wav'),
  outdir: path.join(OUT, '_test_timbre'),
  label: 'bufan',
})
await call('ear_motif', { notes: path.join(NEW, 'out_bufan', 'notes_v2.jsonl'), n: 4 })
await call('ear_harmony', { chords: path.join(NEW, 'out_yab', 'chords.csv'), label: 'yab' })
await call('ear_articulation', { wav: path.join(NEW, 'sep', 'htdemucs6s', 'summer', 'piano.wav'), label: 'summer_piano' })
await call('ear_rhythm', { drums: path.join(NEW, 'sep', 'htdemucs6s', 'yab', 'drums.wav'), label: 'yab' })
await call('ear_skeleton', {
  outdir: path.join(NEW, 'out_yab'),
  stems: path.join(NEW, 'sep', 'htdemucs6s', 'yab'),
  color: path.join(NEW, 'out_color', 'color_yab.json'),
})

// 2026-12-22 21:05 定：听感卡（ear_analyze 末尾会自动附卡；这个是单独重生成）
await call('ear_listen', {
  outdir: path.join(NEW, 'out_yab'),
  stems: path.join(NEW, 'sep', 'htdemucs6s', 'yab'),
})

// 2026-12-23 取长补短：快速探针（不拆轨、不用 GPU）
await call('ear_probe', { wav: CLIP, name: 'testclip_probe', outdir: path.join(OUT, '_test_probe') })

// 2026-12-22 21:32：乐器识别（ear_instruments，AST/AudioSet）已撤掉。
// 重的：ear_analyze / ear_split 会开 GPU 分离（一次一个）。要跑就 EAR_SELFTEST_HEAVY=1
if (process.env.EAR_SELFTEST_HEAVY === '1') {
  await call('ear_analyze', {
    wav: CLIP, name: 'testclip', outdir: path.join(OUT, '_test_analyze'), jobs: 4,
  })
  await call('ear_split', { wav: CLIP, name: 'testclip_split', strings: false })
}
