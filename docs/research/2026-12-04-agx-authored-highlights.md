# 同款高光处理在夕阳外墙与体育场之间的迁移

2026-12-04。两张实拍都有作者发布的常规与高光处理后成片。用体育场参考调外墙时，13 号在参考尚未应用高光处理时，就让外墙高光偏离原图 11.96 RGB8。参考切换到作者成片后，墙面实际成片距预期 19.23 RGB8。拿到参考前后两个版本后，离线重放将这一差值降到 4.66，但仍超过 3，且高光变化约为预期的 134%。反方向的太阳附近则调得偏弱。四种路径均完整通过 0／2。 [试验协议](../../experimental/adaptive-reference-20261113/agx-authored-highlights-protocol.md) · [数值与文件身份](2026-12-04-agx-authored-highlights-evidence.json)

## 照片与比较

Ruby Klover 为修正亮部偏黄和层次断裂，在两张照片上展示了同一套自制 AgX 式处理。作者将首帖照片以 CC BY-SA 4.0 发布。本机核对四份 JPEG 的 SHA-1、SHA-256、原始方向和尺寸，共 2,023,650 字节。四张均无嵌入 ICC，按软件处理此类发布图的既有 sRGB 口径解释。两组编辑前后尺寸一致，结构相似度分别约 0.994 和 0.993，估计位移均小于 0.02 像素。两场景错配被拒，保留为开发对照的同一作者来源。外墙为浅鲑红色，测到的结果不能代替中性白墙或人脸验收。 [作者原帖](https://discuss.pixls.us/t/hacking-an-agx-like-display-transform-into-rawtherapee-using-haldcluts/61681/1)

1.3 和 13 号通过普通上传、参考分析和 PNG 下载出片，各个方向在独立服务中运行。只发送目标原图和另一张照片的参考前图或后图。强度固定 80%，默认手动设置。减半臂把实际 13 号结果按相同比例混回原图。离线重放先在参考前后图拟合并留块复核，然后应用到未见答案的目标。预期成片为作者目标前后图的 80% 合成，延续原开发比较的 3 RGB8 和 75%–125% 门槛。普通双图与离线重放分别报告。 [墙面成片](../../outputs/adaptive-reference-20261113/agx-authored-highlights-a/wall/compare.png) · [体育场成片](../../outputs/adaptive-reference-20261113/agx-authored-highlights-a/sky/compare.png)

| 目标与高光测区 | 13 号关闭态相对原图误差 | 已编辑参考成片误差，1.3／13 号／减半／离线重放 | 参考开关的高光响应，13 号／离线重放 |
| --- | ---: | ---: | ---: |
| 夕阳照到的外墙 | 11.96 | 9.46／19.23／10.24／4.66 | 54.2%／133.6% |
| 体育场太阳附近天空 | 7.85 | 50.73／15.87／16.49／12.13 | 19.2%／47.4% |

误差单位为 RGB8。离线重放对参考图的留块误差为 1.12–1.35 RGB8，且目标整图误差降到 2.33 和 2.06。但高光误差与响应都超出原门槛，继续保留该配置的反例。统一减半降低了外墙整图误差，同时把外墙高光的有效响应由 54.2% 降至 27.2%。

## 高光是否在 8 位原图里就无法恢复

用目标作者成片直接求精确同色查表的最低误差，外墙高光为 0.49 RGB8，天空高光为 0.46。天空高光测区有 4,684／7,020 个输入像素至少一个通道达到端点，这些像素对全区最低误差的贡献为 0.34 RGB8。按这两块测区的现有证据，8 位端点和同色冲突本身不足以解释 4.66／12.13 的重放误差。这一结果使用了答案且仅覆盖测区，实际两图仍要判断作者用了什么高光处理，以及如何在不同目标上保留其变化幅度。 [下界协议](../../experimental/adaptive-reference-20261113/agx-highlight-rgb-bound-protocol.md)

## 复核与复现

两遍工作台分别用时 65.08 和 65.05 秒。四张输入 PNG、八张正常参考成片、四张同图、四张固定减半、两张离线图、两张预期、两张对照图、两份回执及总结果共 29 件逐字节一致。同图保持原像素。独立重读导出重算 72 项区域指标，并以不同实现复核两个精确查表下界。两遍下界图与报告也一致。已有工作台四项测试通过。本轮未训练、未使用封存照片。

按证据中的公开来源链接准备 4 张 JPEG 与本机 `intake.json`。按[现有工作台环境](2026-12-04-real-reference-regression.md#怎么复现)设置依赖和本地 HTTP。图片、会话和完整成片留在本机。结果输出到新目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py "$driver/probe_agx_authored_highlights.py" "$base/agx-authored-highlights-source" "$base/agx-recheck-a"
& $py "$driver/probe_agx_authored_highlights.py" "$base/agx-authored-highlights-source" "$base/agx-recheck-b" --reverse
& $py "$driver/probe_agx_highlight_rgb_bound.py" "$base/agx-recheck-a" "$base/agx-bound-recheck"
~~~
