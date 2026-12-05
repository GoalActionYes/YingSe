# 作者只调整特定颜色时，普通两图仍会误染肤色和浅色区

darktable.info 的草叶近摄和雪地原件均含作者的色彩均衡器设置。单独开关作者设置，再把同一个模块放到另一张 RAW 上直接显影，得到四个跨场景对照。1.3、13 号、13 号减半，以及拿到参考前后图的离线三次映射，均为 **0／4** 个完整通过。 [事前协议](../../experimental/adaptive-reference-20261113/darktable-author-color-equalizer-protocol.md) · [作者原件和说明](https://darktable.info/dunkelkammer/beispiele/beispiel-fuer-einen-farbauflicht/) · [本机成片](../../outputs/adaptive-reference-20261113/darktable-info-equalizer-20261205-recovered/compare.png)

## 同一项编辑在不同场景的预期变化

草叶参考的原生开关在 80% 强度下，整图平均变化约 **19.68 RGB8**。同一参数用到室内人像时，右脸颊应只变 **1.46 RGB8**，浅色区约 **0.68 RGB8**。室内仍有 775 个目标像素应至少改变 3 RGB8，586,181 个应变化至多 1 RGB8。这个对照能同时检查局部风格有没有传到指定颜色，以及肤色和浅色区有没有被连带染色。雪地作者设置对同一室内目标生成 11,169 个预期改色像素和 681,770 个预期保色像素。

两份原件的有效历史均只有一个色彩均衡器实例。草叶档案末项关闭，雪地末项开启。分别更改末项的开关，不改其他历史。将设置移到另一内容时，只替换同一实例的开关、参数和混合记录，参数长度与混合格式经过核对，两者均未启用用户混合蒙版。六个显影对照均过旧对齐检查，梯度余弦最低为 0.927。作者指定的参数如何作用于目标，由本机同版本显影控制得到。它是可重复的操作对照，不能代替真人偏好。 [色彩均衡器的工作范围](https://darktable.info/dunkelkammer/licht-farbe/farb-equalizer-color-equalizer/)

## 实际出片还差在哪里

| 目标及参考 | 13 号应保色区误差 | 参考前后图重放的应保色区误差 | 13 号应改色区风格幅度 | 参考前后图重放的应改色区幅度 |
| --- | ---: | ---: | ---: | ---: |
| 草叶 ← 雪地 | 14.02 | 3.90 | 57.9% | 98.2% |
| 室内人像 ← 草叶 | 40.09 | 7.82 | 380.1% | 146.3% |
| 室内人像 ← 雪地 | 33.24 | 1.87 | 44.1% | −75.1% |
| 雪地 ← 草叶 | 21.77 | 3.70 | −443.6% | 106.1% |

误差为 RGB8 平均绝对差。风格幅度用未编辑和编辑参考的输出差相对原生预期方向计算。负值表示反向。对于室内人像 ← 草叶，13 号右脸颊和浅色区误差为 **37.38／29.31 RGB8**，有参考前图后降为 **6.59／3.05**。对同一室内人像改用雪地参考，离线重放在右脸颊和浅色区达到 **1.13／1.00**，预期应改色区域却反向，误差仍 **8.63**。这组不能因肤色改善而计作通过。

两个参考的三次映射在自身留块上分别为 1.53 与 0.77 RGB8，通过拟合检查。到目标之后，方向和幅度仍可能错。原生模块在场景颜色空间按需改变特定颜色。仅用一张照片中的已出现颜色拟合一个全局三次映射，尚不能验证参考未覆盖的目标颜色应该怎样改。后续值得先验证用明确的色相作用范围能否在真实源与目标之间传递，继续使用同一套保色和有效变化标准。普通双图自动识别、独立画质、真人自然评价与视频仍待验证。 [全部测区和逐文件核验](2026-12-05-darktable-author-color-equalizer-evidence.json)

## 本机复现

从原页面下载两份允许试验的 ZIP，分别保存为 `DSC09067.zip` 和 `DSC01834-2.zip`。脚本冻结成员、大小和 SHA-256，使用既有的 5.6.2、1.3、13 号及测区。权重、XMP、原始图和成片留本机。先前进程中断时已有 8 张成功显影图。核对每张的 XMP、完成日志和落盘像素后，正序只补显影剩下的一张，再从正常入口导出。反序从两份原件完整显影和出片。

正序恢复耗时 74.59 秒，反序全跑耗时 203.06 秒。两遍的 48 张 PNG 与主报告逐字节一致。重新从落盘图生成目标开关混合、测区并复算 332 项区域误差和风格投影。两版各自的三个同图导出均逐像素保持，既有评分测试 4 项通过。

为 darktable 的 Windows 子进程使用本机已经指向仓库根目录的 ASCII 盘符。下例以 `Q:` 为例。用新的输出目录分别执行正序和反序。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$source = "$b/darktable-info-equalizer-source-20261205"
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$env:PYTHONPATH = "Q:/;$r;Q:/.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;Q:/experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_darktable_author_color_equalizer.py" $b $source $cli "$b/darktable-info-equalizer-repro-a"
& $py -X utf8 "$r/probe_darktable_author_color_equalizer.py" $b $source $cli "$b/darktable-info-equalizer-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~
