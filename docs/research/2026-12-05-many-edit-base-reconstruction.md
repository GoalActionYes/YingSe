# 同一原片多款监督减少部分误染，冷暖风格仍漏调

用 195 张已有训练原片估计参考图的显示底色。单稿组每张原片只见一份调色稿，多稿组可从 581 份合格版本中抽样。用两种估计分别给实际换灯的人像和室内墙面出片。多稿组缓解部分误染，但两个真实来源的完整通过仍为零。单稿组有 3 张未编辑白墙的单图达标，组合起来的有意冷暖仍未达标。结束这套固定模型、监督及重放组合。 [事前协议](../../experimental/adaptive-reference-20261113/many-edit-base-reconstruction-protocol.md) · [数值和版本身份](2026-12-05-many-edit-base-reconstruction-evidence.json)

## 实际出片

| 目标及可见问题 | 13 号 | 13 号减半 | 单稿学习 | 多稿学习 |
| --- | ---: | ---: | ---: | ---: |
| Gros 右脸颊，未编辑参考误染 | 26.76 | 13.38 | 5.31 | 5.40 |
| 同一右脸颊，有意暖调幅度 | 115.9% | 58.2% | 36.0% | 41.7% |
| 同一右脸颊，有意冷调幅度 | 36.0% | 16.2% | 47.0% | 29.6% |
| MIT 复印室右墙，未编辑参考误染 | 44.63 | 22.29 | 1.69 | 5.00 |
| 同一右墙，有意冷调幅度 | 92.1% | 45.3% | 93.0% | −213.8% |

误染为相对目标原图的 RGB8 平均绝对差。风格幅度从未编辑参考到有意编辑参考的成片差计算，有效范围为 75%–125%，负数代表变化反向。多稿组在复印室右墙把未编辑参考误染大幅压低，但有意冷调反向。表内两组例子分别是先前登记的人像和墙面故障。 [人像成片对照](../../outputs/adaptive-reference-20261113/many-edit-base-20261205-a/gros-compare.png) · [白墙成片对照](../../outputs/adaptive-reference-20261113/many-edit-base-20261205-a/mit-compare.png)

按登记的实际成片比较，Gros 的 36 个跨人物方向两臂均无单图通过。MIT 的 24 个跨房间方向，单稿学习 3 张未编辑参考通过单图门槛，多稿学习 0 张。把每个目标的六张成片和四项参考开关响应合并，两臂均为 Gros 0／6、MIT 0／4。两个学习臂的 120 张跨场景成片都执行了估计底色重放。10 个目标的同图检查在两臂都逐像素保持。

## 卡在底色估计的什么地方

未编辑参考在 Gros 上应与其拍摄底色完全一样，多稿估计与实拍底色仍差 **8.26 RGB8**。单稿差 **7.26 RGB8**。MIT 估计误差从单稿的 5.56 降到多稿的 4.70，但关态成片的均值由 1.94 增至 3.28 RGB8。这说明底色的平均误差变小，也可能在跨到另一张照片后产生不合适的局部颜色。

把同一参考的编辑开关分别交给模型，多稿组估出来的底色也一起变。Gros 的估计底色带入了原有暖调变化的约 64%、冷调的约 71%。MIT 分别是约 82%、76%。以上是各来源的整图方向投影中位数。底色吸收的变化不会被完整读成后期风格。已有三次映射对参考的内部拟合即使通过，也无法确认底色来自同一次拍摄。继续探索需要更直接的证据，同时约束同一拍摄的底色估计不要随编辑漂移，并保留真实换灯造成的底色差异。单靠增加同类版本、继续训练这套模型或用估计误差代替成片验收，均没有本轮依据。

固定同一参考，在目标两档真实拍摄光照之间检查分区残差。Gros 在 3 RGB8 内的残差数由 13 号的 0 项增加到单稿 42 项、多稿 32 项。MIT 为 13、23 和 22 项。与此同时，Gros 多稿的 132 个可测开关风格分项为 0 项通过，MIT 的 70 项也为 0 项。保色和响应因此分别保留在记录里。

## 实验范围

训练原片来自早期已用的 TST100K 清单。先按原片归组，检查文件哈希、尺寸、相位位移和结构。198 个有多种编辑的候选组里保留了 195 个，共 581 个版本。5 个编辑版本未过对齐检查。单稿和多稿使用相同 195 个原片、初始化、抽样和 300 次小批更新，实际读取 195 和 579 个编辑版本。训练原片是数据发布方提供的显示图。它们保留拍摄时受光但不能代表已校准的场景 RAW。Gros 和 MIT 固定 30 份开发输入与训练银行的精确 SHA-256 无交集。两组已用于项目开发，正式封存集继续保留。

本轮模型只在离线研究脚本中生成候选 PNG。正常 13 号来源于既有工作台导出。真人自然评价、独立图像、视频时序及性能继续待符合门槛的候选验证。训练权重、银行、图板和原尺寸照片保留本机。

正、反遍分别用时 305.33 和 312.72 秒，包含两臂训练、实际成片和评分。200 个 PNG、两套权重和结果报告逐字节一致。另从落盘文件独立复算四臂 240 项整图误差和 16 项登记冷暖响应。4 项现有评分测试通过。

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$bank = "$b/many-edit-base-bank-repro"
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '4'
$py = './.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_many_edit_base_reconstruction.py" prepare $b $bank
& $py -X utf8 "$r/probe_many_edit_base_reconstruction.py" run $b $bank "$b/many-edit-base-repro-a"
& $py -X utf8 "$r/probe_many_edit_base_reconstruction.py" run $b $bank "$b/many-edit-base-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~
