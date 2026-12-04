# 识别器把真实默认显影和另一配方都误判为 Portra

2026-12-04。固定能重放 Portra 400 的渲染，训练小型分类器来判断普通参考照片应走哪条路径。两类模型都认出了 6 个 Portra 输入，也把 6 个 Gold 200 输入全部误判成 Portra。6 个默认显影输入没有一个判对。12 个参考迁移组合包含 6 个原生图方向和同一批图的 6 个重存方向，两种读数的完整成片达标均为 **0／12**。结束这组特征和训练方式。 [事前协议](../../experimental/adaptive-reference-20261113/redlamp-portra-joint-color-protocol.md) · [数字与成片身份](2026-12-04-redlamp-portra-joint-color-evidence.json)

## 测法

以前按颜色可达范围或反调后的自然统计打分，常把有意编辑漏判。这次从普通参考里测邻近像素亮暗变化，比较各颜色通道独立计数及联合计数。用四个拍摄来源构造 14 个采集状态，每个有默认、OpenStill 暖调和重放 Portra 三类版本，再保留默认文件视图和 JPEG85 重存视图，共 84 个输入。各来源总权重相同。全部不同光档和文件状态随来源留出，两个方法在留源检查中均为 28／84，默认类均为 0／28。 [既有实拍与重存控制](2026-12-04-warm-codec-training.md) · [已知配方如何重放](2026-12-04-redlamp-portra-scene-log.md)

真实发布检查使用三个 Redlamp 场景的默认显影、原生 Portra 和此前未用于拟合的 Gold 200。Gold 图板与 Portra 图板的默认画面几何一致，Gold 前后通过原梯度与关键点门槛。源片、相机、编码状态和标签都没有传给分类器，普通双图仍按同一强度出片。两种编码共 18 个参考，每个画面只算一个拍摄来源。 [作者同一批实拍](https://github.com/pdcgomes/redlamp/blob/a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f/docs/recipes/look-development.md#the-look-development-set) · [Gold 200 发布图](https://github.com/pdcgomes/redlamp/blob/a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f/docs/images/film/look-gold-200.jpg)

## 为什么整幅看起来更接近，仍要拒绝

用山水参考调花卉时，联合模型在参考开了 Portra 的情况下让整图误差从 13 号的 6.10 降至 2.18 RGB8。但用同一张山水的默认显影作参考，模型也套了同一张表。此时目标整图相对原色已偏离 7.12 RGB8。两张候选成片相同，编辑开关的实际响应是零。联合模型有两张夜景默认视图未触发 Portra，但分别被选为其他配方或无法判断，仍回退到 13 号。只按分类分差拒绝这批全部错误的 Portra 判断，原分数至多能留下 1／6 个正确的 Portra 输入，低于预设 5／6。该检查只读已经保存的分数，本轮没有改阈值重跑。 [默认参考的误调](../../outputs/adaptive-reference-20261113/redlamp-portra-joint-color-a/flowers-from-landscape/native-joint-off.png) · [同一场景的有意调色](../../outputs/adaptive-reference-20261113/redlamp-portra-joint-color-a/flowers-from-landscape/native-joint-on.png)

在只有已知配方的情况下，Redlamp 渲染仍可用于配方已核验的开发对照。要直接用于自动调色，得先有证据区分参考默认显影和多种真实后期。当前模拟训练样本与真实发布图的相机、原生显影及颗粒差异没有逐一隔离，不能把失败归结为单一编码因素。独立封存素材、肤色、自然度和视频尚未验证。

## 验证与复跑

正序和反序全流程各耗时 151.75 和 150.50 秒。包含生成训练样片、拟合、JPEG 重存、正常工作台导出及评分。首次估计的三分钟够一遍，两遍合计约五分钟。两次正常 JPEG 回执解析一致，85 项固定图与记录逐件同哈希。另复核 48 个出片分支及 40 条区域指标。同图保持检查通过。权重、原图和成片保留本机，Git 仅保存代码、数值与文件摘要。

沿用[前轮环境和表资产](2026-12-04-redlamp-portra-scene-log.md#可复验记录)。训练归档为本机 `warm-codec-training-input`，外部发布板及裁片沿用前轮路径。如补取 Gold JPEG，先核对本轮协议的 Git blob 及长度。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/probe_redlamp_portra_joint_color.py'
$python = '.tools/adaptive-env/Scripts/python.exe'
& $python $driver $base "$base/redlamp-portra-joint-recheck-a"
& $python $driver $base "$base/redlamp-portra-joint-recheck-b" --reverse
~~~
