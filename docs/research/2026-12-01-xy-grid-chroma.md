# 去掉位置相关的色度变化仍未解决跨场景人像偏色

13 号在两组实拍换灯里对白幕的总体影响比稳定 1.3 小，对脸颊的色度影响却更大。本轮检查减少网格中依赖画面位置的颜色变化，能否解决这部分问题。用冻结 13 号重放校验旧成片，沿网格 XY 取均值，每个引导深度层保留一套系数。仍按原目标像素渲染和混合强度，从均值网格成片取色度，并逐像素沿用 13 号的亮度。没有调整强度或引入人脸蒙版。 [前一轮实际对照](2026-12-01-portrait-product-comparison.md) · [事前协议](../../experimental/adaptive-reference-20261113/xy-grid-chroma-protocol.md)

## 换灯引起的变化下降，肤色仍偏离原图

| 固定两灯档 | 测区 | 原 13 号换灯色度差 | 均值网格换灯色度差 | 降幅 |
| --- | --- | ---: | ---: | ---: |
| Gros 3-from-2 | 左颊 | 11.10 | 10.03 | 9.6% |
| Gros 3-from-2 | 右颊 | 12.29 | 10.64 | 13.4% |
| Gros 4-from-3 | 左颊 | 12.74 | 10.76 | 15.6% |
| Gros 4-from-3 | 右颊 | 19.05 | 17.54 | 7.9% |

单位为 RGB8，按 `R−Y′` 和 `B−Y′` 的绝对差平均。四处都未到事前规定的 25% 降幅。两组的脸颊和白幕在两档灯下均无需做末步色域压缩，脸颊的上述差值在换回原亮度前后相同到三位小数。原均值网格渲染仍包含模型自己的裁切与量化。该比较说明完整替换的净变化，不能据此把原模型的偏色拆成各路径贡献。

第一组右颊在未编辑冷灯参考下，相对目标原图的 RGB 误差由 9.63 升至 15.42。两档输出之间更接近，单张却可能更偏离原色。白幕色度变化也有增有减。前一轮的两组实拍包含相机白平衡等变量，本轮不把差异归为单一灯具效应。 [本机人像对照](../../outputs/adaptive-reference-20261113/xy-grid-chroma-a/workbench/skin/3-from-2/comparison.png) · [完整复算摘要](2026-12-01-xy-grid-chroma-evidence.json)

## 弱暖调保留，完整风格未通过

作者所选暖调在三处脸颊的红减蓝增量由 `+3、+4、+4` 变为 `+4、+4、+3`，按原有暖色保留规则通过。共同有效像素和原 13 号固定有效像素的覆盖率均为 100%，归一线性红蓝份额变化同向。 [本机作者暖调对照](../../outputs/adaptive-reference-20261113/xy-grid-chroma-a/authored/gros.png)

统一工作台的 20 个组合没有一个完整通过。7 个单项从未通过转为通过，20 个此前通过的单项退化，涵盖 Film B、暖肤、暖墙和无人场景。其中 Film B 的 03-from-02 暖灯右颊，预期风格幅度由 78.6% 降至 71.7%，误差由 1.16 增至 3.23 RGB8，越过两个原门槛。结束这套位置均值替换。后续要在普通参考中取得能区分拍摄色与有意改色的新证据，继续用真实换灯、作者暖调和已有联合门槛检验。 [该例原 13 号成片](../../outputs/adaptive-reference-20261113/warmth-development-workbench-b/13/cases/film/03-from-02/warm-on.png) · [该例候选成片](../../outputs/adaptive-reference-20261113/xy-grid-chroma-a/workbench/film/03-from-02/warm-on.png) · [既有混合边界](2026-11-21-gros-render-blend-bound.md)

## 验证与复现

两遍用时约 71.34 秒和 67.99 秒，100 份文件逐件同哈希。84 张原尺寸候选均先逐像素复现对应旧成片，8 项同图保持。独立读回所有新旧 PNG，核对 RGB 平均变化和亮度保留，最大逐像素 Y′ 差为 0.4998 RGB8。同时复算两组脸颊与白幕色差和三处作者暖调。统一工作台已有 4 项测试通过。EGM 复核补上色域压缩和固定有效区的读数。本轮是开发候选比较，彩色产品接入、独立图片、人评和视频仍待过线候选。完整图片和原始回执留本机。 [诊断脚本](../../experimental/adaptive-reference-20261113/probe_xy_grid_chroma.py) · [独立复核](../../experimental/adaptive-reference-20261113/verify_xy_grid_chroma.py)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_xy_grid_chroma.py $base "$base/xy-grid-chroma-new-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_xy_grid_chroma.py $base "$base/xy-grid-chroma-new-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_xy_grid_chroma.py $base "$base/xy-grid-chroma-new-a" "$base/xy-grid-chroma-new-b" "$base/xy-grid-chroma-new-audit.json"
~~~
