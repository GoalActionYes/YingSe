# 有监督的单张参考定位仍无法区分局部加暖与原有颜色

用配对前后的实际色度差，训练一个从单张参考定位局部暖色的小型读出。两种读出都找准 6／6 张暖肤参考，也在 6／6 张未编辑人像上报出局部暖色。四张暖墙仍全漏，整图 Film B 六张全被误报。加入已有 DINOv2 特征后，没有任何一张在预先设定的定位和误报判据上优于颜色读出。停止这套方案，未进入目标调色。[事前协议](../../experimental/adaptive-reference-20261113/supervised-reference-warmth-protocol.md) · [数值与身份](2026-11-30-supervised-reference-warmth-evidence.json)

## 为什么改用编辑前后差做监督

旧方法在参考图中找比周围更暖的区域。它有时能定位脸颊或彩灯静物，却会把原有物体色误报成后期编辑。实际开关差能直接标记发生变化的位置，因此这轮用它训练参考侧读出。此前的空间训练用目标成片做监督。本轮不改目标渲染，不判断预设名称，只看参考这一侧的有意局部暖色是否能被识别。[旧暖峰定位](2026-11-29-reference-warmth-localization.md) · [以目标成片监督的旧方案](2026-11-24-positional-warmth-formal.md)

两臂读取相同的 Lab 图块颜色和邻域颜色差，第二臂增加冻结的 DINOv2 视觉特征。岭回归估计 a*、b* 差。在训练折中，局部开关用同灯前后的实际差作为监督，未编辑参考与整图 Film B 的局部暖色标签为零。Film B 仍保留为有效全局风格。局部开关来自项目用固定真实照片及编辑器参数制作的控制。每次留出整个拍摄来源，只从留出参考自身计算颜色与视觉特征。MIT 和 Beyond RGB 各留 4 张，Gros 同时留暖肤和 Film B 共 24 张，FAU 留 12 张，两组布景共享来源。折内对重复图片去重，跨折核对已知拍摄家族及相同像素身份。

## 实际定位和误报

| 检查 | 旧多尺度暖峰 | 颜色监督 | 颜色加视觉监督 |
| --- | ---: | ---: | ---: |
| 暖墙定位 | 0／4 | 0／4 | 0／4 |
| 暖肤定位 | 4／6 | 6／6 | 6／6 |
| FAU 局部暖色定位 | 5／6 | 1／6 | 1／6 |
| 未编辑浅墙误报 | 4／4 | 4／4 | 4／4 |
| 未编辑人像误报 | 6／6 | 6／6 | 6／6 |
| 未编辑 FAU 色灯静物误报 | 6／6 | 0／6 | 0／6 |
| Film B 关态／开态误报 | 6／6，6／6 | 6／6，6／6 | 6／6，6／6 |

两臂都多定位了 2 张暖肤，丢掉 4 张旧方法已定位的 FAU 正例。视觉臂额外接受了 1 张 FAU 开态，但位置与方向未达联合要求。在开放作普通参考时，暖肤开关两张图的预测区域交并比中位数仍为 0.76（颜色）和 0.73（颜色加视觉）。两臂也把 MIT 复印室要加暖的左墙漏掉，转而标记复印机上的暖色物品，开关前后的普通参考都会触发。[人像开关及定位](../../outputs/adaptive-reference-20261113/supervised-reference-warmth-final-a/skin-2-cold.png) · [MIT 暖墙及误报](../../outputs/adaptive-reference-20261113/supervised-reference-warmth-final-a/wall-mit-cold.png)

## EGM 复核及决定

EGM 指出原始编辑差在缩略图上可定位，仍要证明缩到模型图块后能读出来。补充离线检查将已知的色度差先用面积采样缩到相同图块，再双线性放回缩略图。沿用全部门槛，暖墙 4／4、暖肤 6／6、FAU 3／6。图块和后处理在暖墙及暖肤上具备表达这批局部控制的能力，FAU 至少还存在分辨率与读出限制。这个对照直接给出已知编辑差，只用于解释失败。

只有暖墙来自两个不同拍摄来源。暖肤、Film B 与 FAU 的数据还是与其各自来源绑定，留出时也可能漏见编辑类型。现有案例中的真实换灯没有提供足够的同位置、同方向匹配；这一点限制对现场照明与后期编辑的归因。本轮两个学习臂均未过门槛，保留其反例和诊断。再开展这类训练，优先补齐在同一局部同时有真实换灯和有意暖色开关的成片，并按原片身份留出。现有产品和既定完整验收要求继续使用原版本。[真实换灯与后期暖色的已知差别](2026-11-29-coincident-light-edit.md) · [已有两图出片入口](2026-11-29-warmth-development-workbench.md)

## 复现与核验

初次启动时，颜色科学库在缺少 Matplotlib 的环境注册了占位模块，Transformers 后启动时拒绝该模块。首次退出发生在提取视觉特征前。先导入现有 DINOv2 类即可运行，两项依赖和原模型均沿用本机版本。EGM 复核后把旧评分文件的读取移到全部留出预测回执落盘之后。训练用的开关差原本就只从其他来源拟合。调整前后的预测回执逐字节一致。运行期文件打开记录核对旧评分文件在回执之后的两次读取，另核对四折的训练范围。照片和配对登记在训练前载入，核查未作通用文件系统隔离。

最终两遍各约 5.17 秒和 10.59 秒，包含本机素材读取、冻结特征提取、小型回归求解、落盘和定位评分。两遍共核对 88 张预测掩膜、22 张图板和两份 JSON，112 文件逐字节一致。另核对掩膜几何、开关误报和持有来源，现有密集描述与工作台评分测试共 11 项通过。未修改或训练 DINOv2，数据、权重及本机图板不随提交上传。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:USE_TF = '0'
$launch = 'from transformers import Dinov2Model; import runpy,sys; runpy.run_path(sys.argv.pop(1),run_name="__main__")'
& ./.tools/vision-advisor-env/Scripts/python.exe -c $launch experimental/adaptive-reference-20261113/probe_supervised_reference_warmth.py $base "$base/supervised-reference-warmth-new"
~~~

补充图块检查复用该脚本中的缩图、色彩转换和定位函数。用 `cv2.INTER_AREA` 将开关 Lab 差缩到 `DenseAnchorModel.extract` 返回的行列数，再用 `cv2.INTER_LINEAR` 放回缩略图，调用相同的 `proposal` 和 `evaluate`。
