# 去掉整体色偏后，颜色分布仍未识别同款暖调

2026-12-03。用 MIT 复印室和 Gros 人像的两组实拍换灯及同款 `golden-hour` 编辑作为开发对照。逐张计算线性 RGB 的红绿、蓝绿色比分位数，比较保留绝对位置和各自减中位数两种读法。候选在合成通道增益控制下的最大变化为 2.22×10⁻¹⁶。真实对照的跨来源识别为 **8／16**，与绝对色比对照相同，四个成片组合全部未通过。[事前协议](../../experimental/adaptive-reference-20261113/centered-chroma-quantiles-protocol.md) · [既有匹配照明及成片](2026-11-30-global-warm-light-look-overlap.md)

## 两类错误在成片上的表现

- MIT 的八个状态都被判断为有意调色。四个未调参考也使目标加暖。PNG 中误触发时，目标左墙、右墙分别偏离原图 6.97 和 7.62 RGB8。
- Gros 的基础灯两种参考都被判为未调，离线候选跳过了有意暖色。PNG 的另一档灯下两张参考都被判断为有意调色，实际只换灯的参考也把左、右脸颊调偏 6.98 和 6.95 RGB8。JPEG 副本的四个状态又全被判断为未调。总数相同包含了不同的误调和漏调。[本机 Gros 逐状态五列对照](../../outputs/adaptive-reference-20261113/centered-chroma-quantiles-a/gros/png/compare.png) · [本机 MIT 对照](../../outputs/adaptive-reference-20261113/centered-chroma-quantiles-a/mit/png/compare.png)

| 方法 | PNG＋JPEG 判断正确 | 完整成片组合 |
| --- | ---: | ---: |
| 原 13 号 | — | 0／4 |
| 13 号统一减半 | — | 0／4 |
| 绝对颜色分布，固定色表开关 | 8／16 | 0／4 |
| 去中心颜色分布，固定色表开关 | 8／16 | 0／4 |

完整组合包括两种照明下的底色误差、出片稳定性、有意暖调响应和开态绝对误差。参考图单独进入分类，空间测区与目标预期只用于离线计分。判为开启后，用已有的正确固定色表实际作用于目标图，强度 80%。正例开态接近期望的前提是系统从已知闭集调用预先给定的色表。成片由两臂各实际输出，能区分同款是否开启仍失败。本轮停止去中心分位数这套方法，不调整分位点或训练补分。普通两图自主估计、画质候选和软件交付状态见当前进度。

## 验证和复现

两遍机器用时分别为 55.5 和 55.4 秒。每遍保存 32 张原尺寸候选 PNG、四张并排图以及两份 JSON。两遍 38 个文件逐项同哈希。独立重读 16 张参考，以排序和线性插值重算分位数，并核对 32 个判断与其实际保存图逐像素符合预定的渲染路径。四个同图渲染分支检查全部逐像素保留目标。报告 SHA-256 为 `7b6b435036768ff4213faebae7df75e5ff29089ede299c1f254800773b869a72`。没有新增下载、训练或产品文件。照片与成片保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_centered_chroma_quantiles.py $base "$base/shared-warm-look-shading-bend-a" "$base/openstill-look-intake-source" "$base/centered-chroma-quantiles-check"
~~~
