# 发布人像的一组彩色与黑白编辑进入开发对照

两组带侧车的人像中，一组同源、同画幅，两个版本分别为彩色和纯黑白。另一组只改变裁切，虽然 JPEG 尺寸相同，画面内容的位置和比例不同。只用第一组继续正常出片。固定另一位人物为目标，更换彩色和黑白参考时，稳定版 1.3 的第二张输出为纯灰度，13 号的黑白参考输出在脸颊仍保留颜色。这增加了一个可复现的强风格开发用例。[事前协议](../../experimental/adaptive-reference-20261113/portrait-published-edits-protocol.md) · [原始来源、数值和出片哈希](2026-12-01-portrait-published-edits-evidence.json)

## 发布版本核查

| 原片来源与编辑者 | 成片几何 | 调色记录 | 处理结果 |
| --- | --- | --- | --- |
| FWinegrower 的人像，sls141 第 3 帖 | 都为 1866×2200，中央梯度方向余弦 0.946，估计平移约 0.20／1.09 像素 | 两份侧车指向同一 ARW。第二张 JPEG 的有效历史、混合参数摘要、蒙版历史及模块顺序与其侧车一致。第一张未嵌入 darktable 有效历史，同帖顺序和侧车文件名为关联证据 | 接受同画幅的彩色与黑白版本作参考，不将它视为精密逐像素配准 |
| Hung Pham 的 Golden Hour，lightlover 第 8 帖 | 都为 1281×1920，中央梯度方向余弦 −0.010，相位相关响应约 0.002 | JPEG 与两份侧车指向同一个 ARW，两个侧车仅 `crop/0` 的参数摘要不同。JPEG 未嵌入完整历史 | 排除出片及逐像素颜色归因 |

第一组有效历史还同时改动了 `colorbalancergb`、`exposure`、`tonecurve` 混合参数与蒙版记录，并新增一个 `channelmixerrgb` 实例。旧版混合参数按解码后的字节比较，没有用新版结构解析其含义。EGM 复核提示要区分实际色彩变化与精确配准。对脸颊、衣服及涂鸦三块复核，梯度余弦为 0.915／0.914／0.987，估计纵向平移 0.98–1.10 像素。因此使用整图和区域的色度摘要，保留几何残差。所有 JPEG 按原嵌入 ICC 转成 sRGB。下载八个文件共 3,135,203 字节，四个 JPEG 的 SHA-1 与发布源路径相符。成片和侧车仅用于本机课程研究。[原版人像](https://discuss.pixls.us/t/portrait-about-a-boy/31431) · [Golden Hour](https://discuss.pixls.us/t/cinematic-portrait-in-golden-hour/54881) · [论坛贡献许可](https://discuss.pixls.us/tos)

另核查了 Negs 的 33 项发布对照。胶卷、相纸和部分曝光匹配有公开标记，但逐张处理设置未列出。应用许可与样片的来源许可分别登记。同名胶卷和相纸不足以确认两个成片使用完整同一套处理，故此次只查看目录信息。[Negs 发布对照](https://getnegs.com/samples) · [样片与应用许可](https://getnegs.com/try/credits)

## 现有双图软件的实际响应

只剩一组通过素材准入，目标使用上一轮已登记的 Gros 冷灯照片和双颊、双白幕区域。两次分析各只接收一张目标图和一张参考，统一 80% 强度、无手动调整、原尺寸 PNG。下表取区域的逐像素最大减最小 RGB 通道平均值，越接近零越接近灰度。两版的同图对照均逐像素保持目标。

| 输出区域 | 1.3 彩色参考 → 黑白参考 | 13 号彩色参考 → 黑白参考 |
| --- | ---: | ---: |
| 整图 | 17.69 → 0.00 | 13.47 → 5.37 |
| 左颊 | 82.73 → 0.00 | 86.92 → 29.85 |
| 右颊 | 97.25 → 0.00 | 98.43 → 34.15 |
| 左白幕 | 12.13 → 0.00 | 2.07 → 1.59 |
| 右白幕 | 8.35 → 0.00 | 4.69 → 1.49 |

参考的黑白 JPEG 全图像素三个通道值相同。13 号减掉了右颊约 65% 的原有色度，还随换参考把两颊亮度中位数分别提高约 18.15 和 18.16 RGB8。1.3 也改变亮度，整图亮度中位数增加 13.73 RGB8。这个对照能检验两个工作台对同一发布者的强风格会有不同响应。目标无同款作者成片，因此保留亮度、颜色和位置的描述，不判定哪种整体输出更符合作者风格。新素材只增加了参考拍摄来源，目标还是已用 Gros。暖光与暖调的区分以及暖调下的肤色和白墙冲突仍需有对应真实目标的受控素材。[本机成片对照](../../outputs/adaptive-reference-20261113/portrait-published-edits-a/linus/comparison.png)

下一轮补彩色与彩色、同画幅且带有明确单项开关的编辑记录。优先检查两张参考是否确实只改曝光或色彩，以及同一种变化能否在不同人物上形成可评分的目标预期。已查看的这些来源均进入开发登记。两遍正常导出耗时 17.64、18.28 秒，11 个 PNG 或 JSON 逐字节一致。独立重读成片、复算 46 项区域读数，并运行既有工作台四项检查。本轮未训练，未形成产品候选。

## 复现

将证据 JSON 中的八个公开源文件按照 `file` 保存到本机新目录，检查大小和 SHA-256，并把 `sources` 的值列表写为该目录下的 `sources.json`。用新输出路径分别运行两遍。输入图、工作台状态和完整成片留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$source = "$base/portrait-published-edits-source"
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_published_edits.py $base $source "$source/sources.json" "$base/portrait-published-edits-new"
~~~
