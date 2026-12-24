# 听歌 SOP · 拿 dsh-ear 听一首歌、再对专业耳朵的答案

> 2026-12-22 · 白麒麟 · 给下一个要「听歌」的人/agent 的操作手册（开源配套）
> 依据：五次实操（《Beautiful World》两版、《心湖》、《无中生有》、《宝船》、《不凡2024》）攒出来的。

## 0. 三句话原则

1. **先听后看**：自己先量、先写听后感，再去看人（钢琴奶奶之类）怎么评——别被点评带跑。
2. **诚实**：每条带置信度；「不知道」合法；把先验（标题、歌词、故事）标出来。
3. **七八成**（作者 12-22）：对照专业耳朵是**校验**，不是复刻。

## 1. 找素材

- **视频**：选一个知道歌名的（标题里带歌名）。用 `_vid_access.py` 查 `is_upower_exclusive`（充电专属只能看试看）；
  yt-dlp 下完**先 ffprobe 对时长**（对 view 接口的 duration）。
- **音源**：B 站搜「歌名 Hi-Res/无损/纯享」；只认**无损/高码**；记下来源 BV 号和时长。
  ⚠️ **版本**：注意 PV 版 / 原版 / 重制版（例：《宝船》PV 版歌词和音源新版不一样；《不凡》2020 原版 vs 2024）。
- **歌词**：Genius / 各大歌词站 + 官方简介（词曲编曲、乐手名单）；存成 `新歌\lyrics_<tag>.md`。
  乐手名单是「乐器层」的参考答案（古筝/笛子/弦乐…）。

## 2. 拆（GPU，命令行）

```
# 人声/伴奏（MSST PolarFormer）
python inference.py --model_type bs_roformer --config_path ...\model_bs_polarformer_float16.yaml \
  --start_check_point ...\model_bs_polarformer_float16.ckpt --input_folder in_<tag> --store_dir sep\polarformer --device_ids 0
# 4 轨（htdemucs.th，vocals/drums/bass/other）
python inference.py --model_type htdemucs --config_path configs\config_musdb18_htdemucs.yaml \
  --start_check_point ...\htdemucs.th --input_folder in_<tag> --store_dir sep\htdemucs4 --device_ids 0
# 6 轨（htdemucs_6s.th，+piano/guitar）
```
- 8GB 显存：一次一个任务；drumsep 只能 ≤45–60s 段（250s 会 cuFFT 崩）；htdemucs 要**立体声**。
- ⚠️ **音符/张力用 htdemucs 人声轨**（polarformer 会漏低频 → 八度错）；polarformer 人声留给 AB/音高偏移。

## 3. 量（插件 8 工具）

| 步 | 工具 | 干什么 |
|---|---|---|
| ① 音符 | `ear_notes`（给 htdemucs 人声轨） | 音符表 + 张力 v1 + Praat 逐音音高偏移 |
| ② 结构 | `ear_structure`（6/4 轨目录 + mix） | 各轨中位 dB、最响窗口、人声在唱/空段 |
| ③ 色彩 | `ear_color`（mix + stems） | 质心/平坦度/高频/chroma 熵/onset/BPM/有响轨数 |
| ④ 程度 | `ear_degree`（mix+vocals+outdir+color） | 动态/级差/张力统计（「小忧伤 vs 纠结」） |
| ⑤ 和弦 | `ear_chord`（other 轨） | 调性猜测 + 和弦时间轴（粗） |
| ⑥ 卡片 | `ear_card`（outdir） | 15s 一行时间轴卡片（要对 outdir 有 chords.csv） |
| ⑦ 音色 | `ear_timbre`（人声） | 10s 窗：centroid/H1–H2/tilt/HNR/rms 的趋势（音色在变？） |
| ⑧ 主题 | `ear_motif`（notes） | 重复的音程动机（「主题贯穿」） |

## 4. 读（从数到「听」）

1. **结构**：看 `ear_structure` 各轨 dB → 「谁在响、什么时候进/抽掉」；`ear_card` 一行行读。
2. **旋律**：音符表 → 音域（p5–p95）、中位、最高音位置、最常出现的音级、大跳/级进。
3. **调性**：`ear_chord` 的 other 轨 key（别用 mix）；看 major/minor 像不像。
4. **色彩/程度**：横向比（和其它歌比）看「亮/暗」「平/起落」。
5. **歌词**：逐句读——歌词常常给「画面/感情」的答案（老实承认）。
6. **写**：像「听后感」模板（见 5）。

## 5. 听后感模板（`docs\听后感-NN-<歌>.md`）

- 头：日期、**先听后看声明**、视频标题（只看了标题）、**先验**（我知道什么、版本、歌词来源）。
- 量到的表（调/速度/音符/音域/音高偏移/色彩/程度/张力）。
- 结构（5s 窗 dB / 15s 卡片要点）。
- 旋律轮廓。
- **我“听到”的画面/感情** + 一句话。
- 自己挑的毛病（先验、八度错、代理量、版本…）。

## 6. 看视频（先写完后看）

- 下视频 → `_asr_bili.py`（faster-whisper small，CPU，ffmpeg 解码）→ `asr_bv.json/txt`；
  `watch.py frames`（按作者规矩：固定 2s 一帧、一帧不删、3×3 网格）；`watch.py danmaku`。
- **关键句抽 1920 高清帧核字幕**（ASR 会把人名/歌名/专有名词听错；例「以有易求」→「以有意求」）。
- 她的「听歌时间轴」：对比她说的「听歌段」起止 → 得到 offset（视频时间 − offset = 歌里时间）。

## 7. 对比（`docs\对比-NN-钢琴奶奶-<歌>.md`）

四栏：**✅ 对上** / **⚠️ 我说偏了** / **❌ 她说了我没说** / **✅ 我说她没说**；最后写「这一支学到的」。
- 特别记：**先验有没有带跑**（标题/歌词先给答案 →「对上」要打折）。
- 记录**她的新词**（仙气/潇洒/松弛/缤纷/小忧伤…）——那是下一层要量的东西。

## 8. 常见坑（血泪）

- **八度错**：女声出现 <130Hz 的音 = 可疑（polarformer 低频泄漏）；换 htdemucs 人声；宝船仍剩 36 个低音。
- **极轻假音**：`03_notes_v2.py` 有 top−40 和 med−20 两道门槛（是心湖 13–16s 假峰换来的教训）。
- **张力 v1 不可靠**：对音符源敏感（峰能挪：189→13、182→23、40→179）；只当参考。
- **调性用 other 轨**，不要用 mix（鼓的 chroma 会污染）。
- **版本**：PV 版 vs 音源新版、2020 vs 2024——先确认，再对。
- **充电专属**：yt-dlp 下到 3 分钟试看；先 `_vid_access.py`。
- **PS5.1** 读 UTF-8 无 BOM 的 .ps1 会乱码（写 BOM）；`ConvertFrom-Json` 读 UTF-8 中文 json 也乱码（用 node）。
- **ASR 错字**：影松=尹松、语多天光=宇多田光、张亮莹=张靓颖、迪子=笛子、星湖=心湖。
- 8GB 显存：别同时开两个 GPU 任务；drumsep ≤60s。

## 9. 现在的水平（诚实）

- 硬指标（结构/能量/调性/音高/间奏/最响）——**稳**（5 支歌里都对上了）。
- 情绪层——**大半靠歌词/文案**；「音乐量」只做辅助。
- 通感词（仙气/缤纷/松弛/潇洒/灵气）——**还量不了**（色彩/程度只是代理量）。
- 重唱/和声、戏腔——**没量**。
- 大致「七八成」附近（作者定调：到这个程度就够了）。
