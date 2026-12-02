# 只借暖调保住了明暗，未去掉未编辑参考带来的暖偏

冻结现有双轴预测，给目标人像调色时只应用从单张参考读出的暖度。典型的作者轻暖调在两张目标的脸颊仍可测，整图亮度变化低于 0.69 RGB8。另一面，DAST 的 27 个区域与档位组合仍有整图色度误差超过 3 RGB8。多档真实采集给出的暖度相同，产生了稳定的暖偏。停止把这一方案接成「只借暖调」入口。 [方向与预算](2026-12-02-portrait-product-focus.md) · [事前协议](../../experimental/adaptive-reference-20261113/portrait-warmth-only-protocol.md)

## 画面变化

比较相同参考、目标与 80% 强度。新增臂只把曝光预测设为零。渲染前仍逐张从单张参考读冷暖，未使用拍摄档位、作者编辑对、目标预期或测区。约定的测区只在读取落盘图后评分。

| 压力来源与测量 | 研究版 13 号 | 冻结双轴 | 只借暖调 |
| --- | ---: | ---: | ---: |
| DAST 五组，3 RGB8 色度上界内的区域×档位 | 6／60 | 21／60 | 33／60 |
| DAST 相对名义参考，档间色度差超过 3 RGB8 | 27／60 | 18／60 | 0／60 |
| DAST 最坏目标色度偏差，RGB8 | 12.24 | 7.38 | 3.62 |
| DAST 最坏目标亮度偏差，RGB8 | 56.94 | 13.52 | 0.52 |
| 手机两场，3 RGB8 色度上界内的区域×档位 | — | 5／12 | 8／12 |
| 手机最坏目标色度偏差，RGB8 | — | 6.04 | 4.46 |

DAST 的 60 项来自五个参考组，每组六档，分别测目标中间调的全图和脸部。27 项超色度线都在全图测区，脸部测区均在该线内。手机拍摄画面无人，给有人像的 Gros 目标调色，于全图和左右脸颊测量。第一场的两帧都使全图和右脸颊超色度线。空白单元格对应缺少匹配的 13 号手机归档。所有数值来自开发或压力素材。 [DAST 成片](../../outputs/adaptive-reference-20261113/portrait-warmth-only-final-a/DAST%20group%204.png) · [手机压力成片](../../outputs/adaptive-reference-20261113/portrait-warmth-only-final-a/Phone%20Scene-01.png)

DAST 的 30 张单参考中有 25 张触到 +0.16 暖度上限，手机第一场两帧也到了同一上限。DAST 第四组的六档全部给出相同暖度，各档成片相同，最大整图色度偏差为 3.62 RGB8。这解释了为什么换档后颜色变化小，画面仍会出现偏色。只关曝光解决了已有预测额外改变明暗的问题，预测暖度对真实未编辑照片存在偏差。

## 有意暖色和回归

Mairi 一次轻暖编辑给两个不同内容的目标调色。在只借暖调臂，三处脸颊的 R−B 中位数随暖版参考增加 4、4、5 RGB8，整图亮度变化最大约为 0.69 RGB8，未增加通道触顶像素。两张目标复用了同一次编辑，作者未提供目标真值。该结果支持暖调方向和亮度保持，整体自然度及协调仍没有真人评价。真实作者压暗的原双轴成片通过既有方向复查。 [作者实际成片](../../outputs/adaptive-reference-20261113/portrait-warmth-only-final-a/Artist%20warmth%20-%20gros.png)

五组暖色受控回归有四组完整通过，均来自 Clemons。Gros 两个冷灯参考的整图暖色响应仍是 0.609、0.631，低于 0.75。该结果来自冻结的原曝光为零成片，事前 EGM 已记录。此前诊断发现，目标自带的白框解释这两个整图分数的大部分缺口，框内照片内容的投影为 1.032 和 0.956。本轮沿用整图门槛。历史手动拟合使用不同的暖调配方，留作画质上界记录。复查旧 13 号同图的实际导出，像素保持。新增离线实现验证的是零参数合成，同图自动判定及无人目标回退未接入。 [冷灯反例成片](../../outputs/adaptive-reference-20261113/portrait-warmth-only-final-a/Controlled%20-%20linus%20gros.png) · [相框分解](2026-12-02-portrait-blue-headroom.md) · [既有手动对照](2026-12-01-portrait-manual-reach.md)

要继续做到普通两图自动调色，需要从单张参考提取能解释有意编辑的冷暖证据。已有实拍换暖灯和后期加暖的近色调对照，可用作筛查普通参考中新信号的依据。继续尝试前，先核对旧报告已排除的全图色比与局部定位等信号。只有新增线索在不同开发拍摄来源都保住有意暖色并减少未编辑参考的偏差，才安排新的渲染候选或训练。候选接入、独立图片评价、真人评价和视频仍待验证。 [现有实拍换暖灯与后期加暖对照](2026-11-30-global-warm-light-look-overlap.md)

## 复现

用原研究环境、现有冻结数据和两线程 OpenBLAS。只重建已登记的系数，不开展新训练。两遍使用没有既有文件的输出目录。落盘图及完整回执均保留本机。 [数值及哈希摘要](2026-12-02-portrait-warmth-only-evidence.json)

两遍正式运行分别用时 225.41 秒和 226.02 秒。91 个文件逐字节一致，其中有 89 张 PNG。另用 110.44 秒从实际落盘图复核全部分区评分，并独立按通道公式复算 98 个相机全图结果。预跑记录保留本机。EGM 复核提前确认 Gros 已知反例，并要求区分同图产品回归、零参数合成和真实作者开关方向。

~~~powershell
$env:PYTHONPATH='.;experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS='2'
$base='outputs/adaptive-reference-20261113'
$a="$base/portrait-warmth-only-final-a"
$b="$base/portrait-warmth-only-final-b"
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_portrait_warmth_only.py'
& $python $script $base $a
& $python $script $base $b
& $python $script $base $a $b
~~~
