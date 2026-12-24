# 试错记录 13 · 2026-12-22 10:31 · drumsep（鼓再拆）—— 崩了

**命令**（`Music-Source-Separation-Training-main\inference.py`）：
`--model_type htdemucs --config_path configs\config_drumsep.yaml --start_check_point sep\models\model_drumsep.th`
输入 = htdemucs6s 的 drums 轨（《海底》250s 立体声 44.1k）

**结果**：跑了约 13 分钟（CPU 668s、显存 7.87/8.2 GB、GPU 100%）→
`RuntimeError: cuFFT error: CUFFT_INTERNAL_ERROR`（在 `th.istft(z, …)` 处），**没出任何产物**。

**判断**：显存贴顶（8.2 GB 卡），htdemucs 4 输出的鼓模型 + 250s 整首 → cuFFT 崩（疑似 OOM/显存碎片，不是配置错）。

**下一步试法**：
1. 换一首**真的有鼓**的歌（《海底》鼓本来就几乎没声，−42 dB）：先 htdemucs 拆出 drums → 截一小段（30–60s）再跑 drumsep；
2. 或先跑短的、把片段变短；
3. 再不行就 `--force_cpu`（会很慢）或改 chunk。
