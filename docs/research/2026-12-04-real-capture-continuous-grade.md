# 真实换拍摄状态加入小模型训练后，整图误差下降，风格仍漏调

2026-12-04。把真实两档拍摄加入训练后，24 个留出参考状态的平均整图误差由 8.97 降到 8.16 RGB8。只有 Gros 基准档的未编辑状态完整通过；所有有意冷暖编辑、所有四个来源的完整组合及两组真实作者配方均未通过。停止这套固定训练组合。 [事前方案](../../experimental/adaptive-reference-20261113/real-capture-continuous-grade-protocol.md) · [数值与权重指纹](2026-12-04-real-capture-continuous-grade-evidence.json)

## 两组各学什么

用 MIT、Gros、Ambient6K 和 UW 四个既有来源共七个场景。每场的每个真实拍摄状态各有 27 种由程序生成的版本，三个量分别用来改变冷暖、饱和度和对比度。另核对 14 张状态图的零操作逐像素保持和每张的 27 个版本互不相同。只有数字编辑经过控制，真实拍摄组之间也含环境光、曝光或相机处理变化。

每次留出一个整来源。控制臂读同一场景的同一档拍摄两次，另一臂在相同样本额度内分别读两档实拍。八次训练使用相同的三层小卷积结构，以 CPU 完成每个模型 160 次更新。留出的有意冷暖各采用一种训练未用的混合比例。预测只读参考 JPG 或 PNG 的 RGB，目标图只用于生成结果，没有用人脸测区或标准答案预测。当前实际评估导入的是冻结的 PNG；JPEG 可靠性不由本次结果证明。 [四个拍摄来源](2026-12-04-warm-codec-training.md#拍摄及训练边界)

## 软件基线与候选成片

| 比较 | 24 个状态的整图误差，RGB8 | 完整通过状态 |
| --- | ---: | ---: |
| 1.3 正常导出 | 17.24 | 0／24 |
| 13 号正常导出 | 15.22 | 0／24 |
| 13 号固定减半 | 8.57 | 0／24 |
| 同档重复训练 | 8.97 | 0／24 |
| 真实两档训练 | 8.16 | 1／24 |

Gros 基准档参考，使用两档训练后，未编辑状态的整图误差由 5.30 降为 2.31 RGB8，达到该状态门槛。打开暖调后，整图离标准只有 2.16 RGB8，但从关到开的真实风格变化只传出约 54%，浅色区约 56%，均低于事前最低 75%。MIT 未编辑参考仍使目标人像肤色偏 5.60 RGB8、亮近中性色偏 6.80。由此可见，整体误差下降没有同时解决误染和漏调。 [四个来源的实际成片](../../outputs/adaptive-reference-20261113/real-cap-grade-b/compare.png)

另用两个真实 Gold 200 配方方向评估两个训练臂。它们没有进入训练或模型选择。两档训练室内目标的打开态浅墙误差为 19.12 RGB8，室外目标打开态右脸颊为 33.48，两方向均未通过。配方可能超出这三个简化调色量的表达范围，本轮无法把这一失败单独归因于数据覆盖或参考预测。 [作者前后图及既有软件对照](2026-12-03-pixls-creator-gold200.md) · [本轮作者成片](../../outputs/adaptive-reference-20261113/real-cap-grade-b/author/compare.png)

稳定版及 13 号使用原工作台正常导出，两个学习臂由研究程序生成同尺寸 PNG。两臂都未进入软件候选，模型权重只存本机。保留较少误染的例子及全部漏调反例。完整照片、真人自然评价、视频和发布验收仍待符合门槛的彩色候选。

## 复现

沿用真实来源和本地研究环境。计算采用相同随机种子、批次索引及同档对照预算。每遍训练并生成完整成片，验证脚本重新读取 PNG、核对留出组及权重身份，并从文件复算区域误差。

两遍分别用时 145.26 秒和 139.45 秒，158 张成片和对照 PNG 逐字节一致。两遍的 16 份权重通过哈希和训练划分检查，另从落盘 PNG 复算 1,144 项区域指标。原工作台和渲染测试共 8 项通过。准备阶段修正了 NumPy 堆叠生成器的调用，修正发生在训练之前。两遍完整结果的 JSON 按字段内容复核，用例的落盘顺序有所不同。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$root = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$env:CUBLAS_WORKSPACE_CONFIG = ':4096:8'
$py = './.tools/adaptive-env/Scripts/python.exe'
$first = "$base/real-cap-grade-replay-a"
$second = "$base/real-cap-grade-replay-b"
& $py "$root/train_real_capture_continuous_grade.py" $base $first
& $py "$root/train_real_capture_continuous_grade.py" $base $second --reverse
& $py "$root/verify_real_capture_continuous_grade.py" $base $first $second
~~~
