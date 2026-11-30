# 作者联合明暗调整在两张跨场景人像上的出片响应

固定同一拍摄内容的两张公开彩色成片。嵌入记录显示，第二张相对第一张只更新了启用的曝光与 filmic 模块参数，蒙版和模块顺序相同。参考成片的亮度和线性色度都出现变化。用这两张成片分别作参考，13 号在两张目标人像上均比 1.3 少传了压暗效果，登记脸颊的色度变化量也更小。[事前协议](../../experimental/adaptive-reference-20261113/portrait-author-tonal-edits-protocol.md) · [数值、来源与成片哈希](2026-12-01-portrait-author-tonal-edits-evidence.json)

## 能确认到哪一步

原片由 Tobias Andersen 发布，两张成片由 István Kovács 在同一帖子发布，作者说明第二张降低了曝光补偿并改变 filmic 对比度。第一张 JPEG 的有效历史、蒙版历史及模块顺序与发布的 DSCF6669.RAF 侧车相同。第二张嵌入的有效历史只在同一曝光与 filmic 实例的参数摘要上发生变化。两张 JPEG 的原片名字段均为空。同帖文件名、作者说明、共同历史和像素内容支持同一拍摄关系。参数编码只做摘要比较，不据此解读滑块数值或重放旧版处理。[作者发布](https://discuss.pixls.us/t/finding-my-style/23885/8) · [课程研究所用的论坛贡献许可](https://discuss.pixls.us/tos)

两张图为 720×1080，按嵌入 ICC 统一到 sRGB。中央 80% 亮度梯度余弦 0.989，估计位移两轴绝对值均低于 0.02 像素，相位相关响应 0.782。参考亮度中位变化为 −24.08 RGB8。按协议，比较线性 RGB 三通道归一化后的 L1 色度差，这个量在三个线性通道同乘一个正数时保持不变。此处有效覆盖 93.7%，色度差中位为 0.03260，高于近似保色准入线 0.02。曝光和 filmic 同时改变，此对照只能说明它们共同写入发布成片的变化。

## 实际出片

用两位其他摄影者的固定目标，分别是 Gros 冷灯人像和前一轮登记的彩色人像。正常工作台各次只接收一张参考和一张目标，强度 80%，默认微调，原尺寸 PNG。亮度中位差为第二张输出减第一张。色度差越大只表示两张输出相差越多。[前次素材身份](2026-12-01-portrait-published-edits.md) · [Gros 本机成片](../../outputs/adaptive-reference-20261113/portrait-author-tonal-a/gros.png) · [另一目标本机成片](../../outputs/adaptive-reference-20261113/portrait-author-tonal-a/linus.png)

| 目标区域 | 1.3 亮度变化 | 13 号亮度变化 | 1.3 色度差 | 13 号色度差 |
| --- | ---: | ---: | ---: | ---: |
| Gros 整图 | −26.79 | −8.43 | 0.0122 | 0.0130 |
| Gros 左颊 | −21.00 | −5.93 | 0.0918 | 0.0319 |
| Gros 右颊 | −25.07 | −5.79 | 0.0976 | 0.0301 |
| Gros 左白幕 | −26.93 | −10.50 | 0.0108 | 0.0103 |
| Gros 右白幕 | −27.00 | −10.29 | 0.0096 | 0.0089 |
| 另一目标整图 | −17.79 | −8.00 | 0.0239 | 0.0194 |
| 另一目标脸颊 | −15.79 | −5.14 | 0.0366 | 0.0192 |

EGM 复核要求核对两版共同有效像素与色度的上尾。排除四张输出中任一通道触及 0 或 255 的位置后，两张目标的整图共同有效覆盖分别为 63.7%、77.5%，三个脸颊框仍为 100%。Gros 左颊色度差第 90 百分位由 1.3 的 0.1031 降至 13 号的 0.0439，另一目标脸颊由 0.0540 降至 0.0321。参考去除端点后的色度差中位仍为 0.03259，共同像素的亮度方向也未变。表中的不同版本仍可能有不同的有效整图范围，补充报告保存共同范围。两个目标都没有编辑者的同款成片，无法据此为迁移程度或自然度打分。

这组结果与上轮明确的黑白风格一起作为保留风格的开发压力例。色度不能仅凭曝光或对比度模块名称就归为偏色。下一次候选验证要同时放入有可计算目标预期的真实照片控制和强风格例，按先前的门槛测是否既减轻不需要的颜色变化，也保留有效风格。已有纯明暗干预和全局减弱的失败记录继续复用。[既有辐射控制](2026-11-19-dast-radiometric-control.md) · [阶段方向](2026-11-30-portrait-next-milestone.md)

## 核验与复现

两遍总用时 37.50 和 34.38 秒，19 个 PNG 或 JSON 逐字节相同。每遍含 8 张跨图 PNG 和 4 张同图 PNG，四个同图检查逐像素等于目标。独立重读落盘图计算 74 项度量，工作台四项既有检查通过。首次在读取清单前因研究脚本缺少 JSON 导入退出，补齐后执行的两次正式运行均成功。

按证据中 `intake.metadata` 三条记录下载公开附件到本机，核对文件名和哈希，并将记录的值写为 `sources.json` 数组。新目录需要沿用已经登记的开发目标图。照片、侧车和生成图保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$source = "$base/portrait-author-tonal-source"
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_author_tonal_edits.py $base $source "$source/sources.json" "$base/portrait-author-tonal-new"
~~~
