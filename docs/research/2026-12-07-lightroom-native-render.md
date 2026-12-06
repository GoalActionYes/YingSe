# 同一 RAW 的 Lightroom 与 darktable 调色成片不能互作等价标签

使用公开记录中同一份 RAW 的 Lightroom 和 darktable 成片。两个软件各有一张无新增调色的基底、一张 HSL 成片和一张分离色调成片。即使减去各自基底，作者记录的同一项操作仍会在两款软件之间产生不同变化。映色课程版在这批真实 JPEG 上没有分离出跨显影器的底色差。 [作者的固定资料](https://github.com/Sciencentistguy/lightroom-import-reference/tree/ba81fa122dfacea0659d457eb3c14314f8fb2bf4) · [事前协议与首遍后的路由核对](../../experimental/adaptive-reference-20261113/lightroom-native-render-protocol.md) · [本机三种实际出片对照](../../outputs/adaptive-reference-20261113/lightroom-native-render-20261207-a/双显影对照.png)

## 两款软件实际产生的变化

固定测暗布、白布、色卡纯白和灰、红布、蓝布及黄线七处。比较同一位置的区域均值变化。HSL 的四处有信号区均未同时达到 3 RGB8 误差、75%–125% 幅度和 0.90 方向余弦。分离色调的五处有信号区仅白布过线。分离色调在色卡白上的两款相对变化差 3.69 RGB8，红布差 11.88；这些差在先各自扣除未调色基底后仍存在。HSL 三个主要参数、分离色调五个参数及侧车版本可复核。 [数值、XMP 字段与哈希](2026-12-07-lightroom-native-render-evidence.json)

## 映色实际导出

以下误差以目标所属编辑器的原生效果和原始基底按 80% 合成作预期，按实际 PNG 逐像素比较。

| 目标基底与参考显影器 | 未新增调色的参考 | HSL | 分离色调 |
| --- | ---: | ---: | ---: |
| Lightroom ← Lightroom | 0.00 | 6.71 | 7.23 |
| Lightroom ← darktable | 4.85 | 5.08 | 7.09 |
| darktable ← Lightroom | 8.93 | 9.16 | 9.97 |
| darktable ← darktable | 0.00 | 6.32 | 7.82 |

两个同图检查均保持目标。跨编辑器的两张未调色参考已经引发 4.85、8.93 RGB8 的整图改变。整体风格前后还包含基底变化，所以在这种对照中，单独按最终颜色接近程度会把显影差也算进要迁移的风格。

课程版对六张原生 JPEG 保持既有尺寸。Lightroom 为 1200×800，darktable 为 1200×798，均带 sRGB 配置。现有 15 号同原片工作台在两种情况中拒绝重放。跨编辑器的六对未通过几何或纹理检查。单编辑器的四个编辑对通过几何定位，但高细节的完全相同局部数量不足，16 个区里没有分区达到门槛。两版成片的所有像素相同，说明这次的强编辑没有被同原片工作台接管。 [同原片工作台原有范围](https://github.com/GoalActionYes/YingSe/blob/05da3b1112b8a33dbe165d25373758786b4ac55c/docs/research/2026-11-24-same-capture-resize.md)

这套资料可提供真实编辑器标注下的静物压力测试。后续同时留出编辑器基底与一步编辑，分别核对其贡献。此例无真人、无异场景，也无视频运动，不能替代跨场景独立画质验收。没有下载 RAW 或复用上游实现，未修改课程版及同原片工作台。

## 复现

固定上游同一 RAW 的三个 Git blob，实取 9 个文件 3,462,859 字节。两版各正反运行，48 份 PNG 均逐文件校验，12 项跨版本输出的像素完全相同，其中 8 项文件字节也相同。每版内部两次文件逐字节一致。独立复算了两个未新增调色的跨显影器误差和两份分离色调白布变化。素材及图板留在本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$source = "$b/lightroom-raw-versioned-20261207"
$worktrees = 'C:/Users/HP/.codex/worktrees'
$driver = 'experimental/adaptive-reference-20261113/probe_lightroom_native_render.py'
$py = '.tools/adaptive-env/Scripts/python.exe'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
& $py -X utf8 $driver $source "$worktrees/course-cube-handoff/创新联合大作业" "$b/lightroom-native-render-repro" --reverse
$env:PYTHONPATH = '.tools/tf-convert-env/Lib/site-packages'
& $py -X utf8 $driver $source "$worktrees/same-capture-workbench/创新联合大作业" "$b/lightroom-native-replay-repro" --same-capture --reverse
~~~
