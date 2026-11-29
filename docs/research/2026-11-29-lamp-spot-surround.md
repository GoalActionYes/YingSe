# 只保留周围受光，复现两组换灯成片，另外两组有明显差别

这轮把真实参考的换灯变化拆成灯斑和周围，在 13 号工作台上分别导出。MIT 复印室和 Beyond RGB 场景只保留周围变化，就能复现完整换灯成片。FAU 的狮子和杯子不同，单留哪一部分都不能复现大多数测区。预设要求至少三组复现才将周围作为首要处理对象，本轮只有两组。没有依据把忽略周围当成统一修法。[事前协议](../../experimental/adaptive-reference-20261113/lamp-spot-surround-protocol.md) · [复印室参考实际成片](../../outputs/adaptive-reference-20261113/lamp-spot-surround-a/wall/mit/gros-2/comparison.png) · [杯子反例](../../outputs/adaptive-reference-20261113/lamp-spot-surround-a/fau/bmug_w_b-w_r/gros-2/comparison.png)

## 怎样只改一部分

复用上轮四个实际换灯配对。在原缩图掩膜的网格上向外羽化 3 像素。它的最长边为 256 且保留宽高比，随后将权重上采样到原始尺寸。灯斑参考只加入羽化权重覆盖的一份真实换灯差，周围参考加入剩下的差。两份经过取整的 RGB8 逐像素互补，合起来等于原基准图加完整换灯图。灯位、图中物体及相机画面沿用上轮，拆分中保留真实的亮度、色度和阴影变化。四种参考各自按普通 API 导入，以固定 80% 强度和同一检查点出片。没有向工作台提交掩膜或分区标签。[输入身份与上次实际换灯](2026-11-29-coincident-light-edit.md)

## 分区结果

压力区指完整换灯相对参考基准造成的成片差大于 3 RGB8。复现要求带符号投影至少 0.75，另一部分投影绝对值至多 0.25，且单独出片到完整换灯及两部分的交互残差都至多 1 RGB8。投影用测区所有像素和通道与完整换灯差做内积后除以完整换灯差的平方和。以下保留全部 88 个登记测区的原规则。五个目标被各参考组共用，计数用于开发比较。

| 实拍参考 | 灯斑占整图换灯差绝对量 | 周围重现／压力区 | 灯斑重现／压力区 | 周围成片对全换灯最大差，RGB8 | 最大交互残差，RGB8 |
| --- | ---: | ---: | ---: | ---: | ---: |
| MIT 复印室 | 0.38% | 20／20 | 0／20 | 0.07 | 0.23 |
| Beyond RGB | 0.42% | 21／21 | 0／21 | 0.15 | 0.16 |
| FAU 狮子 | 2.82% | 1／21 | 0／21 | 4.60 | 0.85 |
| FAU 杯子 | 11.14% | 0／21 | 0／21 | 2.70 | 3.58 |

前两组移除灯斑后，真正送入网格模型的三个全图颜色直方图与完整换灯极接近。按总变差距离计，任一颜色通道的差均小于 0.0015。杯子的周围参考虽然仍有 0.705–0.936 的全换灯输出投影，右侧白幕的交互残差达 3.58 RGB8。这个残差意味着两边分开跑后相加，无法得到完整换灯成片。灯斑大小和变化量在四组间不同，结果无法证明同等幅度下模型更偏爱周围。[输入面积、逐通道差及成片计算](2026-11-29-lamp-spot-surround-evidence.json)

83 个压力区中，完整换灯让 36 个测区离目标原图更远，也让 47 个测区更接近原图。基准和完整换灯各自离目标原图的误差在全部 88 个测区仍超过 3 RGB8。单纯压低换灯响应无法消除基准偏色，有时还会撤掉原本已向正确方向变化的部分。[浅墙成片](../../outputs/adaptive-reference-20261113/lamp-spot-surround-a/wall/beyond_rgb/wildrelight-wall/comparison.png) · [FAU 狮子成片](../../outputs/adaptive-reference-20261113/lamp-spot-surround-a/fau/lion_w_b-w_r/gros-3/comparison.png)

## EGM 复核与下一步

EGM 指出 13 号的普通 API 在条件满足时可改走同画面拟合，不能只凭模型源码把成片归因于全图颜色统计。以参考和目标字节哈希匹配已保存的分析记录，核对早先 60 个跨图输入和本轮 80 个跨图输入，全部使用空间网格，未接受同画面对齐替代。两批同图各 20 个保持。对于确实走网格的输入，参考图经 256×256 的方形分析尺寸处理，再传入全图 Y、Cb、Cr 的分通道直方图。它不会看到本次使用的灯斑掩膜。原尺寸互补参考在缩图取整和直方图分桶后有少量加和偏差，数值随报告保留。去掉可能与其他框重叠的范围外测区，或改为以目标为单位计数，符合周围推断的仍只有 MIT 和 Beyond RGB 两组。这两项是事后核对，原判定规则保留。[实际分析路径](../../experimental/adaptive-reference-20261113/spatial_store.py#L83) · [网格输入](../../experimental/adaptive-reference-20261113/spatial_render.py#L67) · [复核数值](2026-11-29-lamp-spot-surround-evidence.json)

停止把去掉参考周围或减少全图响应作为统一修法。续做候选需要能从普通参考中取得超出全图颜色计数的线索，并在同一次实际成片验证中同时降低参考基准偏色和换灯串色。暖墙、暖肤和 Film B 继续作为已登记正例，逐区看原定的响应幅度与误差，避免旧联合通过率为零掩盖进一步退化。本轮四组灯斑没有对应到目标材质，仅用于开发串色诊断。未改软件、未用新素材训练，独立画质、真人评价和完整视频仍待合格候选。[暖墙正例](2026-11-24-matched-wall-warmth-workbench.md) · [暖肤正例](2026-11-22-gros-local-editor-channel.md) · [Film B 完整实测](2026-11-21-gros-film-b-cross.md) · [直接扣全图偏移的反例](2026-11-29-grade-drift-removal.md)

## 复现

两遍用时约 98 秒和 100 秒。156 张 PNG 及 3 份 JSON 逐字节一致，工作台临时状态及独立复核摘要除外。参考基准、真实换灯与同图的 60 张导出也与上一轮逐字节一致。第二遍在第一次计算登记区前核对了全部 100 张输出哈希。独立从保存的参考和输出复算 RGB8 加和、同图、88 个分区差和带符号投影。可从 `session/mappings` 以目标与参考哈希定位分析记录，并在 `diagnostics.certified_aligned` 复查路径。原始结果 SHA-256 为 `97b047fefdbdea73ecb11e863667a380ce90ba03c0da79028fb237f57e64579d`。报告及数值随代码提交，完整照片和本机环境留存本地。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_lamp_spot_surround.py $base "$base/lamp-spot-surround-new"
~~~
