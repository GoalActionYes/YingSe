# 固定暖调参考后，13 号仍会削弱目标拍摄时的受光差异

2026-12-03。把原来固定的目标照片扩展到同一目标的两次实拍灯档。两组共用同一个已归档的暖调表，参考与目标分别来自不同人物或不同房间。13 号和固定减半在两组中均未达标。已知编辑重放通过室内组，人像组仍有脸颊误差和风格不足。 [事前协议](../../experimental/adaptive-reference-20261113/target-lamp-crossed-look-protocol.md) · [上一轮只换参考的成片](2026-11-30-shared-warm-look-shading-bend.md)

## 目标实际受光怎样变化

MIT 复印室作参考，客厅作目标。目标由灯位 0 换到灯位 4 时，右墙原片的平均 RGB8 变化为 −41.23、−42.60、−43.38。固定一张只有实拍灯光、未做后期的参考，用 13 号对两张目标分别调色后，墙面变化只剩 −18.02、−21.30、−25.34。同时发生了亮度和色度变化，不能只称为白平衡误差。

Gros 参与者 02 作参考，参与者 03 作目标。冷灯换到暖灯时，目标右脸颊的平均 R−B 增量为 68.77 RGB8。固定冷灯未编辑参考，两张调色成片中的增量降到 34.88。在这个例子中，13 号削弱了目标原本的暖光。Gros 参考和目标分别取第 2、3 包的拍摄组，原片登记的白平衡模式是手动。灯档存在光量和快门差异，模式字段无法证明实际白平衡增益恒定。结果只归于实际拍摄条件改变。图内浅色区域是白色投影幕。[原片来源复核](2026-12-03-paired-warm-color-support.md) · [Gros 拍摄及许可](2026-11-22-gros-remaining-archives.md) · [MIT 采集及许可](https://projects.csail.mit.edu/illumination/)

| 目标组 | 13 号 | 13 号固定减半 | 已知编辑重放 | 重放完整门槛 |
| --- | ---: | ---: | ---: | --- |
| MIT 客厅 | 20.85 | 10.40 | 2.10 | 通过 |
| Gros 人像 | 13.96 | 6.96 | 3.10 | 未通过 |

表内为两档目标成片相对各自应有结果的平均有符号误差之差，再取三通道绝对值平均。单位为 RGB8，越小越能保留目标原有效应。取登记测区及四种参考状态中的最大值，事前上限为 3。相同区域划分用于两个目标状态，未进行跨实拍的逐像素比较。目标成片用已登记的共用调色表以相同 80% 力度生成，未作为正式产品输入或作者自然评价。[室内对照图](../../outputs/adaptive-reference-20261113/target-lamp-crossed-look-a/mit-comparison.png) · [人像对照图](../../outputs/adaptive-reference-20261113/target-lamp-crossed-look-a/gros-comparison.png)

已知编辑重放使用同灯的参考前后图拟合三次颜色映射。室内两档和参考两档都过线。人像用冷灯参考前后图重放时，目标冷灯和暖灯的整图风格响应分别只有 71.03% 和 65.72%，低于 75%。暖灯目标左、右脸颊的开态误差为 3.51 和 4.38 RGB8，右颊跨目标档的误差差为 3.10。改用暖灯参考同款前后图时，人像两档各测区的开态绝对误差均在 3 内。同一预设换一张参考底图后表现不同，现有结果无法单独归因于参考颜色覆盖不足、三次映射拟合或其他成像差异。图板展示暖灯参考子集，失败的冷灯参考出片另附。[暖灯目标右颊失败成片](../../outputs/adaptive-reference-20261113/target-lamp-crossed-look-a/offline/gros/target-relit/paired-base-on.png) · [该目标的预期结果](../../outputs/adaptive-reference-20261113/target-lamp-crossed-look-a/offline/gros/target-relit/expected.png) · [汇总](2026-12-03-target-lamp-crossed-look-evidence.json)

## 决策与复核

把固定参考、切换目标真实拍摄条件加入开发回归。只减少对参考灯光的敏感度仍需过这一项。当前离线人像失败发生在编辑已知的条件下，应先处理映射怎样适应目标受光；同时保留普通双图识别编辑的独立缺口。两组均为已经消费的开发素材，固定调色由项目重放，不能代替真实作者对异场景的调色决定。尚未获得可交付画质候选或独立验收成绩。

每遍实际工作台导出 16 张普通 PNG，另有 4 张同图导出、32 张离线对照、4 张标准成片和 2 张并排图。两遍采用相反的输入顺序，分别用时 160.20 秒、153.22 秒。80 张产物逐字节相同，独立从两遍落盘图分别复核 720 项读数与四项同图。回执按操作顺序写入，比较解析后的内容并核对各自字节哈希。照片、完整输出和工作台会话留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$py = './.tools/adaptive-env/Scripts/python.exe'
$root = 'experimental/adaptive-reference-20261113'
$first = "$base/target-lamp-crossed-look-repro-a"
$second = "$base/target-lamp-crossed-look-repro-b"
& $py "$root/probe_target_lamp_crossed_look.py" $base "$base/openstill-look-intake-source" $first
& $py "$root/probe_target_lamp_crossed_look.py" $base "$base/openstill-look-intake-source" $second --reverse
& $py "$root/verify_target_lamp_crossed_look.py" $first $second
~~~
