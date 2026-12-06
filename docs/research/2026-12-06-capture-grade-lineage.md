# 真实换灯与作者调色的训练覆盖

现有资料足以复核两类问题：有可靠编辑前后图时能否重放，以及普通参考会不会把现场灯色当成后期风格。若要训练模型区分两种相近的变化，当前通过配准、颜色方向和幅度门槛的证据主要来自室内浅色物。**核查范围内没有合格的脸颊近似换灯对照。** Gros 白幕的两张拍摄底图与此前模型在三个折使用的文件逐字节相同，新训练复核须保持 Gros 整组留出。 [事前协议](../../experimental/adaptive-reference-20261113/capture-grade-lineage-protocol.md) · [可复验的开发清单](2026-12-06-capture-grade-lineage-evidence.json)

| 已有资料 | 按什么单位计数 | 可以用于什么 |
| --- | --- | --- |
| 真实拍摄两档与程序冷暖、饱和、对比度 | 4 个拍摄来源，7 个内容组和 14 张拍摄底图。每折每臂的 216–324 条样本来自 4–6 个内容的派生。 | 检查程序编辑下的保色与响应，以及原始来源整组留出。真实 Gold 200 作者效果在旧两训练臂上仍未达标。 |
| SyncLight 与 MIT 的草叶、雪地选择性编辑 | SyncLight 5 个房间、10 个拍摄状态及 30 份显影图，三房拟合用 18 份，两房留出用 12 份。MIT 另两间房 4 个拍摄状态和 12 份不同显影。 | 草叶四个已知类型下可重放的正例、复印室的迁移不足、客厅的雪地保色负例。全部已经用于开发。 |
| 可区分相近换灯与后期的实拍 | 已核实 MIT 左墙、Gros 左白幕、MIT Kingston 灰球与陶盆。按原始场景计 3 组，保守按采集来源计 2 类。 | 检查同一区域真实灯色与有意后期接近时的输出。这几组的合格区域均不含脸颊。 |
| Gold 200 与 REPID 原作者 | 2 个公开编辑来源，各 2 个原始内容，可以组成 4 个有向重放。 | 检查真实作者风格能否被当前方式表达。普通 13 号联合通过 0／4，提供参考前后图的旧对照通过 4／4。 |

旧连续调色按来源留出的四个折仍成立。此次发现的复用发生在不同实验之间：同一对 Gros 底图用于白幕近似对照，同时进入 Ambient6K、MIT 和 UW 留出时的拟合数据。验证有没有学到新的跨人像能力时，不能换了实验文件名就把这些照片当作没见过。已有准入回执中的 52 项比较全部复核，新增符合逐像素条件的仍为零。 [旧训练拆分](2026-12-04-real-capture-continuous-grade.md) · [52 项准入](2026-12-03-opposed-capture-edit-admission.md) · [MIT 灯位筛查](2026-12-05-mit-complete-lamp-screen.md)

## 下一轮试验怎样使用这些资料

若继续用已有资料，先用四个已知编辑重放过线的草叶方向检验有意改色，再用 Kingston 与旧白墙检查误染。Gold 200、REPID 的作者成片用于保住真实颜色关系；数据分折时，每个公开来源的两张图及全部正反方向共用同一组。现有三个全图旋钮在拿到作者成片后仍无法过线，扩大这套训练缺少依据。 [全图旋钮的表达上限](2026-12-04-continuous-grade-brightness-bound.md)

本次也核查了三条外部补料路径。PolyU 的研究记录了 8 位人物的双灯人像和前景／背景光色，但当前公开资料未找到逐帧文件、可核验分组和下载许可入口。FaceOLAT 完整发布有学术申请流程，单灯捕获也需要先核验是否符合近幅度色彩对照。POLAR 的 Hugging Face 入口仍标为预览，完整发布另有请求流程。三者都没有进入本机训练。 [PolyU 采集论文](https://doi.org/10.2352/CIC.2025.33.1.15) · [FaceOLAT 数据页](https://gvv-assets.mpi-inf.mpg.de/FaceOLAT/?page_id=12) · [POLAR 发布说明](https://github.com/Rex0191/POLARNet/blob/main/OLAT_data_processing/README.md#polar-dataset-download)

因此新增拍摄最有价值的是两组独立人物的近幅度换灯，同时让脸颊和同画面的浅色物都能复测。沿用原试拍方案，固定机位和曝光，先拍 A 灯、B 灯、再拍 A 灯确认漂移，两灯档各保留后期开关。设备和人物到位后，每组试拍与显影约 20–30 分钟。第一组先按原框核对方向、幅度和覆盖，避免积累大量无法使用的照片。现有资料继续用于开发对照，正式独立库没有打开，也没有产生候选成片。 [既有试拍条件](2026-12-03-opposed-capture-edit-admission.md#下一批先取怎样的照片)

## 复核

两次以不同的回执读取顺序输出相同的 JSON，核对 9 份主回执与其引用的输入身份。另从原回执复核 4 折训练成员和样本计数，检查 52 项颜色与覆盖门槛以及两个已登记合格来源。首次读取作者成绩时没有按回执的嵌套字段取值，脚本在写报告前退出，修正读取路径后复验。此次只核查已有开发资料，普通双图、真人评价、视频和 PR 的完整交付标准继续沿用。

沿用[既有研究环境](2026-12-06-equalizer-cross-channel-edge.md#本机复现)，在仓库根目录运行，并分别使用两个新回执路径。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$research/audit_capture_grade_lineage.py" $base "$base/capture-grade-lineage-repro-a.json"
& $py -X utf8 "$research/audit_capture_grade_lineage.py" $base "$base/capture-grade-lineage-repro-b.json" --reverse
~~~
