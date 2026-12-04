# 原尺寸 sRGB 可以重放本例的暗部及高光调整

知道原工具及其设定时，直接在两张原尺寸 8 位 sRGB 上运行 RawTherapee 的暗部及高光调整，两张均通过。相对 RAW 原生编辑，所有登记区域误差均低于 0.044 RGB8。16 位输入也通过。就这两张而言，已显影的普通图像仍保有重放所需信息。它为上轮的近似渲染提供了更精确的参照。 [事前协议](../../experimental/adaptive-reference-20261113/playraw-shadows-display-input-protocol.md) · [实际成片](../../outputs/adaptive-reference-20261113/playraw-shadows-display-20261204-a/compare.png)

从同一批 RAW 输出原尺寸、原工具关闭的 `RTv4_sRGB` 16 位输入，再按最近整数生成使用同一 ICC 的 8 位像素。婚礼合照为 5528×3684，室外人像为 5194×3456。两种输入用同一暗部及高光参数开关显影，完成操作后才缩至 1024。RAW 原生开关沿用已冻结输出。三个路径均沿用 80% 强度。软件收到的参考图是否本来应用了这项调整，属于此前未通过的识别问题。 [两种实拍来源及参数](2026-12-04-playraw-shadows-highlights-pair.md) · [RawTherapee 技术说明](https://rawpedia.pixls.us/shadows--highlights/)

| 输入 | 编辑关闭时最高测区误差 | 编辑开启时最高测区误差 | 完整通过 |
| --- | ---: | ---: | ---: |
| sRGB16 | 0.0058 | 0.0057 | 2／2 |
| sRGB8 | 0.0413 | 0.0437 | 2／2 |

误差为 RGB8 各登记区域的平均绝对误差。8 位输入时，婚礼脸部误差为 0.0234，浅墙为 0.0437，礼服为 0.0156。对应预期改动的投影分别为 99.8%、99.9% 和 100.0%。关闭态也符合既定的 ≤1 RGB8，再扣除关闭态往返误差仍通过。这里能看到固定参数经正确渲染可以应用于普通图片。此前直接套用拟合系数的失败仍保留，两种渲染能力应分开理解。当前未测缩小后再处理、JPEG 重编码、其他相机或其他编辑，普通双图还需识别和估计该用的参数。 [前次固定近似渲染实测](2026-12-04-playraw-neighborhood-tone-readout.md)

## 复验

沿用已校验的 RawTherapee 5.13 和原 PP3。两遍按相反素材顺序执行，17 张标准 PNG 和一份数值报告逐字节一致。独立复算 66 条测区误差，并抽样核查原尺寸 16→8 位量化和 ICC 一致。图片、原片和环境留本机。无产品源码或权重改动。 [数值与文件身份](2026-12-04-playraw-shadows-display-input-evidence.json)

沿用[前一轮的本机环境](2026-12-04-playraw-neighborhood-tone-readout.md#复核与复现)，从仓库根执行，给输出目录使用新名字。

```powershell
$base='outputs/adaptive-reference-20261113'
$driver='experimental/adaptive-reference-20261113/probe_playraw_shadows_display_input.py'
$rawCli=Get-ChildItem "$base/rawtherapee-sky-pair-v1/runtime" -Filter rawtherapee-cli.exe -Recurse | Select-Object -First 1 -ExpandProperty FullName
& .tools/adaptive-env/Scripts/python.exe $driver $base $rawCli "$base/playraw-shadows-display-repro" --reverse
```
