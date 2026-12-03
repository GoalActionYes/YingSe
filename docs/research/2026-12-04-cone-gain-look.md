# 改变颜色增益坐标能改善一处肤色，整组画质仍未过线

Gros 暖灯目标用冷灯下的参考学调色时，右脸颊误差从三次拟合的 4.38 降至 **2.99 RGB8**，刚达到 3 RGB8 的区域误差线。用相同三个参数在线性 RGB 拟合为 4.43。变换随后只传出了该脸颊预期编辑幅度的 **48.8%**，左白幕绝对误差从 2.46 增至 4.95。这套固定 CAT16 增益结束研究，未进入软件。 [事前协议](../../experimental/adaptive-reference-20261113/cone-gain-look-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/cone-gain-look-final-a/compare.png)

## 实际比较

固定参考编辑前后图、原目标、16×16 棋盘取样、线性 RGB 拟合误差和 80% 强度。两臂都是三个增益。一个直接乘在线性 RGB 上，另一个先转入 CAT16 响应坐标后乘增益，再转回线性 RGB。CAT16 臂的变换在原 RGB 中可以产生通道之间的影响，因此增加了上一轮固定混合所缺的一类颜色变化。这里只使用 CAT16 坐标矩阵，保留 1.3／13 号的已有导出和评分流程。出片后才打开本方向的目标答案和测区。 [原方向混合的缺口](2026-12-04-two-direction-replay.md) · [CAT16 原论文](https://doi.org/10.1002/col.22131)

| 固定测区 | 旧三次拟合 | 线性 RGB 增益 | CAT16 增益 |
| --- | ---: | ---: | ---: |
| Gros 暖灯目标、冷灯参考，右颊误差 | 4.38 | 4.43 | 2.99 |
| 同组合，右颊有意编辑响应 | 89.5% | 38.9% | 48.8% |
| 同组合，左白幕误差 | 2.46 | 5.10 | 4.95 |
| Gros 整组最大目标换灯残差 | 3.10 | 3.67 | 2.95 |
| MIT 换灯目标、换灯参考，整图有意编辑响应 | 105.6% | 54.8% | 51.8% |
| REPID 0804 户外人像，脸部误差 | 0.66 | 3.96 | 4.15 |
| REPID 1831 室内人像，脸部误差 | 0.47 | 4.55 | 5.23 |

误差与换灯残差以 RGB8 计。响应衡量成片沿着真实调色方向实际变化了多少，合格范围为 75%–125%。Gros 的右颊绝对误差和最大目标换灯残差过了各自的 3 RGB8 线。两种增益仍让同组肤色的风格响应和白幕质量退化。MIT 的 CAT16 绝对误差多处小于 3，仍因暖调响应不足失守。MIT 与 Gros 的四份参考上，两臂的棋盘留出均达标，说明参考图拟合准确也不足以保证目标图保住有效风格。

两张 REPID 的公开编辑参考在两个增益臂上都未通过参考留出，CAT16 分别为 5.27 和 5.94 RGB8。保留失败成片。MIT、Gros 两个完整换灯组及 REPID 两个公开编辑方向均未达到事前联合门槛。这个结果只约束固定的全局三增益。后续若继续检查新增颜色方向，应能同时保住浅色区和编辑幅度，并验证能否从普通参考里观察到足够信息。 [详细数值与文件哈希](2026-12-04-cone-gain-look-evidence.json)

## 复验与范围

正反两遍各约 36 秒，20 张候选 PNG、1 张对照板和 2 份 JSON 共 23 件逐文件一致。用单独的正规方程复算 12 次拟合，最大系数差 `2.89e-14`。另从保存成片重算全部 92 条候选测区记录，核对误差和响应。已知无编辑前后图在所有候选目标上逐像素保持，原评分工作台的 4 项测试通过。图片属于已用开发素材，额外使用参考前图，尚未进行普通双图候选、独立人评或视频验收。

复用 `target-lamp-crossed-look-a` 和 `repid-replay-d` 两份已核验的本机工作台目录。执行环境沿用此前的 [仿射与色格研究](2026-12-03-affine-lattice-look-replay.md#复现)。工作台基线直接读取既有正常导出并核对身份，本次未替换基线。输出目录需为新目录。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$root='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$py='.tools/adaptive-env/Scripts/python.exe'
& $py "$root/probe_cone_gain_look.py" $base "$base/cone-gain-look-recheck-a"
& $py "$root/probe_cone_gain_look.py" $base "$base/cone-gain-look-recheck-b" --reverse
~~~
