# 橙色调节能保住白砖墙，仍未可靠传递明显的肤色变化

固定三张已经用于开发的实拍人像，在映色的 HSL 橙色控件中只改变饱和度，制作 +50、−50 和未编辑参考。用相邻色相归一化可改善一个案例的脸部与浅色区，并降低多个未编辑参考的误传。普通双图的绝对和相对两种估计各通过 2／6 个方向，均来自同一张肤色预期变化很弱的白砖墙人像。四个确有可测相反肤色响应的方向，没有任何比较方案同时达到增浓与减淡两项门槛。 [事前协议](../../experimental/adaptive-reference-20261113/orange-saturation-relative-protocol.md) · [本机实际成片](../../outputs/adaptive-reference-20261113/orange-saturation-relative-20261206-a/compare.png)

## 输入与交叉对照

RAWmakase 的公开 CC0 橙色色域清单有 6 份训练文件、1 份验证文件、0 份保留文件。原登记含雕塑、壁画和远处人物，其中只有 1 份明确描述可检查脸部的近距离实拍。清单登记了 Camera Raw 成片身份，实际成片未公开。本轮因此复用 3 张已核验的 Signature Edits 原图，用映色自身的 HSL 渲染器标定可复现变化。参考了 Agency Agents 的数据工程角色，将登记文件、拍摄内容、实际可读成片和可用肤色测区分开计数。 [公开清单与许可](https://github.com/pch/rawmakase-dataset/tree/5d7e5134a34e5e0a98729a711e0c4e238f9862ef#color-reference-sets) · [原实拍开发材料](2026-12-03-signature-portrait-opposed-grades.md) · [Agency Agents 数据工程角色](https://github.com/msitarzewski/agency-agents/blob/main/engineering/engineering-data-engineer.md)

每张目标搭配另外两张参考，正常 1.3、正常 13 号和两种自动饱和度估计均只用普通两图。绝对条件用橙色饱和度中位数的比值。相对条件先用红黄邻带的饱和度归一化。对照的离线重放额外知道参考前后图。各版本按同样的 80% 混合，先保存成片，之后读取目标标准图与测区。下面保留未编辑、增浓、减淡与编辑增量的联合门槛。

| 比较对象 | 全项通过 | 有可测肤色变化时，两个方向都正确 |
| --- | ---: | ---: |
| 映色稳定 1.3 | 0／6 | 0／4 |
| 映色 13 号 | 0／6 | 0／4 |
| 只比较橙色饱和度 | 2／6 | 0／4 |
| 按相邻色相归一化 | 2／6 | 0／4 |
| 已知参考前后图、三次映射重放 | 1／6 | 0／4 |

暗场目标的近白亮区仅 22 像素，低于既有 64 像素规则，因此两个方向的全项评分含缺测，脸部仍可比较。白砖墙人像的增浓、减淡期望在脸部均只有约 0.39 RGB8，低于 1 RGB8 的有效响应线。

## 能看到的收益和失误

- 用暗场参考调白砖墙人像时，13 号在未编辑参考下造成白砖墙 89.88 RGB8 的偏差，两个只调橙色的条件都保持该测区原样。此处可见的收益来自限定作用颜色，不能用来证明明显肤色调节得到复现。
- 用暗场参考的增浓版本调立柱旁人像时，脸部实际成片误差从 13 号的 36.35 降至相对估计的 1.43 RGB8。未编辑参考下仍有 4.44 RGB8 脸部误差。扣除该误差衡量这次增浓时，观测响应只有预期的 62.9%，未达到 75%。减淡侧也不足。
- 白砖墙人像作为参考时，将橙色饱和度降低会使有效橙色像素从 139 降至 29，低于已定 64，两个方向都弃判。相邻红黄读数也会随该控件变化。暗场例中相邻带的饱和度中位数从 0.208 降至 0.183 或升至 0.225。使用它们作分母会带入实际编辑信号。
- 已知参考前后图的三次重放也没过明显肤色的方向。暗场参考到白砖墙目标时，三次重放给原本应保持的浅色测区带来约 4 RGB8 误差。这个反例说明了宽范围三次映射在当前局部色域操作上的限制，不能把该误差归到自动识别单一环节。

结束相邻红黄饱和度归一化的固定规则，保留错调及真实效果微弱的案例。后续要验证的线索需要把可编辑色带与参考的拍摄颜色分开，并在脸部确实有可测响应的样例中同时通过增浓和减淡。课程候选和独立画质标准沿用当前版本。 [精简数值、弃判和哈希](2026-12-06-orange-saturation-relative-evidence.json)

## 复验

首轮输出及预测回执在 188.64 秒完成，评分因误传整组版本字典而退出。修正索引后用保存的成片复算，未替换首轮出片。反序全流程 242.37 秒。两轮 106 张 PNG 的 SHA-256 一致，数值逐字段一致。另复算了 750 项区域和状态记录，包括缺测，并通过 4 项工作台评分及 PNG 核验测试。照片、实际成片与完整诊断 JSON 只保留本机。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$research='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$env:NO_PROXY='127.0.0.1,localhost'
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$research/probe_orange_saturation_relative.py" $base "$base/orange-saturation-relative-repeat" --reverse
& .tools/adaptive-env/Scripts/python.exe -X utf8 -m unittest -q test_warmth_development_workbench
~~~
