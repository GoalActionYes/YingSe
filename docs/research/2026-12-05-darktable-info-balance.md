# 真实日落参考的编辑变化与场景本色可分开验证

从作者公开的 darktable RAW 与 XMP 复现 RGB 色彩平衡开关，把其中一个全局实例的相同参数应用到另一张日落照片和室内人像。以显影器在目标图上执行相同参数的输出作为受控答案。稳定 1.3、13 号及 13 号减半在两个普通双图方向均未联合达标。风景亮中性色的编辑前后变化接近预期，原照片之间的颜色差仍造成大幅误染。室内人像同时有底色误传和有意编辑传递不足。 [事前协议](../../experimental/adaptive-reference-20261113/darktable-info-balance-protocol.md) · [数值和身份](2026-12-05-darktable-info-balance-evidence.json)

## 取件与显影

作者的教学页明确提供原始 RAW 和 XMP，允许下载并在 darktable 中试验。按公开压缩包从小到大固定两个样本。Olympus 包为 13,118,643 字节，Sony 包为 23,959,102 字节。正常的 RAW 读取、方向、色彩配置与模块执行均使用现有的 darktable 5.6.2。两份样片与成片限本机课程研发。 [原始样本与使用说明](https://darktable.info/dunkelkammer/beispiele/farbausgleich-rgb-beispiel/)

Olympus 的模块版本为 5，无用户混合蒙版。Sony 的同槽两条记录包含相同参数与混合设置，末条关闭，混合设置含蒙版。对 Sony 保留它自己的模块开关，另做一份复制 Olympus 全局参数的受控成片。室内人像沿用既有 Gold 200 原件，分别关闭或打开完全相同的 Olympus 参数。作者各自拍摄的原始照片、暗房里其余的处理、目标内容与光照均保留各自的设定。这两份跨场景答案来自本轮受控重放。 [室内摄影原件与许可](2026-12-03-pixls-creator-gold200.md) · [作者开关和受控重放对照](../../outputs/adaptive-reference-20261113/darktable-info-balance-20261205-b/author-toggle.png)

四组同内容开关或跨场景重放的前后图均通过既定配准。日志核对关闭态不执行该模块，开启态实际执行。导出长边限于 1024 像素。跨场景实际工作台输出保持同一目标输入尺寸，使用 80% 强度、默认微调。参考只提供当前的一张图。 [实际成片对照](../../outputs/adaptive-reference-20261113/darktable-info-balance-20261205-b/compare.png)

## 底色与风格传递的实际差距

| 13 号目标和测区 | 未编辑参考造成的偏差 | 编辑成片误差 | 换到开态参考后的变化误差 | 相对预期的变化幅度 |
| --- | ---: | ---: | ---: | ---: |
| Sony 日落，整图 | 14.94 | 18.34 | 5.54 | 44% |
| Sony 日落，亮中性色 | 20.60 | 21.57 | 1.33 | 94% |
| 室内人像，脸部 | 24.33 | 19.82 | 9.96 | 20% |
| 室内人像，亮中性色 | 33.21 | 36.76 | 5.86 | 40% |

前三列误差均为 RGB8 平均绝对差。未编辑参考造成的偏差相对目标关闭态衡量。成片误差相对显影器目标开态衡量。变化误差先扣除各自关闭态，再比较编辑引起的差值。Sony 的亮中性色只有开关变化符合 3 RGB8 与 75%–125% 幅度门槛，最终颜色仍偏。室内的浅墙外观可在图板查看，自动亮中性色区也包括其他低饱和浅色材质。Sony 人脸缺测。完整通过仍为 0／2。 [逐区域数据](2026-12-05-darktable-info-balance-evidence.json)

增加参考前图后，三次色表在 Olympus 自身留格上的误差仍为 3.65 RGB8，超过 3，未用于目标出片。这组新样片定位了两类限制。需要给风景亮中性色解决底色误传，同时保住所测的有效变化。人像则还缺正确的调色幅度。按相同力度减弱全部变化仍落在原门槛之外。本轮完成一组可复用的真实数据和固定基线，彩色软件升级与独立验收仍待完成。

## 复现

取两张公开 ZIP 放到本机来源目录，精确 RAW 成员名、长度和档案哈希见探针。使用本机已有 darktable 5.6.2 隔离副本。下例的 `Q:` 是项目根的临时 ASCII 盘符。两遍分别使用新目录。完整媒体、XMP、蒙版及运行产物留本机。

~~~powershell
$b = 'Q:/outputs/adaptive-reference-20261113'
$r = 'Q:/experimental/adaptive-reference-20261113'
$source = "$b/darktable-info-balance-source-20261205"
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$env:PYTHONPATH = "Q:/;$r;Q:/.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;Q:/experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& 'Q:/.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_darktable_info_balance.py" $b $source $cli "$b/darktable-info-balance-repro-a"
& 'Q:/.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_darktable_info_balance.py" $b $source $cli "$b/darktable-info-balance-repro-b" --reverse
~~~

正反序分别用时约 142 和 111 秒，纳入复验的 24 个文件逐字节一致。另从四对实际 XMP 检查每对只有目标模块一条历史变化，跨场景参数和混合字段的解码字节与 Olympus 作者记录相同。从落盘原尺寸 PNG 重算 45 项误差，重新核对 4 个工作台同图输出逐像素保持。已有工作台评分测试 4 项通过。
