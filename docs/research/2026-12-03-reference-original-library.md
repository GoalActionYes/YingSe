# 自动匹配参考原片能改善出片，两个暖调控制仍不足

2026-12-03。在五张已有开发原片的小目录中，用参考图的结构自动寻找其未编辑版本，再用现有三次颜色映射，给不同场景的目标出片。六个有意暖调正例中，四个满足所有既定画质条件。四个只换灯的参考都进了结构匹配，留出误差超线后回到了 13 号。未经后期的 JPEG 重编码也可能触发调色，且换灯再加暖的四张全部回退。当前实现收尾，保留出片和取舍依据。[事前协议](../../experimental/adaptive-reference-20261113/reference-original-library-protocol.md)

## 可以实际看到的变化

比较在相同目标、相同参考和 80% 强度下进行。REPID 用真实发布的原版和正 25 成片，复印室和 Gros 用相同登记的 `golden-hour` 固定操作。表中误差为整图的 RGB8 平均绝对误差。响应把候选相对目标原图的逐像素 RGB 改变投影到预期变换上。预期平均变化不足 1 RGB8 的区域只看误差。

| 参考 → 目标或拍摄组 | 13 号 | 13 号减半 | 自动找原片 | 响应 | 正例 |
| --- | ---: | ---: | ---: | ---: | --- |
| REPID 1831 → 0804 | 15.20 | 13.80 | **0.77** | 97.7% | 通过 |
| REPID 0804 → 1831 | 9.36 | 9.80 | **0.58** | 100.6% | 通过 |
| MIT PNG | 6.79 | 3.40 | **0.48** | 98.2% | 通过 |
| MIT JPEG85 | 6.77 | 3.37 | **0.53** | 100.1% | 通过 |
| Gros PNG | 11.24 | 4.99 | **2.11** | 71.0% | 迁移不足 |
| Gros JPEG85 | 11.23 | 4.98 | **2.17** | 69.5% | 迁移不足 |

REPID 的脸部误差从 8.90、8.54 降至 0.66、0.47，浅色区从 7.36、7.40 降至 0.76、0.40。两组都自动找对了预登记原片，达到先前人工给定参考原片的成片水平。Gros JPEG 的白幕左侧响应为 74.1%，也低于 75% 门槛。它的匹配本身成功，参考成片在拟合留出区的误差仅 1.02 RGB8，跨到不同人物仍未保住完整的风格幅度。应另查映射在目标的不同颜色和明度范围内如何响应。[本机 REPID 成片](../../outputs/adaptive-reference-20261113/reference-original-library-a/repid-0804/compare-plus25.png) · [本机 Gros 成片](../../outputs/adaptive-reference-20261113/reference-original-library-a/gros-jpeg/compare-base-on.png)

档位勘误（2026-12-03）：事前文字及最初报告曾标为 JPEG92。读回归档后，用各自无损输入以质量 85、4:2:0 编码，MIT 和 Gros 的八份 JPEG 都按字节复现。质量 92 均未复现。原输入哈希、数值、门槛和结果保持原样。

## 哪些情况会误判或回退

- MIT 和 Gros 的基准灯未编辑 PNG 逐像素保留目标，REPID 两张原版也一样。相同源内容重新编码为 JPEG85 后，MIT 与 Gros 都被当成可重放的编辑。MIT 目标整图变化 0.09 RGB8，Gros 为 1.85 RGB8，其整图的红减蓝变化中位数为 −4 个码值。仅改编码就可能使画面变冷。
- 四张真实换灯关态全部找到一张候选原片，三次拟合的参考留出误差为 3.64–8.20 RGB8，高于 3 的门槛。回退与对应 13 号成片逐像素相同。13 号自身的偏差仍在，例如 Gros JPEG 左右脸颊偏差为 4.53 和 4.84 RGB8。四张同时换灯且加暖的参考也因拟合失败回退，未恢复预期编辑。
- 同图原样、缺少原片时的回退、两张同等匹配原片时的回退均逐像素核对。检查覆盖当前研究函数及默认参数。标准预览、手动调整、撤销重做和视频路径留待可进入软件的候选验证。

## 输入和证据范围

EGM 复核指出，结构一致只说明两张图内容接近，拟合误差也只说明颜色变化能否被现有映射表示。四张换灯图实际通过结构匹配，确实测试到颜色拟合这一关。拟合过关的 JPEG 仅编码变化则揭示另一类误触发。当前判断仅适用于所列观察，对其他能被简单颜色映射拟合的真实换灯，没有可用保证。

每次候选函数接收目标原图、当次参考 RGB、已登记的原片 RGB 和同输入的 13 号回退帧。13 号帧只用作回退。目录标识只作记录，完整的目标原图按解码 RGB 逐像素等值排除。REPID 的两个暖版只在各自充当参考时进入推理，对应目标的暖版在候选成片和回执全部落盘后读取。评分没有在受限进程中运行，输入边界由候选函数参数及数据流核查。共享原片、压缩变体和同款表均为已用开发素材。还未测真实使用中可依法入库及能唯一找回的比例。公开图片、原片目录和生成图保留本机。

## 复现

使用已有研究环境和固定的 REPID、MIT、Gros 归档。旧 13 号和可用的 1.3 对照来自同输入的正常 HTTP 导出，候选 PNG 使用既有渲染器离线生成。未下载素材或调整模型。完整成片和分区域读数在本机目录。两遍分别用时 158.70 秒及 156.78 秒。第二遍反序加载，88 份文件逐一同哈希。独立重读输出和原归档，复算 288 个逐区域比较，核对每次回退。结果 SHA-256 为 `e8079d89e3ac3d90a264a803bebef4fea5f3784b12a53e0c5330ed1527366a4b`。[公开数值摘要](2026-12-03-reference-original-library-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$python = './.tools/adaptive-env/Scripts/python.exe'
$root = 'experimental/adaptive-reference-20261113'
$a = "$base/reference-original-library-check-a"
$b = "$base/reference-original-library-check-b"
& $python "$root/probe_reference_original_library.py" $base $a
& $python "$root/probe_reference_original_library.py" $base $b --reverse-library
& $python "$root/verify_reference_original_library.py" $base $a $b "$base/reference-original-library-check.json"
~~~
