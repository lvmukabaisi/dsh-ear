# 试错记录 19 · 2026-12-22 10:50–11:17 · 拿「专业人士的耳朵」当标准（第一战：《Beautiful World》两版）

## 作者 10:49 定的做法（照做）

> 找音乐人点评粉丝推荐歌的视频 → **先搜歌来听（dsh-ear 全套）→ 写听后感 → 再看视频里大佬怎么说 → 对比我的听感对不对**（先听后看）。

看视频前只许看**标题**（用来知道是哪首歌）。听后感写完之前不看内容。

## 一、选视频

- 用 `_space_list.py`（新写，WBI 签名 + cookies）拉 UP 主 **钢琴奶奶-尹松**（mid 3546382956759627）全部投稿：**534 条**（18 页，存 `out_钢琴奶奶\space_list.txt`）。
- 候选（只看标题选）：BV19LWy6VEX1《Beautiful World》：同一首歌，14 年后她唱成了两个人（22:34，7.7 万播放）。
- 知歌：宇多田光《Beautiful World》（2007，EVA 序）与 2021 重制 **Da Capo Version**（EVA 终）。两只 B 站音源：
  - 2007 原版：BV1Ex411T7Li（MV 重制）→ `新歌\bw2007.m4a`，AAC 128k 44.1k，318.9s
  - 2021 Da Capo：BV1uu4y1S7jp（96k FLAC）→ `新歌\bw2021.m4a`，358.9s
- 歌词：`新歌\lyrics_bw.md`（日文原文 + 中文大意）。

## 二、全套「听」

流水线：`新歌\run_sep.ps1`（ffmpeg → PolarFormer → htdemucs4）、`新歌\run_analyze.py`（notes v2 / tension / chord / structure / 人声 AB）。
- PolarFormer：2007 225.6s、2021 248.9s；htdemucs4：2007 86.3s、2021 ~100s；GPU 7.9GB 贴着顶。
- 新脚本：
  - `13_vocal_ab.py`（两版人声对比：f0/HNR/H1–H2/tilt/CPP/质心/音节核/停顿/动态/颤音）
  - `14_key_compare.py`（other 轨 chroma 调性 + 半音平移相关）
  - `15_song_card.py`（时间轴卡片：15s 窗 × 音符/张力/各轨 dB/和弦）
- 输出：`新歌\out_bw2007\`、`out_bw2021\`、`out_ab\`、`out_ab.log`。

### 量到的（两版）

| | 2007 | 2021 Da Capo |
|---|---|---|
| 时长 | 318.9 s | 358.9 s |
| 调（other 轨 chroma） | **F 大调 0.925** | **C# 小调 0.816** / E 大调 0.705 |
| chroma 平移 | — | **低 1 个半音**（roll +1 corr 0.797） |
| 人声中位音高 | 344.7 Hz（F4） | 327.3 Hz（E4） |
| 音符（30dB 滤后） | 489，中位 0.209s | 419，中位 0.232s |
| BPM / onset 密度 | ~117.5 / 4.26 每秒 | ~112.3 / 2.34 每秒 |
| 音节核 / 停顿 | 2.56/s / 9 | 1.85/s / 31 |
| 人声动态 p95−p5 | 23.9 dB | 28.7 dB |
| 人声质心 | 1992 Hz | 2342 Hz |
| HNR / H1–H2 / tilt | 10.29 / 4.02 / −2.56 | 12.76 / 0.34 / −1.69 |
| 鼓第一次进来 | 15 s | **140 s** |
| 人声第一次 | ~8 s | 50.6 s |
| 结构 | 15s 起鼓贝一直在；220–230 抽空；235–250 人声轻 | 0–50 只有钢琴弦乐；50.6 人声轻进；140 鼓进；170–270 最响；270–295 鼓贝退；295–330 人声+钢琴；330–355 钢琴尾 |
| 张力（v1 人声） | 均值 .271，峰 259s .60 | 均值 .263，峰 252s .50 |

### 写听后感

- **`docs\听后感-04-Beautiful World-2007-vs-DaCapo.md`**（11:12，写完才去看视频）。
- 一句话：2007 = 被电子节拍推着走的年轻人；2021 = 慢半拍、低半音、坐下来说的同一句话。

## 三、去看视频 —— 撞上「充电专属」

- yt-dlp 下 BV19LWy6VEX1 → `_看视频实验4\src\BV19LWy6VEX1.mp4`，60MB、**ffprobe 只有 180.1s**（而 view 接口 duration=1354s）。
- 查 `x/web-interface/view`：`is_upower_exclusive: true`、`is_upower_preview: true` → **充电专属**，非订阅只能看 **3 分钟试看**。
- 180s 里确实有她的开场（ASR + 帧字幕）：
  - 「你也是感觉到他是讲的他自己内心的东西，好像自己在跟自己说」
  - 「就是如果我只有一个愿望的话呢，我就在你身旁入睡，什么地方都可以——那就说**长眠**也可以啊，对不对」
  - 「大家好，我是钢琴奶奶尹松……新剧场版的……片尾曲叫 Beautiful World」
  - 「我刚才又把去年听的那个……Kiss 啊，又再复习了一遍，那是一首……强作欢笑的告别曲」
  - 「我们来听听这首 Beautiful World」「歌手也是宇多田光，作曲也是宇多田光」
  - 「这清脆的前奏」「唯一的爱」「唯一的愿望就是在你身旁入睡」「哎呀，这对这个男孩有多爱啊」…
- **→ 3 分钟不够做完整对比**；这份「对比」只能在试看范围内做（她说的“长眠”双关、说它像自言自语——和我的听后感对得上）。
- 教训：**yt-dlp 下完先 ffprobe 时长对照 view.duration**；充电专属/付费视频要看 `is_upower_exclusive`。

## 四、换一个免费的视频（同一 UP 主）

- `_vid_access.py` 批量查 `is_upower_exclusive`：20 个候选里只有 枪花 BV1a7Y16PEgH 也是 true；其余（心湖、无中生有、风弄血、宝船、浮舟……）都是 false。
- 选 **BV1L34J6DEh7《心湖》**（钢琴奶奶听《心湖》13:09，excl=False，21.5 万播放，标题「这首歌没给出答案，只留下一句“直到再相遇”」）。
- 歌：**《心湖》张靓颖**（《影之刃零》主题曲；**我不认识这首歌** → 这次是真盲听）。音源：BV17Qxw6iEzG 无损音频 → `新歌\xinhu_src.m4a`（FLAC 48k，**279.07s**）。
- 歌词：`新歌\lyrics_xinhu.md`（Genius + QQ 音乐简介；词 徽敏瑶/薄彩生，曲 薄彩生，编曲 任斌，弦乐 国际首席爱乐乐团）。
- 11:16 起跑 `新歌\run_xinhu_sep.ps1`（PolarFormer + htdemucs）→ 后面 `run_xinhu_analyze.py`。

## 五、坑（这一轮新踩的）

1. **yt-dlp 下到 3 分钟试看**（见上）—— 必须 ffprobe 查时长；`is_upower_exclusive` 要先查。
2. `_space_list.py` 第一次 TypeError：投稿接口的 `length` 是 `"12:03"` **字符串**不是数字。
3. **PowerShell 5.1 读 UTF-8 无 BOM 的 .ps1 会把中文路径读成乱码**（「E:\dsh鎻掍欢…」）→ 用 .NET 写 BOM，或直接内联命令。这台机**没有 pwsh 7**（`pwsh` 不在 PATH）。
4. `13_vocal_ab.py` 两次崩：
   - `P[(freqs>=lo)&(freqs<hi), hs]` 布尔+整数混合索引 → 用 `np.ix_`；
   - 1s 网格里拿「全帧 midi 数组」按 voiced 长度布尔索引 → 长度不匹配；颤音段又把 voiced 长度数组按帧号切。都改成用 `f0[a:b]` 重算。
5. **PolarFormer 在 2021 开头 0–30s 漏了 −36~−42 dB 的钢琴**（30–45s 才清到 −131）→ 03_notes_v2 的「比最响低 40dB 丢」拦不住 → 生出 11 个假音符（E2/C2/F#2…）。处理：丢掉 start<49s 的；30dB 过滤后 2021 留 419 个、2007 留 489 个。
6. **2007 版低音区 pyin 掉八度**：C2/D2（118.2/118.4s，65/73Hz）、F2（37/45/128.9s）——女声不可能；上下文是 G4→低音的急坠。**张力曲线的个别峰受影响**（2007 的 5s .48 等）。
7. **和弦探针被鼓污染**：2007 mix 的 key 只有 0.403（乱猜 C major）；换 other 轨 → 0.925 F major。以后 **key 用 other（或 instrumental）轨，不用 mix**。
8. 新加的**颤音检测不可靠**（vib_ext 上千 cents，把滑音当颤音）→ 这轮弃用；只有 vib_n/rate 也先别信。
9. watch.py `sub` 说「没有字幕」是预期（AI 字幕也没给）；**烧录字幕在画面里**（帧里能看到），ASR 能对上。
10. faster-whisper：缓存 `~/.cache/huggingface/hub/models--Systran--faster-whisper-small` 缺 model.bin → 用 `HF_ENDPOINT=https://hf-mirror.com` 补下；watch.py 的 MODEL 路径（`_看视频实验3\_models\faster-whisper-small`）不存在 → 写了 `_看视频实验4\_asr_bili.py`（ffmpeg 解 16k f32 → numpy → faster-whisper small，CPU）。ASR 会把人名/歌名听错（尹松→影松、宇多田光→语多天光）——以画面烧录字幕为准。
11. 读 ASR txt 要用 UTF-8（`Get-Content -Encoding UTF8`），不然 PowerShell 5.1 默认按 GBK 读 → 全乱码。

## 产出

- `docs\听后感-04-Beautiful World-2007-vs-DaCapo.md`
- `新歌\`（bw2007/bw2021 音频、sep、out_bw2007/out_bw2021/out_ab、脚本 run_sep.ps1 / run_analyze.py / run_xinhu_sep.ps1 / run_xinhu_analyze.py、歌词）
- `_看视频实验4\work\BV19LWy6VEX1\`（asr_bv.json/txt、frames、sheets、180s 音频=试看）
- 新脚本：`prototype\_space_list.py`、`_vid_info.py`、`_vid_access.py`、`13_vocal_ab.py`、`14_key_compare.py`、`15_song_card.py`；`_看视频实验4\_asr_bili.py`

## 下一步

1. 《心湖》分离 → 分析 → 写 `docs\听后感-05-心湖.md`（**先写，不看视频**）
2. 下 BV1L34J6DEh7 视频（ffprobe 查时长！）→ ASR + 帧 + 字幕 → 看她的点评 → 写 `docs\对比-01-钢琴奶奶-心湖.md`
3. 更新备忘录 / 投送内容
