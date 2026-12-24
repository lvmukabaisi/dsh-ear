# 插件 01 · dsh-ear（一只耳朵）收成 Host 插件了

> 2026-12-22 12:18 · 白麒麟 · 第 28 轮
> 包：`E:\dsh插件\dsh-ear\plugin\`（name `dsh-ear`，version 0.1.0，host-only，无界面）
> 安装：`plugin_manager install_bundle target=E:\dsh插件\dsh-ear\plugin` → **application: applied, enabled: true**
> （返回里那条 `agnes-multimodal pending` 是别的插件在等 webRuntime 服务，与本次无关。）

## 16 个工具（都进了工具表，当场验过）

> **2026-12-23 取长补短**：新增 **`ear_probe`**（快速探针：不拆轨、不用 GPU，约 20–30 秒——响度/明暗/速度/调与和声）；
> `38_loudness_probe.py` 进全量（读稿【响度】，听感卡「响度（EBU R128）」行）；听感卡末尾加【口径 / 不确定】；
> 「多快」加候选（半速/原值/倍速）；「调」加 Krumhansl 相关；`_selftest_audio.py` 构造值自检。
> 调研记录：`docs\生态调研-20261223.md`。

> **2026-12-22 21:40 更新（作者：乐器那条暂时丢掉；小探针/弦乐闸/听感卡/取歌都开工）**：
> - **撤**：`ear_instruments`（AST/AudioSet 乐器名识别）整条撤掉——`ear_analyze` 不再跑 `30_instruments.py`；
>   config 里 `hfHome`/`hfEndpoint` 删掉（模型缓存还躺在 `.hf-cache3`，不跑）；**乐器只到轨名**
>   （人声/鼓/贝斯/铺底/钢琴/吉他/弦乐）。工具数仍是 15：`ear_instruments` 换成了 **`ear_listen`**。
> - **加**：**`ear_listen`**（听感卡：前三层 + 关键点 + 怎么读 + 留给你）；`31_analyze_all.py` 末尾自动跑
>   `36_listen_card.py`，`ear_analyze` 的返回把卡附在末尾。
> - **改**：`11_structure_probe.py` 加 `--strings`（弦乐轨也能进 structure.csv）；31 的读稿去掉 `色彩` 行的 BPM（两处打架，只留节奏那个）；
>   `_new_song.py`（BV → 元信息 + 音频 + 字幕）。
> - **未定**：弦乐闸门（探针能不能筛，见 `docs\弦乐闸门-01.md`）。

> **2026-12-22 19:40 更新（作者：提速 + 乐器提示）**：见 `docs\提速与乐器-20261222.md`。
> 新增 `ear_analyze`（一站到底）+ `ear_instruments`（AST 乐器提示）；`ear_split` 默认只跑 htdemucs6s
> （strings/polar/four 按需）；`20_timbre_track` 提速（pyin→Praat pitch 做 H1–H2，36.8→12.3s）；
> `18/19` 的动态剔除静音窗（227dB→17.9dB）；新 `30_instruments.py` / `31_analyze_all.py`。

| 工具 | 给什么 | 回什么 | 自测耗时 |
|---|---|---|---|
| `ear_analyze` | 音频/视频（+name/outdir/strings/jobs） | **一站到底**：ffmpeg 抽音轨 → htdemucs6s（+strings）→ 并行全量 → 读稿 + **听感卡** + 产物目录 | letmego 252s：67s + 114s + 54s（含 AST 30.6s）；撤 AST + pyin 4 段并行后**量 32s**（21:52 实测） |
| **`ear_probe`** | 音频/视频（+name/outdir） | **快速探针**：不拆轨、不用 GPU（响度 EBU R128 / 明暗 / 起音密度 / BPM 单估计 / 调性与和声框架）；没有分轨就没有谁在响/音符/旋律/句法/鼓骨架/听感卡 | 30s 片段 ~9s；2 分钟歌约 20–30s |
| `ear_listen` | outdir（+label/stems） | **听感卡**：前三层（初听/骨架/过程）+ 关键点 + 怎么读 + 【留给你】；不出结论 | 秒级（读 json/csv；鼓骨架要 drums.wav，几秒） |
| `ear_split` | wav（+name/six/strings/polar/four） | **拆轨（GPU，串行）**：默认 htdemucs6s 6 轨；strings=true 加弦乐轨；polar/four 按需 | 30s 片段 6s 约 81–88s（GPU 忙时）；124s 约 65–120s |
| `ear_notes` | 人声 wav（建议 htdemucs 人声轨）+ 可选 outdir/label | 音符数/中位/p5–p95/音域；张力 v1 均值+峰；Praat 逐音音高偏移；产物目录 | 30s 片段 8.6s（整首 1–3 分钟） |
| `ear_structure` | 分轨目录 + mix（可选）+ win | 各轨中位 dB、最响窗口、人声在唱/空段、CSV 路径 | 4.6s |
| `ear_color` | mix wav（可选 stems 目录） | 质心/rolloff/平坦度/ZCR/2–4k、4–8k 占比/chroma 熵/onset/BPM/有响轨数 | 7.2s |
| `ear_degree` | mix + vocals + 含 notes_v2.jsonl/tension.csv 的 outdir（可带 color json） | mix 动态、人声动态、音符音量差、音高摆幅、张力均值/p90/max/std、>0.3 占比、亮度波动 | 3.5s |
| `ear_card` | 分析目录（notes_v2.jsonl + tension.csv + chords.csv + structure.csv） | 15 秒一行的时间轴卡片（文字） | 0.2s |
| `ear_chord` | wav（建议 other 轨）+ 可选 outdir/win | 调性猜测（Krumhansl）、出现最多的和弦（按时长）、chords.csv | 4.0s |
| `ear_timbre` | 人声 wav + win/label | 音色轨迹（10s 窗）：前 1/3→后 1/3 的 rms / H1–H2 / tilt / centroid / HNR；最亮窗；CSV | ~50s |
| `ear_motif` | notes_v2.jsonl + n/top | 重复的音程动机（平移不变）+ 出现时刻 + 起音被重复覆盖比例 | 0.1s |
| `ear_harmony` | chords.csv（+key/label/outdir/block） | 调性、级数进行（罗马数字）、和声节奏、30s 段、top 4 连、终止式 | 秒级 |
| `ear_articulation` | 一条声部轨（钢琴/唢呐/人声） | duty / on-run 中位 / gap 中位 / staccato 指数 | 3.1s（384s 轨） |
| `ear_rhythm` | 鼓轨（+n/outdir） | 起音间隔（IOI）音型 top + 覆盖 | 5.8s |
| `ear_skeleton` | 分析目录（+ stems/lead/drums/color） | **骨架卡**：和声框架 / 句法 / articulation / 节奏动机 / 织体（一条命令全出） | 8.7s |

**第 29 轮补了 `ear_degree`（5 个工具齐）**：改 index.js → `node --check` ✓ → `node _selftest.mjs` 5 个全通 →
`plugin_manager set_bundle dsh-ear enabled:false → enabled:true`（applied）→ 工具表里出现 `ear_degree` →
**真调 ear_degree（wzsy）→ 返回：mix 动态 13.9｜人声动态 20｜音符音量差 9.1｜张力均 .231 / >0.3 18%** ✓。
（改 JS 后不用重启窗口：toggle 一下 bundle 就重新加载了。）

**第 31 轮补了 `ear_chord`（6 个工具齐）**：同上流程 → 工具表出现 `ear_chord`；**真调**（不凡2024 other 轨）→
「C minor 0.786 | 2nd: F major 0.664」；出现最多 Cm 110s | A# 54s | F 32s ✓。
（顺便：`_selftest.mjs` 里也测了 ear_chord（wzsy other）→ G major 0.814 | D major 0.768；G 84s / Em 44s / D 24s。）

**第 32 轮补了 `ear_timbre` + `ear_motif`（8 个工具齐）**：`node --check` ✓；`_selftest.mjs` 全通；
toggle → 工具表出现两个新工具；**真调 ear_timbre**（不凡2024 人声）：rms −19.01→−13.99｜H1–H2 8.77→−2.99｜
tilt −4.08→−2.07｜centroid 1917→1921｜HNR 13.7→14；最亮窗 200s（2327.5）✓。

**第 34 轮补了 `ear_split`（9 个工具齐）**：`index.js` 的 DEFAULTS 加 `sep`（PolarFormer/htdemucs 的脚本与模型路径），
`runPy` 支持 `cwd` 参数；`ear_split(wav, name?, six?)`：copy 到 `<outRoot>/split/in_<name>/` → PolarFormer →
htdemucs 4 轨 →（six）6 轨 → 返回路径。`node --check` ✓ → toggle → 工具表出现 `ear_split`；
**真调两次**（30s 片段 testclip）：**4 轨 99s**、**含 6 轨 151s**，产物在 `plugin-out/split/{polarformer,htdemucs4,htdemucs6s}/testclip/` ✓。

**第 43 轮补了 `ear_harmony` / `ear_articulation` / `ear_rhythm`（12 个工具齐）**——写歌视角的三把尺
（`25_harmony_frame.py` / `26_articulation.py` / `27_rhythm_motif.py`）。`node --check` ✓、`_selftest.mjs` 全通、
toggle → 工具表出现三个；**真调 ear_harmony**（yab）→「D# major；I–V–vi–IV ×5；V→I 7；→V 17」✓。

**第 50 轮（goal）补了 `ear_skeleton`（13 个工具齐）**：给分析目录（+stems）→ 一条命令出**骨架卡**
（和声框架/句法/articulation/节奏动机/织体）；顺带修 `25_harmony_frame.py`：小调时 `V→i` 不计数（原来只看 V→I）。
`node --check` ✓、`_selftest.mjs` exit 0 → toggle → 工具表出现；**真调**（不凡）→ 整张骨架卡 ✓。

**2026-12-22 19:35–19:55 补了 `ear_analyze` / `ear_instruments`（15 个工具齐）**：
`node --check` ✓；`_selftest.mjs`（含 `ear_instruments`）全通；`EAR_SELFTEST_HEAVY=1` 的 `ear_analyze`（30s 片段）通
（htdemucs6s 81s + strings 41s + 量 33s）；**真调** `ear_analyze` 跑卡芙卡 PV（124s）→ 119s + 126s + 52s，
读稿含【乐器提示】（strings: Violin, fiddle 0.47 / Cello 0.11；vocals: Speech 0.76）；纯音乐《Summer》走 lead=piano 也通
（384s，115s 量）。**实测教训**：8GB 显存两个模型并跑会顶满显存 + 内存（~40G）+ 慢 3 倍 → 分离一律串行。

自测（`plugin\_selftest.mjs`，用模拟 ctx 跑 4 个工具的真 `execute`；再用**真工具** `ear_card` 对 `新歌\out_wzsy` 调了一次 → 正常返回卡片）：

- ear_notes（30s 剪辑）：音符 59｜中位 0.186s｜p5 D4 / p95 B4｜C4–D5；张力均值 .242；
  逐音音高 |偏移| 中位 3.5c、>15c 15%、>25c 2%。
- ear_structure（无中生有 6s）：vocals −16.8｜piano −28.2｜other −24.4｜guitar −31.8｜drums −14.6｜bass −22.7；
  最响 190s（mix −8.7）；人声段 `[(0,20,空),(20,145,唱),(145,160,空),(160,200,唱),(200,220,空)]`。
- ear_color（无中生有）：质心 2361.6、平坦度 0.0149、2–4k 4.82%、chroma 熵 .9925、onset 3.75/s、BPM 136、6/6 轨。

## 包里的文件

- `package.json`（dsh.bundle.patch、exports 含 locale/*.json 与 icon）
- `cordis.patch.yml`：一条 insert + config：
  `python`=voxcpm venv、`prototypeDir`=dsh-ear\prototype、`outRoot`=dsh-ear\plugin-out、`numbaCache`=…\_num_cache、
  `sep`（PolarFormer/htdemucs 的脚本与模型路径——**第 38 轮从 index.js 的 DEFAULTS 挪到这里**）
- `index.js`：15 个 `ctx.tools.register(...)`（inject: ['tools']）；每个工具 `spawn` 本机 python 跑 prototype 脚本，只回摘要+路径。
  **第 38 轮**：DEFAULTS 不再写死本机绝对路径——空时 python 用 `python`、prototypeDir=`<包>\..\prototype`、
  outRoot=`<包>\..\plugin-out`、numbaCache 空；全部可用环境变量 `DSH_EAR_*` 覆盖；`sep` 缺时 `ear_split` 会报缺什么。
- `locale\zh.json` / `locale\en.json`（meta.title/description/detail）
- `docs\DETAIL.md`（插件详情页：工具表、依赖、边界）
- `icon.svg`（耳朵+声波，751B）
- `_selftest.mjs`（自测脚本，不在 files 列表里）

## 边界（没做的）

- **分离**：`ear_split` 有（默认 htdemucs6s 6 轨，GPU 串行；strings/polar/four 按需；**8GB 显存一次只能一个模型**）。
  `sep` 路径要按本机在 config 里配。`ear_analyze` 会做拆 + 量 + 听感卡（视频先用 ffmpeg 抽音轨）。
- **乐器**：只到轨（人声/鼓/贝斯/铺底/钢琴/吉他/弦乐）；**不做乐器名识别**（作者 21:32；AST 已撤、CTIS 搁置）。
- **不做听后感**（数字→画面/感情还是模型读）；听感卡只写前三层+常见参照，不出结论；
- **重唱/和声**：没尺（粗探针分不开，`docs\新量-02`）；
- 张力 v1 不可靠（对音符源敏感、权重拍脑袋）；「色彩/程度」是代理量；
- **路径**：`cordis.patch.yml` 里是这台机器的绝对路径（要改）；`index.js` 现在默认走相对/环境变量；
  `_selftest.mjs` 用 `import.meta.url` 推路径。

## 下一步

1. ~~中文乐器名词~~：**搁置**（作者 21:32：乐器那条暂时丢掉，不做名字）。
2. 等作者：许可证 / 公开范围 / git init（他说先不管）。
3. 引用检测（《四季·冬》那种）；逐段/乐句自动表；drumsep 接流程。
4. 重唱/和声（多 f0 / 主唱-和声分离）。
