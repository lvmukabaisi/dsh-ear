# 试错记录 26 · 2026-12-22 12:16–12:19 · 收成 `dsh-ear` Host 插件（4 个工具，已装、已验）

## 做了什么
- 读 `dsh-doc` 的 `plugin-development.md` / `host-plugin.md` / `tool-design.md`；
  照 `_声音实验\refvoices\dsh-dfy-voice_index.js` 的写法（`inject=['tools']`、`ctx.effect(() => ctx.tools.register({...}))`、`output: TEXT_OUT`）。
- 建包 `E:\dsh插件\dsh-ear\plugin\`：
  `package.json`（dsh.bundle.patch、exports locale/icon）、`cordis.patch.yml`（insert + config 4 路径）、
  `index.js`（4 工具）、`locale\zh.json`、`locale\en.json`、`docs\DETAIL.md`、`icon.svg`、`_selftest.mjs`。
- 4 个工具：`ear_notes`（03→10→17）、`ear_structure`（11）、`ear_color`（18）、`ear_card`（15）。
  每个 spawn 本机 python 跑 prototype 脚本，读产物摘要，只回「摘要+路径」。
- 自测：模拟 ctx 跑 4 个 execute（30s 片段/现成 stems/现成 outdir）→ 全通（8.6s/4.6s/7.2s/0.2s）。
- 安装：`plugin_manager install_bundle target=E:\dsh插件\dsh-ear\plugin` →
  `stage: enable, enabled: true, application: applied, bundle: dsh-ear, version 0.1.0`（一条无关警告：agnes pending waiting webRuntime）。
- **当场验**：新工具出现在工具表；调 `ear_card outdir=新歌\out_wzsy` → 返回卡片 ✓。

## 坑
- PS5.1 的 `ConvertFrom-Json` 读 UTF-8 无 BOM 的中文 JSON 会乱码（`Get-Content -Raw` 默认 GBK）→ 校验 JSON 用 node。
- `node --check index.js` 对 ESM 只查语法；真跑要 `node _selftest.mjs`（import 真模块 + 模拟 ctx）。
- `cordis.patch.yml` 的 config 里有 Windows 反斜杠 → 用单引号 YAML。
- 插件里的 config 是这台机器的绝对路径（python/prototypeDir/outRoot）——换机器要改。

## 产出
- `plugin\`（如上）、`docs\插件-01-dsh-ear.md`、`plugin-out\selftest.log` + 测试产物
- `plugin-out\test_clip.wav`（30s 片段）、`_test_notes\`、`_test_structure\`、`_test_color\`

## 下一步
1. 加 `ear_degree`（19_degree_probe）——没包进去。
2. 用这 4 个工具（不手敲命令行）做一支新歌的「听」，看工具化有没有漏。
3. 开源说明（作者要开源到 GitHub）。

---

## 第 29 轮补：`ear_degree` 加上（5 工具齐）

- `index.js` 加 `ear_degree`（调 19_degree_probe.py；params: mix/vocals/outdir[/label/color]）。
- 坑：JS 里 `${d.tension_gt_0.3}` 语法错（`.3` 那句被当成数字）→ 改 `${d['tension_gt_0.3']}`。
- `node --check index.js` ✓；`node _selftest.mjs` 5 个全通（ear_degree 3.5s）。
- **热更新**：`plugin_manager set_bundle dsh-ear enabled:false` → `enabled:true`（都 applied）→ 工具表出现 `ear_degree` ✓；
  （改 JS 后不用重启窗口，toggle 一下 bundle 就重新加载了。）
- **真调** ear_degree（wzsy）：mix 动态 13.9｜人声动态 20｜音符音量差 9.1｜音高摆幅 10｜张力均 .231 / p90 .307 / max .442 / std .069 / >0.3 占 18%｜亮度波动 .284｜平坦度 .0149 ✓。
- 写 `docs\插件-01-dsh-ear.md`（改成 5 工具）。

