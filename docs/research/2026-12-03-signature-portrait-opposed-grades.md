# 跨场景人像的冷暖方向与偏色

同一暗场人像作参考时，13 号在另两张人像的肤色和浅色材料上仅保留 **5.8%–7.6%** 的预期暖调响应。相同目标的冷调响应范围为 **23.1%–121.6%**。没有套预设的暗场原片也会把白砖墙调偏，误差达 **89.88 RGB8**。需要同时解释无编辑时的染色和有编辑时的漏调。 [事前协议](../../experimental/adaptive-reference-20261113/signature-portrait-opposed-grades-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/signature-portrait-opposed-grades-run-a/compare.png)

## 这组材料增加了什么

在此前只有一种暖调的 MIT FiveK 对照之外，从 Signature Edits 取得三张不同相机、不同场景的真实原片。Canon EOS 7D 是暗场人像，Nikon D7200 是立柱旁的人像，iPhone XS Max 是白砖墙前的人像。发布目录的照片说明只用于选片，实际场景和测区都从显影的关闭态核对。原件合计 61,891,480 字节，分段获取后逐个匹配发布索引中的 SHA-256。整文件下载有连接中断，改用有范围校验的分段取件，未更换原片。文件身份、公开下载文件编号和哈希在证据中保存。 [原始素材入口](https://www.signatureedits.com/free-raw-photos/) · [上游固定目录](https://github.com/pch/rawmakase-dataset/tree/5d7e5134a34e5e0a98729a711e0c4e238f9862ef) · [来源与出片身份](2026-12-03-signature-portrait-opposed-grades-evidence.json)

RAWmakase v0.10.0 使用原样发布的 Warm 和 Cool。前者主要给中间调与高光加暖，后者给中间调与阴影加冷。三张的关闭、冷、暖态共有九张 sRGB PNG，六对编辑前后图均通过几何核对。这是同一公开配方对不同实拍内容的显影结果。它与真实换灯和摄影师逐张调色是不同的对照。照片只在本机开发测量使用，公开目录的版权许可和可辨识人物权利应分别核对。 [Warm](https://github.com/pch/rawmakase/blob/v0.10.0/assets/presets/Color/Warm.xmp) · [Cool](https://github.com/pch/rawmakase/blob/v0.10.0/assets/presets/Color/Cool.xmp) · [照片许可条款](https://www.signatureedits.com/free-raw-license-terms/)

## 软件能否区分相反编辑

参考来自另外两个场景，每个场景用关闭、Warm、Cool 三态分别正常出片。稳定 1.3 和 13 号均用 80% 强度和默认微调，各出片 18 张。固定减半以 13 号输出为基线。目标自身同款显影以 80% 合成离线期望。在参考拍摄内容不变的前提下，把开态输出减去关态输出，测相对目标期望的方向和幅度。最终成片的绝对误差另行保留，避免从这一差值推断用户真实看到的质量。 [原图登记测区](../../experimental/adaptive-reference-20261113/signature-portrait-opposed-grades-regions.json) · [全部成片数值](2026-12-03-signature-portrait-opposed-grades-evidence.json)

| 目标 ← 参考，测区 | 13 号关闭态误差 | 13 号暖调绝对误差 | 暖调响应 | 冷调响应 |
| --- | ---: | ---: | ---: | ---: |
| 白砖人像 ← 暗场，肤色 | 50.16 | 50.66 | 6.7% | 23.1% |
| 白砖人像 ← 暗场，白砖墙 | 89.88 | 89.73 | 7.6% | 121.6% |
| 柱旁人像 ← 暗场，肤色 | 36.89 | 36.34 | 5.8% | 49.2% |
| 柱旁人像 ← 暗场，立柱 | 44.24 | 44.43 | 6.4% | 52.7% |
| 白砖人像 ← 柱旁人像，肤色 | 18.08 | 18.83 | 34.0% | 43.7% |
| 暗场人像 ← 白砖人像，浅色上衣 | 52.27 | 51.92 | 84.1% | 66.6% |

误差以平均绝对 RGB8 码值计，联合门槛为不超过 3 RGB8 且可测编辑响应为 75%–125%。三个版本的完整通过数均为 0／18。肤色及浅色材料中，有十个参考与目标测区组合具备相反方向的可测期望。三个版本在这十个组合中均未出现冷、暖响应同时落入幅度区间的情况。暗场自身皮肤的 Warm 期望只有 0.15 RGB8，低于 1 RGB8 的投影计算门槛，这一处保留绝对误差、排除在相反响应统计外。暗场浅色上衣仍可测。各组同图检查正常，三张目标在两个工作台均逐像素保持。

暗场参考下的低暖调响应可以作为有意编辑漏迁移的回归，但不能单独判定原因来自曝光、皮肤内容还是选用的暖调配方。关闭态的偏色也无法用增加暖调强度来解决。候选需降低无编辑跨场景的颜色误差，并在同一画面的冷暖两端各自保持调色方向和幅度。附带已知参考前图的旧网格重放、固定减半和单一暖调的结果均应继续留作对照。正式独立评估保留给尚未查看和选型的原始场景。 [上一轮提前去除参考底色](2026-12-03-preclip-warm-grid-replay.md)

## 复现

原始资料按证据中的 `sources.images.*.input` 写入本机 `sources.json` 数组，连同同版 Warm 和 Cool XMP 放入素材目录。两遍显影用时 22.76、23.84 秒，正常工作台出片和评分用时 74.69、72.38 秒。逐文件核对九张显影图、36 张软件成片、六张同图、18 张固定减半成片及总对照图。解码成片另复算 108 项登记区域绝对误差与 72 项响应。正反序 JSON 的成员顺序不同，解析值一致。原片、生成图片和权重保留在本机。

```powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_signature_portrait_opposed_grades.py'
$regions='experimental/adaptive-reference-20261113/signature-portrait-opposed-grades-regions.json'
$renderer=Get-ChildItem -LiteralPath "$base/rawmakase-0.10.0-research-runtime/portable" -Recurse -File -Filter rawmakase.exe | Select-Object -First 1 -ExpandProperty FullName
& $python $script prepare "$base/signature-portrait-opposed-grades-source-a" $renderer "$base/signature-portrait-opposed-grades-prepared-new"
& $python $script run "$base/signature-portrait-opposed-grades-prepared-new" $regions "$base/signature-portrait-opposed-grades-run-new"
```

反序复验时，两步各追加 `--reverse` 并指定两个新的输出目录。研究脚本调用两版工作台的正常分析和导出接口，应用代码与模型未参与修改。
