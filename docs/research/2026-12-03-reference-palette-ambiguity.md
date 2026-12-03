# 近似参考的两种编辑在这批目标上未形成画质冲突

在六张已登记参考上应用 OpenStill 的 77 张原创色表。找到一对完整参考像素相同，换到目标上后，任何可测区域的平均绝对差仍低于 0.003 RGB8。18 对参考可用误差至多 2 RGB8 的共同中点，包含这对完全相同的参考。合格组合中，目标的最大区域差为 2.10 RGB8，低于用来证明目标要求相冲突的 6 RGB8。本轮没有证据表明这批参考的模糊性足以阻止一般两图调色。 [事前协议](../../experimental/adaptive-reference-20261113/reference-palette-ambiguity-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/reference-palette-ambiguity-verified-a/comparison.png)

## 参考和目标怎么比较

六个来源包括三张用于胶片对照的实拍人像，以及 MIT、Gros 和 Beyond RGB 归档的三个拍摄来源。每张参考都和事前登记的异场景目标配对，沿用原脸部、浅色区、白幕或墙面等测区。同一组的两种色表使用完全相同的参考原图。参考最长边 512，目标保持归档尺寸。使用原 OpenStill CUBE 插值和映色 80% 合成，生成相应目标。素材均为开发用途。 [色表来源与许可](2026-11-30-openstill-look-supervision-intake.md)

对每张参考的 77 张成片再按 JPEG85、4:2:0 编码，穷举两两组合。哈希相同后重新解码逐像素核对。另以每通道最大差 4 RGB8 为标准，确认两份未重编码参考可共享一个整数中点。32×32 位置抽样只用于提前排除已经违反最大差条件的组合，并在每张参考上挑一对最近对照。留下来的配方对均复核完整参考。参考判定写入回执后才计算目标差异。

如果两种预期成片的同一区域 MAE 超过 6 RGB8，根据三角不等式，一份成片无法同时与两种预期各自相差不超过 3 RGB8。该检验只判定所登记的误差要求是否相容。完整研究还需要逐区风格方向与真实自然评价。由于目标未达到不相容条件，本轮没有用共同参考启动 13 号。

| 冻结配对 | JPEG 解码完全相同的配方对 | 能共享整数中点的配方对 |
| --- | ---: | ---: |
| MIT 室内 | 0 | 0 |
| Beyond RGB 布景 | 0 | 0 |
| Gros 人像与白幕 | 0 | 1 |
| 红背景人像为目标 | 0 | 3 |
| 牛仔服人像为目标 | 1 | 10 |
| 眼镜人像为目标 | 0 | 4 |

六组共检查 17,556 个参考与配方对组合，保留 22 组彩色、黑白及中性对照。牛仔服目标的那对「neutral」和「protect-highlights」，对应参考在重新编码前已经逐像素一致。目标肤色差约 0.00002 RGB8，浅色区为 0.00286。符合中点条件的对照中，最大目标差来自「desert」和「warm-negative」，牛仔服人像脸部为 2.10 RGB8。

另一组参考的整图平均差只有 0.010 RGB8，仍有 61 个像素的任一通道超过 4 RGB8，最大差达到 58。整图平均接近时仍需检查少量局部差异。所有保留目标里最大区域差是 Gros 的右颊 3.19 RGB8，来自仅作最近对照的一对黑白表，其参考的最大差为 5 RGB8。以上结论只适用于固定色表、强度、图像与扰动规则。 [全部读数与文件身份](2026-12-03-reference-palette-ambiguity-evidence.json)

## 复现

最终两遍各约 48 秒，反序复核的 109 份实际成片及报告逐件同哈希，另从输出单独复算 73 个目标区域的差值。EGM 复核明确共用参考的保存规则。若两个参考条件都通过，分别核对中点及 JPEG 像素，保存实际使用的解码 JPEG，并在回执内标记。未通过的最近对照也保留成片。照片和色表文件仅留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$s = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$s;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = './.tools/adaptive-env/Scripts/python.exe'
& $py "$s/probe_reference_palette_ambiguity.py" $b "$b/reference-palette-ambiguity-check-a"
& $py "$s/probe_reference_palette_ambiguity.py" $b "$b/reference-palette-ambiguity-check-b" --reverse
~~~

每次使用新目录。结果记录 Pillow、JPEG 解码器、NumPy 及脚本和模型身份。若两遍筛选回执、数值或实际出片哈希不符，保留输出并重新核对来源与解码器。 [归档色表](2026-11-30-openstill-look-supervision-intake.md) · [人像输入身份](2026-12-03-negs-recipe-support.md) · [换灯素材](2026-11-30-shared-warm-look-shading-bend.md)
