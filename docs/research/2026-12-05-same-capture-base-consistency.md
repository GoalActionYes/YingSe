# 底色随冷暖编辑少漂移，实拍保色和风格仍未联合通过

两组用相同的 195 张原片、相同批次和相同初始化训练。候选额外要求同一原片的两份输入估出相近的底色。真实换灯的人像和白墙各自出片后，候选和同批对照仍是 **0／10** 个完整目标组通过。底色随编辑变化确实减少，但遇到未编辑参考时，原有受光和颜色估得更差。这是继增加同原片编辑稿覆盖之后的第二轮。停止这套轻量底色估计与三次重放组合，不接入产品。 [事前协议](../../experimental/adaptive-reference-20261113/same-capture-base-consistency-protocol.md) · [上一轮](2026-12-05-many-edit-base-reconstruction.md)

## 人像和白墙实际成片

| 登记案例与测区 | 13 号 | 13 号减半 | 同批对照 | 加一致性 |
| --- | ---: | ---: | ---: | ---: |
| Gros 右脸颊，未编辑参考误染 | 26.76 | 13.38 | 3.16 | 4.27 |
| 同一右脸颊，有意加暖幅度 | 115.9% | 58.2% | 20.0% | 39.5% |
| 同一右脸颊，有意加冷幅度 | 36.0% | 16.2% | 47.1% | 10.5% |
| MIT 复印室右墙，未编辑参考误染 | 44.63 | 22.29 | 4.66 | 12.57 |
| 同一右墙，有意加暖幅度 | 36.2% | 20.1% | −5.5% | 7.5% |
| 同一右墙，有意加冷幅度 | 92.1% | 45.3% | −61.2% | 187.4% |

误染指成片相对目标原图的 RGB8 平均绝对差。风格按有意编辑参考与未编辑参考的成片差计算，75%–125% 为原有幅度范围，负值代表方向相反。人像上加暖由弱变得稍强，加冷却几乎消失。复印室右墙修正了冷调方向，却过调到约 1.87 倍，同时未编辑时误染增加。 [人像对照](../../outputs/adaptive-reference-20261113/same-capture-base-consistency-20261205-a/gros-compare.png) · [白墙对照](../../outputs/adaptive-reference-20261113/same-capture-base-consistency-20261205-a/mit-compare.png)

Gros 的 36 个跨人物方向、MIT 的 24 个跨房间方向，在 13 号、减半、同批对照和候选中均无成片通过全部分区和整图标准。每臂的完整组为 0／6 人像和 0／4 室内。MIT 候选有 3／70 项可测风格投影达到幅度区间，对照为 0／70，13 号为 10／70。Gros 的两训练臂均为 0／132。全部反例保留在落盘评分中。

## 底色变化减小的代价

| 开发来源 | 估计底色吸收风格的幅度中位数 | 未编辑参考底色误差均值 | 保持目标换灯差，3 RGB8 内的区域数 |
| --- | ---: | ---: | ---: |
| Gros，同批对照 → 加约束 | 73.4% → 49.0% | 7.40 → 17.43 | 33／36 → 10／36 |
| MIT，同批对照 → 加约束 | 84.4% → 49.3% | 4.30 → 11.89 | 19／20 → 16／20 |

吸收幅度是把预测底色随编辑的差投影到已知编辑方向，取冷暖合并的绝对值中位数。换灯差用同一未编辑参考对目标的两种真实灯光各自出片，再比较登记区域相对各自原图的颜色变化，用于核查目标的原有受光是否被改坏。Gros 三人和 MIT 两间房都沿用登记区域，分别计入 36 和 20 项未编辑参考比较。两组确实变得更一致，但代价包括偏离实拍底色和减弱对真实换灯的保留。

在已有 Gros 离线诊断中，给出真实参考前图再重放，24 个有意编辑方向中 19 个达到单图完整门槛。以上表同一人像为例，知道底色时的暖调与冷调也仅保留 59.3% 和 62.3%。两个结果一起说明后续应分别检查参考是否提供可靠的编辑信号，以及已知变化能否在目标上达到正确幅度。新的普通双图候选需要先取得在真实换灯与有意编辑之间可复验的新信号，再估训练投入。继续更换本组合的损失权重、批量或种子缺少依据。 [已知前图上界与反例](2026-12-03-gros-capture-opposed-grades.md#已知参考编辑前后的诊断)

## 范围与复现

每臂 300 次更新，两臂共用的批次含 1,742 次未编辑原片输入和 580 种不同编辑稿。训练和推理不读取这些开发目标的标注，已知编辑、目标成片和区域只用于评分。10 个目标在两臂中共 20 张同图逐像素保持。研究脚本生成候选 PNG，13 号沿用已核对的实际软件导出。本轮没有独立图片、真人评价或视频证据。训练银行、权重、图板和全量成片留在本机。 [数值、文件哈希与复核](2026-12-05-same-capture-base-consistency-evidence.json)

正、反两遍各耗时 292.42 和 295.09 秒，包含两臂训练、静态出片和评分。200 张 PNG、两份权重和三份结果记录逐件同哈希。另从落盘成片复算 30 项未编辑整图误差及登记人像与墙面 24 项分区读数。既有评分测试 4 项通过。

从仓库根目录运行。银行和实拍源的准备方法见[上一轮记录](2026-12-05-many-edit-base-reconstruction.md#实验范围)。第二次使用新目录及 `--reverse`。

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '4'
$py = './.tools/adaptive-env/Scripts/python.exe'
$bank = "$b/many-edit-base-bank-20261205"
& $py -X utf8 "$r/probe_same_capture_base_consistency.py" $b $bank "$b/same-capture-base-consistency-repro-a"
& $py -X utf8 "$r/probe_same_capture_base_consistency.py" $b $bank "$b/same-capture-base-consistency-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~
