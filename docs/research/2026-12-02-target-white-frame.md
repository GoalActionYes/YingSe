# 保护相框能消除布局干扰，固定检测漏掉真实白框

在 13 号既有素材存储、分析和渲染上，用同一照片有框与无框的版本比较。普通路径会明显染色白框，也会改变照片内容。两个添加纯白相框的开发用例能正确识别并保框。原本带框的 Linus 发布图未通过自动识别，直接回到普通 13 号。整体适用性未过线，停止这套检测规则。 [事前协议](../../experimental/adaptive-reference-20261113/target-white-frame-protocol.md) · [发现白框的上轮诊断](2026-12-02-portrait-blue-headroom.md)

## 四种成片把框色和内容影响分开

比较目标的整图普通出片、只复原框色、自动判框后只对内容出片，以及无框版直接普通出片。自动与普通路径使用独立素材存储及分析缓存，参考都用原来的单张图片，强度固定 80%。独立检查证实六组跨内容对照的无框与有框输入均无同画面拟合。这里的误差基准是同一内容的普通无框输出，表示相框对同一算法的影响。

| 固定目标 | 普通白框与原白框差，RGB8 MAE | 普通内容与无框出片差，RGB8 MAE | 自动路线 |
| --- | ---: | ---: | --- |
| Linus 原发布白框，两次作者显影 | 80.86／83.68 | 5.36／5.38 | 两张均回退 |
| Gros 实拍白幕，外加白框 | 42.04／34.23 | 2.66／2.83 | 两张均逐像素保框与内容 |
| MIT 实拍浅墙，外加白框 | 39.96／35.29 | 4.25／4.97 | 两张均逐像素保框与内容 |

只复原框色使三组白框均恢复纯白，内部像素完全沿用普通有框成片。明确 Linus 的真实内容矩形后，把独立无框出片按该矩形放回原图，框色和内部两项差分别为零。第四列是使用已登记范围的离线演示，当前自动路径仍等同第一列。Gros 和 MIT 在自动保框时也取得与无框路径相同的输出，所以同参考风格响应保留到像素。两组内容差超过 3 RGB8，说明只把框涂回白色会保留部分由相框引起的内容影响。由于出片控制同时改变了目标分析和渲染区域，这里只量化二者的合计影响。 [Linus 本机四列对照](../../outputs/adaptive-reference-20261113/target-white-frame-layout-verified/comparison.png) · [MIT 本机成片](../../outputs/adaptive-reference-20261113/target-white-frame-a/mit/comparison.png)

## 真实相框为什么漏检

Linus 的 104–106 像素宽四边满足厚度条件。上边和右边的内容内沿分别只有 19.57% 和 40.66% 像素与纯白不同，低于每条边至少 50% 的预设条件。规则因此拒绝此图，未放宽门槛。两张未加框的实拍白墙、白幕用两个参考时均拒绝裁边，输出与普通路径逐像素相同。六类合成负例也均拒绝，另通过最小厚度和比例上限等号检查。与相框拥有完全相同像素的白色布景必得到相同判断，单图缺少从中判定用户意图的证据。

三组同图及零强度都逐像素保持。手动亮度 −15 在两个成功保框的用例中按普通路径改变框色，与独立无框手调的内部输出一致。Linus 在手动用例也回退，未通过本次手调保框组合要求。改动集中在离线研究脚本。脚本调用 13 号的内部链路，并单独完成回贴与 PNG 写入。现有强度预览与手动预览的 13 项自动测试通过。既有五组普通两图完整通过仍为 0／5。对照未验证自动曝光改善或风格更接近参考。

保留明确内容范围时的实测效果，结束固定四边分界检测。可选保框流程若继续接入，需要可核验的边框范围及独立照片回归。普通两图的明暗和肤色问题仍须在照片内容上通过原有完整门槛。 [逐案数字和哈希](2026-12-02-target-white-frame-evidence.json)

## 复现

两遍 GPU 出片和评分分别约 52.70、51.28 秒，62 份文件逐字节一致。独立核验约 14 秒，从原输入和落盘图复算真实边界、框色、内容误差、各路径回归及门槛判定。独立核验另生成已知范围的 Linus 演示。本机使用已有模型、解释器和素材，无训练或下载。EGM 在出片前核对了冻结范围、手调和独立存储策略。媒体和图板保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$a = "$base/target-white-frame-replay-a"
$b = "$base/target-white-frame-replay-b"
$demo = "$base/target-white-frame-replay-layout"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_target_white_frame.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_target_white_frame.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_target_white_frame.py $base $a $b $demo
~~~
