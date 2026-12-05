# 广色域参考的颜色截断会改变成片，修正后收益不一致

2026 年 12 月 5 日。用 13 号正常工作台出片。只改变 ProPhoto RGB 参考缩入 sRGB 的方法，实测 **1 个开发内容组达到预设改善、2 个退化**，未达到推进条件。两遍结果和每遍 32 张原尺寸成片逐字节一致。保留 13 号现有参考解码和模型。 [事前协议](../../experimental/adaptive-reference-20261113/reference-import-gamut-protocol.md) · [完整数值与成片指纹](2026-12-05-reference-import-gamut-evidence.json) · [三组本机成片对照](../../outputs/adaptive-reference-20261113/reference-import-gamut-a/compare.png)

## 为什么查这一段

13 号已经按文件 ICC 读取参考。即使正确使用 ICC，照片中超出 sRGB 的颜色仍要处理。逐通道截断既改变饱和度，也可能改变亮度和色彩方向。考虑到 13 号会从整张参考统计颜色，截断集中在大面积背景时，可能影响另一张目标中的白墙或肤色。本轮让实际越界像素先按固定规则向同亮度灰轴收回，其余像素逐码沿用原解码。目标输入、空间模型、80% 强度、默认手调和普通成片路径保持一致。 [ICC 识别旧对照](2026-11-20-reference-icc-invariance.md) · [目标渲染限域旧对照](2026-12-04-preclip-direction-gamut.md) · [W3C 关于截断的讨论](https://www.w3.org/Graphics/Color/Workshop/slides/talk/lilley)

## 成片里发生了什么

开发集来自此前已消费的 TST100K 同目标多参考队列。选取五个含 ProPhoto RGB 参考的目标组，共十个广色域条件，以及三个预先排序选出的普通参考组。八个广色域条件有至少 1% 的显著越界像素，范围为 1.71% 至 81.27%，另两个未检测到显著越界。独立浮点转换的硬截断与原 ICC 结果的 P99 最大差 1 RGB8，低于预设上限 2。六个普通参考条件逐像素一致。 [原数据及配对口径](2026-11-13-multiref-study.md)

| 开发例 | 现有到候选，RGB8 | 判断 |
| --- | --- | --- |
| 02400 · 黄色背景人像参考 | 近中性色误差 18.63 → 18.02，全图误差减少 0.47，两参考差分误差 13.75 → 13.34 | 达到该组改善线。近中性色有效测区为 271 像素，原始误差仍明显。 |
| 01919 · 海浪参考调白色房屋 | 近中性色误差 20.08 → 19.17，全图误差增加 0.99，两参考差分误差 16.06 → 18.73 | 少数浅色像素改善，整体和换参考响应退化。 |
| 03286 · 暖色街道参考 | 近中性色误差 4.35 → 6.13，全图误差增加 1.14，两参考差分误差 19.25 → 20.53 | 近中性色与两项风格检查均退化。 |
| 01275 · 其一参考存在越界 | 该条件全图误差减少 2.11，两参考差分误差 29.37 → 27.46 | 当前色彩目标中没有足够的近中性色，记作缺测。 |
| 03282 · 另两个广色域条件 | 两参考差分误差 18.45 → 18.22，有测区的条件近中性色误差 5.36 → 5.24 | 变化低于推进门槛。 |

近中性色测区按目标与离线预期的颜色筛选，不能代表人工标出的人脸和墙。越界比例只能说明原来有多少参考颜色在转换时丢失，不能判断修正后会不会保住整体风格。此测试否定把固定的灰轴压缩作为当前偏色主路线。开发结果不外推到缺少广色域信息的普通 sRGB 参考，也不据此改变独立验收或默认软件。

## 复现

依次正序和逆序执行，实测 25.99 秒、25.67 秒。独立复核两遍各 32 张 PNG 的 SHA-256 并逐字节比较数值摘要。原色彩准备和空间工作台的 11 项现有单元测试通过。媒体和本机对照留在输出目录。LittleCMS 动态库复用本机工作区运行时的 Poppler 依赖，其哈希在探针中核对。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$lcms = Join-Path (Split-Path (Get-Command pdftoppm).Source) 'lcms2.dll'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_reference_import_gamut.py" "$b/tst100k/cohort-multiref-v1" "$b/reference-import-gamut-repro-a" --lcms $lcms
& $py -X utf8 "$r/probe_reference_import_gamut.py" "$b/tst100k/cohort-multiref-v1" "$b/reference-import-gamut-repro-b" --lcms $lcms --reverse
& $py -X utf8 -m unittest test_triplet_color test_spatial_store
~~~
