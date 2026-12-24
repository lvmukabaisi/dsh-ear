# deepseek-白麒麟之耳（dsh-ear）

把声音量成**可读的数**、再汇成**听感卡**的 16 个工具（Host-only，无界面）。它是 `E:\dsh插件\dsh-ear` 项目的「收口」：
原型脚本（`prototype\`）里跑通的测量，包成工具直接给智能体用。
**乐器只分「哪一轨在响」（人声/鼓/贝斯/铺底/钢琴/吉他/弦乐），不做乐器名识别**（2026-12-22 21:32 定）。

## 工具

| 工具 | 给什么 | 回什么 | 耗时 |
|---|---|---|---|
| `ear_analyze` | 音频/视频（+name/outdir/strings/jobs） | **一站到底**：ffmpeg 抽音轨 → htdemucs6s（+可选 strings）→ 并行全量（含 38 响度）→ 读稿 + **听感卡** + 产物目录 | letmego 252s：拆 67s + strings 114s；「量」约 20–25s（2026-12-22 21:32 撤 AST 后） |
| `ear_probe` | 音频/视频（+name/outdir） | **快速探针**：不拆轨、不用 GPU——响度（EBU R128）/ 明暗 / 起音密度 / BPM（单估计）/ 调性与和声框架；没有分轨就没有谁在响/音符/旋律/句法/鼓骨架/听感卡 | 30s 片段 ~9s；2 分钟歌约 20–30s |
| `ear_listen` | outdir（+label/stems） | **听感卡**：前三层（初听/骨架/过程）+ 关键点 + 怎么读 + 【口径 / 不确定】+ 【留给你】；不出结论 | 秒级 |
| `ear_split` | wav（+name/six/strings/polar/four） | 拆轨（GPU，串行）：默认 htdemucs6s → vocals/drums/bass/other/piano/guitar；strings=true 加弦乐轨 | 124s 歌 1–2 分钟（看 GPU 忙不忙） |
| `ear_notes` | 人声 wav（建议用 htdemucs 人声轨） | 音符数/中位时长/p5–p95/音域；张力 v1 均值+峰；逐音音高偏移 | 30s 片段 ~8s；整首 ~40s（并行时） |
| `ear_structure` | 分轨目录 + mix（可选 `strings`） | 每 5 秒各轨 dB 表；最响窗口；人声在唱/空段（CSV 路径） | 10–30 秒 |
| `ear_color` | mix wav（可带 stems 目录） | 「色彩」代理量：频谱质心/rolloff/平坦度/ZCR/2–4k、4–8k 占比/chroma 熵/onset 密度/BPM/有响轨数 | 10–30 秒 |
| `ear_degree` | mix + vocals + 分析目录 | 「程度」代理量：动态/级差/音高摆幅/张力统计 | 秒级 |
| `ear_card` | 分析目录（含 notes_v2.jsonl、tension.csv、chords.csv、structure.csv） | 15 秒一行的时间轴卡片（文字） | 秒级 |
| `ear_chord` | wav（建议 other 轨） | 调性猜测 + 和弦时间轴（粗） | 秒级 |
| `ear_timbre` | 人声 wav | 音色轨迹（10s 窗） | ~12–20s（2026-12-22 提速） |
| `ear_motif` | notes_v2.jsonl | 重复的音程动机 | 秒级 |
| `ear_harmony` | chords.csv | 和声框架：调性 + 级数 + 和声节奏 + 段 + 终止式 | 秒级 |
| `ear_articulation` | 一条声部轨 | 跳音/连音：on-run、staccato 指数 | 秒级 |
| `ear_rhythm` | 鼓轨 | 节奏动机：IOI 音型 + 覆盖 | 秒级 |
| `ear_skeleton` | 分析目录（+stems） | 骨架卡：和声框架+句法+articulation+节奏动机+织体 | 秒级 |

产物（json/csv/png）落在 outdir 里；工具只返回**摘要 + 路径**（`ear_analyze` 把听感卡也带上）。

## 依赖（本机已有）

- python：`<config.python>`（默认 `E:\dsh插件\_声音实验\voxcpm\.venv\Scripts\python.exe`；librosa / parselmouth / numpy / torch）
- 原型脚本目录：`<config.prototypeDir>`（默认 `E:\dsh插件\dsh-ear\prototype`）
- 产物根：`<config.outRoot>`（默认 `E:\dsh插件\dsh-ear\plugin-out`）
- 环境变量 `NUMBA_CACHE_DIR` 指向 `<config.numbaCache>`（避免 librosa/numba 首次编译慢）
- ffmpeg（`<config.ffmpeg>`，默认 `ffmpeg`）——只有非 wav 输入才用
- 分离（`config.sep`）：MSST `inference.py` + 模型（htdemucs_6s / htdemucs / bowed strings / PolarFormer）
- ~~hfHome / hfEndpoint~~（AST 乐器识别撤了，已删）

## 边界（哪些没做）

- **不做听后感**：听感卡只给前三层（初听/骨架/过程）+ 关键点 + 「怎么读」的常见参照；
  「它是什么 / 让你想起什么 / 你觉得怎样」是读卡的人（白麒麟 / 兮若）的事——**卡里不出结论**。
- **乐器只到轨**（人声/鼓/贝斯/铺底/钢琴/吉他/弦乐）；**不做乐器名识别**（21:32；AST 已撤、CTIS 搁置）。
- **清唱/纯人声**（2026-12-22 22:05）：只要 vocals 够响就按清唱读——不和声/调性、不节奏/鼓骨架；听感卡写【清唱】、速度不给数；旋律/句法/连断/张力/音色照量。
- **没有鼓轨 / 没有和声轨**（纯器乐、A cappella）：同理跳过那几项，读稿会标 ⚠ 与原因。
- **分离 8GB 显存一次只能一个模型**（并跑顶满显存+内存、还慢 3 倍）；默认只跑 htdemucs6s；strings/polar/four 按需。
- 张力 v1 的权重是拍脑袋的，对改换音符源很敏感 → 只当**参考**。
- 「色彩」是通感词的代理量（亮度/高频/噪声性/密度/件数），不等同于「缤纷」。
- 纯音乐没有可用人声时，`ear_analyze` 会把主奏轨（piano/guitar/strings/other）当 lead 量音符/音高：
  钢琴多声部用单声部 pyin，**只当参考**（读稿里会标警告）。
- 鼓骨架的拍手/军鼓频带粗（和踩镲会混），别当铁证；BPM 两处估计可差 1–4（卡里写中值、并给候选；差 >1.3 倍时口径里点「拍速有歧义」）。
- **响度**（2026-12-23）：整首 EBU R128（LUFS / LRA / 真峰值 / 短时最大）+ 波形（rms / crest / 削波 / 立体声相关 / side-mid）；没有逐段响度；ffmpeg 不在时那一行没有。听感卡末尾的【口径 / 不确定】是固定清单。
- 默认路径是这台机器的；换机器要在 `cordis.patch.yml` 的 config 里改 python / prototypeDir / outRoot / sep。
