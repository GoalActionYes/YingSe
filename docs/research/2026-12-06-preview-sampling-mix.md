# 优先取颜色平稳处，可信小参考的四个重放方向均过线

有可信参考前图时，上一轮长边 256 的配对能还原四个跨场景方向中的三个。室外人像的右脸颊仍差 3.40 RGB8，超过 3.00 门槛。本轮检验缩图中的颜色混合是否影响拟合。只改变每个粗 RGB 分箱内的训练像素，比较等距取样与优先取周围颜色变化较小的像素。两臂同分辨率、同颜色分箱样本数、同一棋盘留出和同一三次颜色映射，目标出片均使用 80% 强度。 [事前协议](../../experimental/adaptive-reference-20261113/preview-sampling-mix-protocol.md) · [既有小参考](2026-12-06-camera-preview-paired-edit.md) · [本机前后成片](../../outputs/adaptive-reference-20261113/preview-sampling-mix-20261206-a/compare.png)

| 目标与测区 | 13 号普通双图 | 完整参考前后 | 原 256 全部训练格 | 同量等距 | 同量低变化 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gold 200 室内浅墙 | 18.08 | 1.61 | 2.09 | 2.14 | 1.74 |
| Gold 200 室外右颊 | 25.10 | 2.09 | 3.40 | 3.52 | 1.93 |
| REPID 0804 脸部 | 8.90 | 0.66 | 0.61 | 0.58 | 0.82 |
| REPID 1831 脸部 | 8.54 | 0.47 | 0.49 | 0.49 | 0.48 |
| 完整通过方向 | 0／4 | 4／4 | 3／4 | 3／4 | 4／4 |

误差以目标的有意编辑预期成片为基准，单位为 RGB8 MAE。室外右颊的风格幅度从原 256 参考的 89.9% 恢复到 101.5%。同量等距臂为 89.5%。低变化臂未让任何原先通过的方向掉线。原 256 参考相比，本轮最大的分项退化是 0.267 RGB8，仍在预设的 0.5 范围内。REPID 0804 的脸部由 0.61 升至 0.82，保留为代价。八张未编辑参考成片逐像素保持原目标。

分箱一致使比较可以排除粗 RGB 覆盖和训练总量的差异。室外人像的参考所选像素，其像素与八码邻域的平均绝对差从等距臂的 3.84 降至 0.90 RGB8。该条件也会改变分箱内的细颜色分布。拟合还会按输出通道裁切过滤点，数值报告保留了两臂各通道的实际用量。因此本轮支持低变化选点在这批可信小参考上有效，但没有单独证明缩图混色是全部原因。 [测区、留出误差和选点摘要](2026-12-06-preview-sampling-mix-evidence.json)

这四组为已使用的两个作者开发来源，参考前图都来自同一显影流程。下一次扩展应固定选点规则，用不同拍摄原片和编辑器生成的可信前图检验收益与失败，尤其是 JPEG 分享后仍有位置差或颜色差的情形。普通双图还需找到可信编辑线索，独立画质、真人自然评价及视频验收沿用原门槛。

## 复验

正序和反序各输出 16 张成片、1 张对照图和 1 份报告，18 个文件逐件一致。从实际 PNG 独立复算 120 项测区误差及可测风格投影，核对全部 8 个取样列表、颜色分箱和纹理读数。4 项既有工作台评分测试通过。原文件与完整成片留在本机。

复用既有成片、原图和工作台环境。运行时使用新目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& .tools/adaptive-env/Scripts/python.exe -X utf8 -W 'error::RuntimeWarning' "$r/probe_preview_sampling_mix.py" $b "$b/preview-sampling-mix-repro-a"
& .tools/adaptive-env/Scripts/python.exe -X utf8 -W 'error::RuntimeWarning' "$r/probe_preview_sampling_mix.py" $b "$b/preview-sampling-mix-repro-b" --reverse
~~~
