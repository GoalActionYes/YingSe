# AI Flash Portrait 补入三组专业人像编辑开发对照

从组织方公开的专业修图任务中按区间取得六张原图和六张对应成片。三组跨画面配对都满足几何和测区准入，形成六个实际双图导出方向。稳定版 1.3、13 号与 13 号固定减半均为 0／6 完整通过。新样本提供了有明确编辑任务的人像开发对照，六张仍属于同一个发布来源。 [事前协议](../../experimental/adaptive-reference-20261113/ai-flash-portrait-intake-protocol.md) · [逐方向证据](2026-12-04-ai-flash-portrait-evidence.json)

## 来源与适用范围

组织方记录输入是弱闪光人像实拍，目标由专业视觉设计师修图，意图呈现棚拍强闪的效果。发布数据只允许非商业学术研究。公开样本没有逐张编辑参数和独立实拍强闪原片。两种变化的联合监督仍需现有实拍换灯对照，以及另一组可追溯到独立拍摄和明确编辑过程的资料。 [训练数据说明](https://arxiv.org/html/2604.11230v1#S2.SS1) · [数据使用限制](https://arxiv.org/html/2604.11230v1#S5) · [组织方发布](https://github.com/zsn1434/AI_Flash-BaseLine#-dataset-download) · [固定归档目录](https://huggingface.co/datasets/zsn1434/AI_Flash_Portrait/tree/0d360cde5d86f406455a8863632869deb03c4132)

494,662,479 字节归档仅取 ZIP 目录和固定的 12 个成员，成功分段响应体共 4,845,197 字节。六个号码为 0001、0120、0240、0360、0480、0600。每段校验提交、归档身份、区间和长度。每件校验 ZIP CRC、SHA-256 和完整 JPEG 解码。首次直接连接超时，沿用本机网络设置后取得分段响应。全部文件为 768×1024，缺少 ICC 与相机型号，帧按 sRGB 解码。双图布局复核中，每对原图及编辑图的整体梯度余弦为 0.931–0.980，整体位移分量绝对值最高 0.662 像素。三个跨画面配对均未被判为同画面。原发布未提供每张的拍摄或编辑身份，该检查不能将它们当作独立拍摄来源。

## 普通双图成片

两版都通过正常入口上传、分析和原尺寸导出。同一目标分别使用另一张图的未编辑版与编辑版作参考，统一采用 80% 和默认手动设置。目标作者成片与自动脸部、亮近中性测区用于离线评分。作者 80% 成片中，皮肤的变化幅度为 8.82–31.32 RGB8，浅色近中性区域为 8.19–20.22 RGB8。测区像素充足，原始参考输入仍只有普通两张图。

| 代表方向 | 13 号使用未编辑参考的偏差 | 真实风格增量 1.3／13 号／固定减半 |
| --- | ---: | ---: |
| 目标 0001 的脸部皮肤 | 3.48 RGB8 | 11.5%／−3.9%／−2.0% |
| 目标 0360 的脸部皮肤 | 3.15 RGB8 | 245.7%／0.5%／0.3% |
| 目标 0480 的亮近中性色 | 4.65 RGB8 | −31.0%／25.1%／12.6% |

13 号改善了部分原参考偏差，但六个方向均出现至少一处原色偏差超线。它在人像肤色的编辑响应范围为 −9.1% 到 +14.7%，固定减半为 −4.5% 到 +7.3%。一个减半方向的关态过线，开态和风格响应均未过线。专业修图的结果会根据场景和人物调整，比例用于检查既有软件在这些样本上的实际响应。 [目标 0360 本机对照](../../outputs/adaptive-reference-20261113/ai-flash-portrait-a/0360-compare.png) · [目标 0480 本机对照](../../outputs/adaptive-reference-20261113/ai-flash-portrait-a/0480-compare.png)

## 复验和接续

两遍实际工作台正反序导出分别用时 81.47 秒与 109.50 秒，12 张同图逐像素保持，整理后的输入、原尺寸输出、基线减半、预期图及对照等 72 张 PNG 哈希一致。另从落盘图复算 162 组区域误差及响应。保留这批材料作开发中的漏调和过调压力对照。新增一个专业编辑来源，未达到本项目独立拍摄来源和真实换灯配对的训练准入。当前没有新权重、产品画质候选、独立验收或新增真人评价。 [既有交付入口和验收差距](2026-12-03-portrait-delivery-handoff.md)

沿用 [研究环境](2026-12-04-real-reference-regression.md#怎么复现)。取件可传入系统现用代理地址。原始图片和生成图留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$run = 'experimental/adaptive-reference-20261113/probe_ai_flash_portrait.py'
$py = '.tools/adaptive-env/Scripts/python.exe'
$source = "$base/ai-flash-portrait-source-new"
& $py $run fetch $source
$identity = (Get-FileHash "$source/intake.json").Hash.ToLowerInvariant()
& $py $run compare $source "$base/ai-flash-portrait-new-a" $identity
& $py $run compare $source "$base/ai-flash-portrait-new-b" $identity --reverse
~~~
