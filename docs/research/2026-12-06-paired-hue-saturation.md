# 有参考前后图时，单色段饱和度编辑可以准确重放

上一轮里，即使把参考原片交给通用三次颜色映射，四个可测脸部方向也没同时再现增浓和减淡。这次保持参考前后图、目标、强度和评分不变，拟合时改用映色的手动调色表达。八个色段和全局饱和度各拟合一个数值，由参考图的两组交错棋盘块分别选择和验证。程序在三张实拍参考的六个已编辑状态中均恢复了橙色饱和度的 −50 或 +50。留格像素误差为零，三个未调参考均保持原样。 [事前协议](../../experimental/adaptive-reference-20261113/paired-hue-saturation-protocol.md) · [上轮自动双图与三次颜色映射结果](2026-12-06-orange-saturation-relative.md)

| 检查 | 已知参考前后图，三次映射 | 已知参考前后图，只拟合一个饱和度控件 |
| --- | ---: | ---: |
| 六个跨图配对，未编辑、增浓、减淡全项通过 | 1／6 | 4／6 |
| 四个明显肤色配对，增浓和减淡均正确 | 0／4 | 4／4 |

在立柱旁人像中，增浓和减淡让脸部平均改变约 8.09 RGB8。相应成片与目标的预设编辑逐像素相同，浅色区域也符合这项编辑的幅度。白砖墙人像的脸部变化仅 0.39 RGB8，仍低于有效响应线。暗场人像的两对脸部响应也正确，但浅色区只有 22 像素，低于既定的 64 像素要求，两个配对仍判全项未通过。 [本机成片对照](../../outputs/adaptive-reference-20261113/paired-hue-saturation-20261206-a/compare.png)

两份 Gold 200 和两份 REPID 的作者成片均未被接收为单色段或全局饱和度编辑。四个最优拟合的留格误差为 13.69–23.01 RGB8，超过 0.5 的上限。其中一个 REPID 候选也选择了橙色，但其留格误差为 17.02。仅看所选色段会误读真实编辑。 [参考资料身份](2026-12-06-authored-reference-original-axes.md)

这组正例原本就由同一编辑器制作，结论限于该编辑参数族。实验明确了两点。使用与原操作相符的控件，可以避免当前三次映射在局部色域上的漏调。普通参考图能否提供足够的信息来判断实际色段与力度，仍是另一个问题。保留这个对照作为后续检验工具，结束红黄邻带比值和通用三次拟合作为这一操作的重放路线。在取得能区分拍摄颜色与后期意图的新证据前，课程版继续使用原处理。 [数值与校验摘要](2026-12-06-paired-hue-saturation-evidence.json)

## 复现

复用上一轮受控实拍及验收脚本所需的本机环境。程序先保存 18 张目标成片，随后读取冻结的预期图和测区。成片只保留本机。以下命令从项目根目录执行。

正序和反序运行分别用时 64.97 秒、66.77 秒。两次的 18 张成片、对照图和两份数值记录一致。用旧输入另算 80% 混合，与 18 张落盘成片逐像素一致。4 项已有工作台评分测试通过。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$research='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$research/probe_paired_hue_saturation.py" $base "$base/paired-hue-saturation-repeat" --reverse
& .tools/adaptive-env/Scripts/python.exe -X utf8 -m unittest -q test_warmth_development_workbench
~~~
