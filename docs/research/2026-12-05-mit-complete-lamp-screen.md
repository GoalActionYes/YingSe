# 完整灯位筛查找到一组近似后期暖调的实拍对照

在两份以前只取两个灯档出片的 MIT 场景归档里，核对全部 50 张 JPEG。固定两张后期调色表和每场景两处测区，共比较 **2,400 项有向灯位与配方**。Kingston 的 **8→0** 和 golden-hour 形成唯一通过主区域及位置检查的组合，两个测区都过线。判定依据来自前一轮的方向、幅度和覆盖要求。 [事前协议](../../experimental/adaptive-reference-20261113/mit-complete-lamp-screen-protocol.md) · [原数据说明与许可](https://projects.csail.mit.edu/illumination/) · [数值证据](2026-12-05-mit-complete-lamp-screen-evidence.json)

| 实拍测区 | 换灯 RGB8 中位变化 | 后期 RGB8 中位变化 | 方向余弦 | 编辑／实拍幅度 | 四态有效覆盖 |
| --- | --- | --- | ---: | ---: | ---: |
| Kingston 灰球 | [+8, +2, −4] | [+8, +1, −8] | 0.941 | 1.239 | 100% |
| Kingston 陶盆 | [+7, +3, −3] | [+7, +1, −6] | 0.922 | 1.133 | 100% |

实拍缩图梯度余弦为 0.933，两个检测方向、两轴的最大位移为 0.264 缩图像素。Kingston 有四项达到主区颜色条件，其中三项未通过位置条件。主实验场景的白桌面没有过原颜色条件的组合。一个场景的多个灯档仍只算一个开发来源。此处比较 JPEG 上真实拍摄状态的差异，灯位同时影响照度、阴影和色偏。

## 两张现有目标的实际成片

选定参考的四个状态分别从 13 号正常入口出片，默认微调及 80% 强度一致。标准编辑与区划在出片后用于评分。13 号与减半在两个目标上都未通过联合门槛。 [白墙成片](../../outputs/adaptive-reference-20261113/mit-complete-lamp-20261205-a/compare/mit/kingston_dining10-08-00-golden-hour/compare.png) · [人像成片](../../outputs/adaptive-reference-20261113/mit-complete-lamp-20261205-a/compare/gros/kingston_dining10-08-00-golden-hour/compare.png)

| 目标与参考状态 | 13 号未编辑偏色 | 减半未编辑偏色 | 13 号风格幅度 | 减半风格幅度 |
| --- | ---: | ---: | ---: | ---: |
| MIT 左白墙，灯位 0 | 6.95 | 3.47 | 39.7% | 17.9% |
| Gros 左脸颊，灯位 0 | 16.89 | 8.36 | 24.0% | 12.1% |

误差单位为 RGB8 MAE。参考里真实换灯和有意改色接近时，简单减半仍留下明显偏色，同时让应有的暖调更弱。新增的 Kingston 组合可作为室内压力回归。它没有参考人物肤色，且两个旧场景来自同一作者数据集，不能填补开训所需的独立真人来源。现有照片、真人评价与视频的正式目标保持原定范围。

## 复现

两遍完整运行约 58.98 秒和 48.64 秒。筛查与出片报告及 28 张有效 PNG 逐字节一致。核对 50 个 ZIP 成员的 SHA-256。另从落盘图片复算入选组合的两处配对、40 组目标测区读数和两个同图像素保持结果。四项工作台已有测试通过。运行回执保留执行时本机协议的 CRLF 字节哈希。Git 检出时协议换行为 LF，该字段随字节变化。

沿用[既有研究环境与 OpenStill 色表](2026-12-04-linear-lamp-mix.md#复现与回退)，从仓库根运行。完整参考、成片和资格逐项记录留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_mit_complete_lamp_screen.py" $b "$b/mit-complete-lamp-repro-a"
& $py -X utf8 "$r/probe_mit_complete_lamp_screen.py" $b "$b/mit-complete-lamp-repro-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~
