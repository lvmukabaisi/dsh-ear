# 试错记录 14 · 2026-12-22 10:36 · drumsep 成了（换个有鼓的歌 + 截短）

## 经过
1. 《海底》的 drumsep（250s 整首、htdemucs6s 的 drums 轨）：跑了 13 分钟 → `RuntimeError: cuFFT error: CUFFT_INTERNAL_ERROR`（显存 7.87/8.2GB，贴顶），无产物。
2. 换**真的有鼓**的歌：《光年之外》（邓紫棋，235.5s，m4a→44.1k 立体声）——因为《海底》鼓本身就几乎没声（drums 轨 −42.7 dB）。
3. `htdemucs`（4 轨）先拆《光年之外》→ `msst_htdemucs4_guangnian\guangnian\{drums,bass,other,vocals}.wav`（87.9s）。
4. 截 drums **40–85s（45 秒）** → drumsep（`config_drumsep.yaml` + `model_drumsep.th`，htdemucs）→ **175 秒，exit 0**。
5. 产物：`out_混音\msst_drumsep_gn\drums\{kick,snare,toms,cymbals}.wav`

## 能量（45 秒段）
| 轨 | dB |
|---|---|
| kick | −18.8 |
| snare | −23.9 |
| toms | −38.9 |
| cymbals | −44.0 |

→ 鼓真的被拆成了 4 件（底鼓最响、军鼓其次，桶鼓/镲弱）。

## 知道了
- 「拆到底层」现在能走：**混音 → htdemucs 4/6 轨 → drums → kick/snare/toms/cymbals**（四层）。
- **8GB 显存跑 drumsep 只能短段**（≤ ~45–60s），整首 250s 会 cuFFT 崩。
- drumsep 的「鼓」输入要是真鼓（《海底》没鼓，白拆）。
- 下一层还能做：别的乐器（钢琴/吉他/贝斯）没找到「再拆」的模型；这首《光年之外》4 轨已出，可看贝斯/其他。
