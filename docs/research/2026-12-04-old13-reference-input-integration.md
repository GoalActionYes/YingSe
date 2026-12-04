# 13 号课程候选的透明 PNG 与 CMYK 图片输入

同一参考 PNG 只换外围完全透明像素内保存的隐藏颜色，旧课程候选的两个人像成片分别相差 20.77 和 23.05 RGB8。合入之后，两组的 PNG 与预览均逐像素一致。另用两张带有效色彩配置的 CMYK JPEG 复现旧版 8 个 HTTP 400。修复后，JPEG 作目标、作参考及等色同图的结果均和对应 sRGB 版本一致。 [事前协议](../superpowers/plans/2026-12-04-old13-reference-input-integration.md) · [数值、指纹与回执](2026-12-04-old13-reference-input-integration-evidence.json)

本轮合并了已核实的透明参考边缘和原生 CMYK 配置转换。PNG 的可见范围须为完整不透明矩形，自动处理只发生在参考端。画面带半透明像素、内容内有透明孔洞或全透明时，沿用原画布处理。手动去黑边仍针对符合原条件的不透明参考。CMYK 在原四通道应用有效的内嵌配置，再进入现有 sRGB 调色。未标记 CMYK 沿用原转换方式。 [透明参考验证](https://github.com/GoalActionYes/YingSe/blob/f066f95b1a62cecbc1d00261c17ddc6bbd4ca0f7/docs/REFERENCE_ALPHA_CANDIDATE.md) · [CMYK 独立候选](https://github.com/GoalActionYes/YingSe/blob/c06d9e5685e04e8adcfe0b9add23202afdb483ce/docs/SPATIAL_CMYK_ICC_CANDIDATE.md)

| 验证范围 | 实际结果 |
| --- | --- |
| 两组照片，透明黑边、透明品红边和无边参考 | 各组 PNG、预览逐像素一致，无边正常成片跨版本逐字节一致 |
| 两张带 CMYK 配置的照片与各自 sRGB 控制 | 取帧、图片预览、带手动微调 PNG 与等色同图均逐像素一致 |
| 3 秒有声视频，参考编码或透明边变化 | 播放预览与正式导出分别保持各组文件逐字节相同，每份 90 帧并应用第 30 帧切点，保留音轨 |
| 原有课程工作流 | 浏览器通过播放中调强度、切镜保留、纯黑去边恢复、撤销重做、曲线取色、工程恢复与导出。普通输入的 PNG、两种 MP4 导出及播放预览与上一版逐文件相同 |

正反顺序两遍中，20 份实际视频的哈希及报告字段一致。首轮外部检查把报告原始文本顺序也当成相同条件，逆序运行改变键顺序。复核时按字段比较，并独立读取落盘视频核对哈希和音轨标记。29 项单元和 HTTP 回归通过。长片性能见此前 30 秒开发回归，本轮只新增短片验证。普通无边 RGB 照片的跨场景自动偏色仍在原项目验收范围。 [30 秒成片对照](2026-12-04-old13-preview-parity.md)

本机本轮使用新的 `dev-data/old13-reference-input-integration`，保留 `4569` 作为此前候选的回退入口。要单独启动新版，可使用下列命令并访问 `http://127.0.0.1:4570/`。两个入口分别保存会话素材和工程。复现使用此前 CMYK 和透明边验证的同一组本机依赖和素材。`verify_course_reference_inputs.py` 接受素材目录、带配置的原 JPEG、有声视频和新输出目录，第二遍加 `--reverse`。正反序的文件键顺序可以不同。完整素材、视频成片和权重留在本机。 [开发素材及依赖](https://github.com/GoalActionYes/YingSe/blob/c06d9e5685e04e8adcfe0b9add23202afdb483ce/docs/SPATIAL_CMYK_ICC_CANDIDATE.md#复现)

```powershell
$main = 'E:/Projects/创新联合大作业'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;$main/.tools/tf-convert-env/Lib/site-packages"
& "$main/.tools/adaptive-env/Scripts/python.exe" "$research/spatial_workbench.py" --multiref --port 4570 --data-dir dev-data/old13-reference-input-integration
```
