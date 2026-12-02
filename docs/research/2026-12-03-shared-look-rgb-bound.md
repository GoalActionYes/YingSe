# 库外调色的主要误差仍可由全局映射表达

2026-12-03。对 REPID 两个真实暖调方向、LUTBench 六个暖冷方向、两个固定表无损对照做实际离线出片。十个方向都能构造一张按 RGB 查表的映射，把参考和目标的登记误差同时压到既有 3 RGB8 线以下。构造时允许读取目标答案。双人暖调的浅色区只有 0.86% 的像素可在参考找到完全相同的 RGB。这批材料支持优先测量未见浅色的推断能力。[事前协议](../../experimental/adaptive-reference-20261113/shared-look-rgb-bound-protocol.md)

## 从已保存的成片得到什么

每个方向有一张参考与一张异场景目标。在参考和目标各自完成 80% 合成后的编码 RGB8 域，规定完全相同的输入 RGB 只能得到一个输出 RGB。对每个颜色的三个通道求中位数，并限制到旧的 80% 合成可达范围。参考和目标先各算自己的平均绝对误差，再等权。另做一张优先保住参考最低误差、再尽量贴近目标的成片。所有严格定义都按当前解码和取整使用，十个方向各自可用不同的映射。

| 方向 | 目标整图与参考共有色像素 | 整图联合最小误差 | 参考优先后目标误差 |
| --- | ---: | ---: | ---: |
| REPID 目标 0804 | 13.48% | 0.185 | 0.163 |
| REPID 目标 1831 | 25.54% | 0.185 | 0.271 |
| LUTBench 双人暖调 | 4.69% | 0.338 | 0.391 |
| LUTBench 双人冷调 | 4.69% | 0.349 | 0.378 |
| LUTBench 街景暖／冷 | 1.59% | 0.561／0.565 | 0.339／0.367 |
| LUTBench 山水暖／冷 | 9.87% | 0.560／0.544 | 0.888／0.864 |
| MIT／Gros 无损固定暖调 | 84.49%／30.10% | 0／0 | 0／0 |

单位为 RGB8 MAE。所有可评分区域的等权最低误差均低于 3。双人暖调参考优先图的两处脸部误差为 0.730、0.519，浅色区为 0.129。两张无损固定表参考和目标均逐像素匹配期待输出，作为计算正对照。可见效果保存在本机图板。[双人暖调本机成片](../../outputs/adaptive-reference-20261113/shared-look-rgb-bound-a/portrait-warm/comparison.png) · [库外试验原记录](2026-12-03-paired-look-basis.md)

## 参考能告诉我们的范围

双人暖调的浅色区共有颜色占 0.86%，左脸与右脸各约 2.5%。离线图在参考未出现的颜色上允许直接读取目标答案，这些像素占浅色区的 99% 以上。单凭此图能通过，只能确认当前已解码样例的输出能力。要从真实参考估计可用的映射，还需处理参考缺少的颜色与明暗组合。发布图为论文缩图，重采样可能改变 RGB 键及冲突比例。已有三个场景不能外推到所有人像。

在原有三次出片上，即使把所有共有颜色像素直接改成作者答案，双人暖调的浅色区误差仍至少 **5.094 RGB8**，两处脸部误差分别至少 3.755、3.518。双人冷调的对应最低误差为 3.007、3.685、3.980。计算只把旧成片的未见色误差分摊到全部登记测区，给予共有区域的误差为零。这排除了只改完全相同颜色的修补法。相邻颜色、跨场景参数和光照的额外信息仍待测试。上轮色表组合在参考一侧已失败，本轮的目标侧覆盖结果无法替代其拟合原因。

EGM 复核后明确，联合绝对误差的参考侧使用整图。此前实际调色拟合的参考准入使用棋盘留出格，并在目标强度合成前检查，两者口径不同。本轮没有据此宣称过了旧的自动拟合准入。每色相同损失时，等权图使用最低可达中位数，参考优先图在原参考最优整数区间里选贴近目标的最小中位数。固定 80% 合成的单通道输出可达整数范围是 `round(x/5)` 到 `round(x/5)+204`。对照使用前轮固定素材和精确原色，还没有产品、独立图片、人评或视频的阶段通过结果。

## 复现

使用本机已归档的三套配对。目标答案按原有记录读取，照片、生成图和运行环境留本机。

两遍用时 22.39、22.22 秒，第二遍反转案例顺序。51 份文件逐件同哈希。逐色检查两个可行方向的绝对误差增量，独立核对 14,215,671 个颜色通道最优条件和 114 个实际图像区域评分。数值 SHA-256 为 `ff2ca9be29c0c04aa51d0df6ecce0f3b1b24b49be5a00e3eeba95ebfe6d7bf0b`。 [数值摘要](2026-12-03-shared-look-rgb-bound-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$python = './.tools/adaptive-env/Scripts/python.exe'
$root = 'experimental/adaptive-reference-20261113'
$a = "$base/shared-look-rgb-bound-check-a"
$b = "$base/shared-look-rgb-bound-check-b"
& $python "$root/probe_shared_look_rgb_bound.py" $base $a
& $python "$root/probe_shared_look_rgb_bound.py" $base $b --reverse
& $python "$root/verify_shared_look_rgb_bound.py" $base $a $b "$base/shared-look-rgb-bound-check.json"
~~~
