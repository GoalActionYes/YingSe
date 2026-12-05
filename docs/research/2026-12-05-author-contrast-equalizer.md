# 跨场景对比度可用作者资料核查与原生出片

已核验一份可用于本机研究的真实作者对比度调整。darktable.info 明确提供原始 ORF、编辑侧车和该模块开关画面，允许下载与导入试验。按发布页取一份 13,760,236 字节的存档并核验两项成员长度、存档 SHA-256 和最终启用模块。固定 darktable 5.6.2，以同一套多尺度对比度参数在已登记的复印室、客厅各两档灯和 home 人像上生成原生开关对照。 [作者样例与下载说明](https://darktable.info/dunkelkammer/beispiele/beispiel-fuer-einen-kontrast-equalizer/) · [事前协议](../../experimental/adaptive-reference-20261113/author-contrast-equalizer-protocol.md) · [实际出片](../../outputs/adaptive-reference-20261113/author-contrast-equalizer-20261205-c/compare.png)

这份配置的作者图在 80% 合成下有 274,867 个平均变化至少 3 RGB8 的像素。五张目标 RAW 均具有足够的有意编辑信号。原生目标的整图亮度绝对改变量达到 3.18–7.47 个码值，平均有符号亮度偏移仅 0.87–1.67。它给近来只用程序合成对比度的开发评价增加了一套多尺度真实操作对照。素材来自一个作者操作，当前仍不能代表多位作者的审美。 [模块官方说明](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/contrast-equalizer/)

| 方式 | 5 张目标的完整通过 | 观察 |
| --- | --- | --- |
| 1.3，普通参考开关 | 0／5 | 参考切换后，改色区的反差响应接近零。 |
| 13 号，普通参考开关 | 0／5 | 前后参考切换时，改色区方向幅度只有预期的 3.4%–18.3%。未调参考已带入 25.32–47.80 RGB8 的整图偏差。 |
| 知道作者操作，用长边 1024 的目标 PNG 重放 | 0／5 | 关闭态像素保持。双室内和人像的改色区误差为 4.19–9.38 RGB8。 |

作者原片和原生目标用于离线校验。普通两图只读取作者的已导出照片和目标 PNG。已知操作臂直接使用核实的作者参数，不把目标 RAW 用作产品推理。这条路径虽然在部分目标上保住了变化方向，完整画质尚未达标。后续的[原尺寸验证](2026-12-05-author-contrast-resolution.md)专门隔离输入尺寸因素。

本轮另核对两个编辑证据线索。InstantRetouch 项目公开展示索引中可见原图、提示及模型输出，检查范围内缺完整的作者配对及跨内容同款标识。Rembrandt 的导出配方可携带全局调色值，可选内容凭证覆盖成片，但其本地签发链未进入标准信任列表，配方单独无法提供局部手工范围。两项均保留为工具线索，未下载模型或应用。 [InstantRetouch 作者展示](https://openimaginglab.github.io/InstantRetouch/) · [Rembrandt 配方格式](https://github.com/thesnarkitecht/rembrandt/blob/97a1cb604f6fedcdb63cafd969da91557847d3f4/src/recipe.js) · [Rembrandt 签发说明](https://github.com/thesnarkitecht/rembrandt/blob/97a1cb604f6fedcdb63cafd969da91557847d3f4/src-tauri/src/credentials.rs)

## 本机复现与核验

正反序分别用时 129.12 和 133.24 秒。68 张规范化 PNG 与完整数值一致。另从落盘图复算 234 项区域误差、126 项方向幅度和作者原图的变化像素计数。4 项既有工作台回归通过。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py -X utf8 "$r/probe_author_contrast_equalizer.py" $b $cli "$b/author-contrast-equalizer-repro-a"
& $py -X utf8 "$r/probe_author_contrast_equalizer.py" $b $cli "$b/author-contrast-equalizer-repro-b" --reverse
~~~

执行前按[既有 Python 环境](2026-12-05-equalizer-embedded-delta.md#复现与复核)配置本机路径。首次复现从作者页把固定存档保存在 `darktable-contrast-author-source-20261205/darktable.info-04.ORF.zip`。程序在读取前校验存档，不需要安装新组件或重新训练。图像、配置和日志均留本机。 [可公开的数值回执](2026-12-05-author-contrast-equalizer-evidence.json)
