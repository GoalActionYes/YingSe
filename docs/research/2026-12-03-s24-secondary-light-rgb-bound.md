# 户外混合光样例需要区分位置，室内样例可用全局颜色映射

2026-12-03。沿用上轮两张结构核验通过的样式 3 成片，构造两种知道目标答案的离线重放。户外照片中，任何按输入 RGB8 逐色决定的全局函数，都无法使两个受光区同时达到各自误差不超过 3 的要求。室内照片已经构造出满足两个区域误差要求的全局函数。这说明两张样例的主要限制不同。[事前协议](../../experimental/adaptive-reference-20261113/s24-secondary-light-rgb-bound-protocol.md) · [上轮正常工作台成片](2026-12-03-s24-secondary-light-style.md)

## 用相同输入色检查全局映射能做到多少

固定发布样式 1 和 80% 的样式 3 预期成片。所有输入和输出以本机已核验的 2000 × 1500 RGB8 为准。全局臂把每种输入色的输出限制为一个值。主、次光源两区的平均绝对误差等权优化。最优输出是逐颜色、逐通道的加权中位数，限制在 80% 色彩混合可达的整数范围。分区臂允许相同 RGB 在两个标注区取不同最优值。两种离线出片都使用整张目标答案。表中误差为 8 位 RGB 码值，不当作产品预测成绩。

| 样例与比较 | 整图 | 主光源区 | 次光源区 | 低彩度代理 |
| --- | ---: | ---: | ---: | ---: |
| 户外，旧的目标自身二次拟合 | 8.33 | 8.37 | 8.29 | 6.66 |
| 户外，任意全局 RGB8 | 4.70 | 5.54 | 3.60 | 3.86 |
| 户外，主次光源分别取最优 | 4.08 | 5.03 | 2.83 | 3.31 |
| 室内，旧的目标自身二次拟合 | 5.77 | 5.67 | 8.11 | 5.02 |
| 室内，任意全局 RGB8 | 2.37 | 2.40 | 1.54 | 0.22 |
| 室内，主次光源分别取最优 | 2.19 | 2.23 | 1.37 | 0.22 |

户外两区共有 66,337 种完全相同的输入 RGB8，分别覆盖主区的 79.3% 和次区的 99.2%。任何全局函数的两区等权误差至少为 **4.57**。即使分区，主区和低彩度代理仍高于 3。室内两区共有 12,067 种输入色，分别覆盖 41.7% 和 79.3%。其全局表是按可用 RGB8 逐码构造的离线最优解，普通采样网格的 CUBE 或产品自动估计能否达到这项误差仍未知。[户外对照](../../outputs/adaptive-reference-20261113/s24-secondary-light-rgb-bound-a/img_0002-compare.png) · [室内对照](../../outputs/adaptive-reference-20261113/s24-secondary-light-rgb-bound-a/img_0014-compare.png)

## 留出测量

按 16 × 16 棋盘块分成两折。只有同一输入 RGB 在两区的训练块和留出块均至少出现八次才参与测量。户外有 4,604 种合格输入色，每折覆盖主区约 18.4%、次区约 40.8% 的留出像素。分区相对全局的两折等权 MAE 分别改善 0.670 和 0.697，达到事前的 0.50。室内有 672 种，覆盖约 16.9% 与 44.3%，对应改善仅 0.127 和 0.137。留出比较只适用于两区的共有色。在室内，留出主区即使用分区映射也仍约有 3.85 RGB8 的误差，说明全目标已知时的达线不足以说明实际估计也能通过。

这组证据支持在部分场景使用位置，还不能说明应怎样自动分区。发布掩膜覆盖范围不同，在成片上只作为已知分组。单凭这两张 JPEG，不能把任一处差异归因于次光源、局部编辑或相机处理。两例也缺少可测肤色。接续时可优先比较两件事的实际收益。户外要验证可从普通两图取得的区域信息，并检查主区和低彩度物体是否改善。室内优先检验如何推断未见颜色，避免只为其更换空间模型。自动彩色候选和完整验收仍待完成。

此前只改 13 号的颜色格点插值，在 20 组完整开发对照中没有新增通过，优先保留该停止结论。下一次实际出片若使用空间分支，需要先说明从两张普通输入取得了什么额外信息，再用已有的实拍换灯与有意暖调人像同时检查误染和风格迁移。两张 S24 可帮助区分表示能力与估计能力，人像画质仍需用人像成片比较。[既有插值失败记录](2026-12-03-chroma-aware-grid.md) · [近期人像开发与晋级条件](2026-12-03-portrait-delivery-handoff.md)

## 复现

使用上一轮的本机 RGB8、工作台回执和既有照明标注。在仓库根目录使用两个新的结果目录。图像及完整输出保留本机。

正序及反序两轮分别用时约 25 秒。两轮的 7 份文件逐一比对 SHA-256，全部一致。独立复算脚本核查了 1,782,234 项输入色与通道的最优性条件，并用频数直方图重算每张样例两折的留出误差。[数值与哈希摘要](2026-12-03-s24-secondary-light-rgb-bound-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$root = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$python = './.tools/adaptive-env/Scripts/python.exe'
$first = "$base/s24-secondary-light-rgb-bound-check-a"
$repeat = "$base/s24-secondary-light-rgb-bound-check-b"
& $python "$root/probe_s24_secondary_light_rgb_bound.py" $base $first
& $python "$root/probe_s24_secondary_light_rgb_bound.py" $base $repeat --reverse
& $python "$root/verify_s24_secondary_light_rgb_bound.py" $base $first $repeat
~~~
