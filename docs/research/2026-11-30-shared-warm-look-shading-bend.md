# 明暗轨迹的弯曲在普通参考中缺少足够测量支持

把同一张 `golden-hour` 表用于 MIT、Gros 和 Beyond RGB 各自的两张真实灯档，检验能否仅凭普通双图，在另一拍摄来源判断全局暖调开关。24 张参考（12 个状态及各自的 JPEG）没有一张达到事前规定的 64 条有效轨迹。MIT 和 Gros 两次留源校准均缺测，所有诊断输出回退到 13 号。结束这条固定读数，无训练或软件接入。[事前协议](../../experimental/adaptive-reference-20261113/shared-warm-look-shading-bend-protocol.md) · [读数与哈希](2026-11-30-shared-warm-look-shading-bend-evidence.json)

## 为什么测这条线索

上一轮已找到共同全局配方。它在 MIT 复印室左墙和 Gros 人像右白幕的局部颜色变化，与各自真实换灯方向及强度足够接近。Beyond RGB 的方向通过，幅度比 0.732，仍是边界反例。三个来源都固定这张表，以同一目标图比较两灯两开关。不会因来源改变而换配方。[共同表的单独准入记录](2026-11-30-global-warm-light-look-overlap.md)

旧试验比的是明暗和色度边缘是否同向。这里看连续三块在标准 sRGB 逆变换后的 RGB 三维空间里是否共线。中间点偏离首尾连线的距离，除以首尾距离，衡量一段颜色轨迹的弯曲。固定表面且一个照明混合系数变化时，线性成像可得到直线。实际场景中多路灯可分别变化，表面、反光和机内曲线也会影响此读数。合成直线、固定方向混光和离线垂直偏移只验证公式。普通参考的读数使用全图自动块，不读配对原片、灯档、表、测区或目标效果。位置质量及有效支持由每张输入自行计算。[旧边缘方向结果](2026-11-21-capture-edge-alignment.md) · [过去的高光线交点假设](2026-11-18-highlight-consensus.md)

## 首遍有效轨迹及原尺寸输出

| 来源 | 目标原图上的条数 | 四张 PNG 参考的最少至最多 | 四张 JPEG 参考的最少至最多 |
| --- | ---: | ---: | ---: |
| MIT | 144 | 4–42 | 4–40 |
| Gros | 50 | 15–19 | 15–19 |
| Beyond RGB | 32 | 30–55 | 35–39 |

两次留源校准均因参考缺测退出，Gros 目标也缺测。固定目标描述值相减只会使该来源的读数整体平移，不能让某一来源内部变得更可分。这里也没有有效阈值来检验跨来源的目标归一化作用或 JPEG 稳健性。

EGM 复核后按原筛选条件独立重算同一位置的轨迹，并查看每项筛选对样本支持的影响。以换灯且未编辑 PNG 为例，平滑性是三组素材中单独排除最多轨迹的条件。只做计数核查时，若不计平滑性，MIT、Gros、Beyond RGB 的有效数从 4、15、30 分别变成 282、65、426。这只说明亮度连续和平滑难以同时满足。实际保留的共同位置上，MIT 两灯档中位弯曲变化为 +0.0079、+0.0107，Gros 为 −0.0021、+0.0051，且每档只含 4–34 条。方向在不同条件下并不一致。这些补充数值未用来放宽匹配条件或执行新的分类。

13 号保存了常规入口导出的 24 张原尺寸成片。MIT 目标左墙的 PNG 在未编辑参考下偏离目标 12.83 和 15.68 RGB8，有意暖色只达到预期的 59% 和 64%。Gros 右脸颊仍有 9.63 和 4.86 RGB8 的关态偏差，且只达到共享配方预期风格的 55% 和 63%。诊断分支仅用于展示闭集线索错判的后果，其中「识别开启」理论上会直接使用已知配方。实际所有分支都因缺测退回相同的 13 号图片。同图检查只覆盖 13 号，三个不同目标逐像素保持，结果里的 `same_image` 记的是这一项。[MIT 对照图](../../outputs/adaptive-reference-20261113/shared-warm-look-shading-bend-a/comparisons/mit/png/comparison.png) · [Gros 对照图](../../outputs/adaptive-reference-20261113/shared-warm-look-shading-bend-a/comparisons/gros/png/comparison.png)

## 接续依据

两套来源的共同暖调继续作为开发对照。当前的几何统计无法为普通照片提供有足够覆盖的触发条件，暂不尝试以降低平滑门槛或减少最低样本数恢复这条路线。下一步需要能实际覆盖肤色与中性色、且能用真实拍摄和有意编辑分别验证的观测线索。共同配方成片提供了明确的成像对照，作者有意调色的实际独立来源与正式图片、真人和视频验收仍待取得。

## 复现

两遍机器用时 90.69 和 111.64 秒。86 张 PNG、12 张 JPEG 和四份 JSON 共 102 个文件逐字节一致。独立逐块重算 27 张输入的轨迹计数和有定义的统计值，并核对 32 份诊断导出的哈希均与对应 13 号成片一致。现有四项工作台评分测试通过。

从项目根目录使用现有研究环境，沿用上轮固定 OpenStill 数据。保持目标输入、配方、解码及原尺寸导出不变。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_shared_warm_look_shading_bend.py $base "$base/openstill-look-intake-source" "$base/shared-warm-look-shading-bend-new"
~~~

目录内的 `inputs.json` 在两个阈值生成前保存图像身份与特征。先落盘 `readout.json` 和真实出片回执 `exports.json`，再生成目标开态并评分。照片、对照板、完整运行目录与环境留本机。
