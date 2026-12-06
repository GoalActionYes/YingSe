# 参考灯档改变了目标肤色和浅色背景

把同一张实拍色卡的两个灯档作为普通参考，分别调既有的人像和浅墙照片。参考未做后期时，13 号输出的右脸颊随参考灯档最多变化 **10.25 RGB8**，同灯重复最多变化 **0.10**。右脸颊相对原图的偏差比 1.3 略小，左白幕最大原色偏差却从 **40.00** 升到 **72.19**。这里同时测到两类问题。固定参考本身会改变画面，换灯还会引起额外偏移。[事前协议](../../experimental/adaptive-reference-20261113/sidd-s6-cross-scene-protocol.md) · [原片及配准](2026-12-06-sidd-s6-fixed-light.md) · [人像本机成片](../../outputs/adaptive-reference-20261113/sidd-s6-cross-scene-a/analysis/gros/compare.png) · [浅墙本机成片](../../outputs/adaptive-reference-20261113/sidd-s6-cross-scene-a/analysis/mit/compare.png)

## 对照怎样做

每个灯档保留两张实拍帧，每张都有未编辑和施加固定 `golden-hour` 色表两个版本。1.3 和 13 号都从本机工作台上传、分析和导出 80% PNG，手动项使用默认值。每次只读取一张目标和一张参考。将同一份色表以 80% 应用于目标图，作为导出后评分的已知对照。减半臂由 13 号 PNG 用原强度公式与目标图混合。它相当于 40% 的输出对照，评分仍以完整的 80% 编辑为目标。真实换灯和后期调色的幅度没有配平。本轮评的是可重复的强换灯开发用例。[色表与原发布](2026-11-30-openstill-look-supervision-intake.md)

| 目标区和方法 | 未编辑时离原色的最大偏差 | 换参考灯档造成的最大差 | 有意暖调响应 |
| --- | ---: | ---: | ---: |
| 人像右脸颊，1.3 | 45.19 | 1.72 | 23.8%–33.8% |
| 人像右脸颊，13 号 | 40.68 | 10.25 | 23.7%–36.3% |
| 人像右脸颊，13 号减半 | 20.29 | 5.13 | 12.3%–18.3% |
| 浅墙左侧，1.3 | 29.92 | 5.78 | 18.1%–30.8% |
| 浅墙左侧，13 号 | 32.11 | 8.31 | 29.7%–45.1% |
| 浅墙左侧，13 号减半 | 15.83 | 4.13 | 15.4%–21.9% |

前两列数值为 RGB8 平均绝对差。换灯列取未编辑状态的四个跨档组合。暖调响应取同一实拍参考开关色表时，目标成片变化沿期望暖调方向的比例。右脸颊的期望暖调本身变化为 5.52 RGB8，浅墙左侧为 5.81，这些可测信号均超过 1 RGB8。三个方法在两张目标上均未联合通过。保留此对照检查候选是否既能减少原色偏差，也能迁移可测的暖调。当前数值支持结束用固定减半应付强换灯。色卡、两种目标均属于开发资料。

在 13 号第一张未编辑参考的正向灯档对照中，浅墙左侧成片三个通道平均增加 `[0.45, 6.57, 17.36]`，右脸颊平均增加 `[7.96, 8.91, 13.81]`。浅墙偏蓝与脸颊亮度变化同时存在，适合分别验收颜色和明暗恢复。这个实验没有验证任何新的颜色校正或推理算法。

## 复验

在仓库根目录保留已核验的三星显影回执、目标开发归档和固定 OpenStill 色表，使用现有 Python 环境。反序执行时另用新目录并追加 `--reverse`。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe -X utf8 experimental/adaptive-reference-20261113/probe_sidd_s6_cross_scene.py `
    $base "$base/sidd-s6-cross-scene-repro"
~~~

正序与反序整轮分别为 103.12 秒和 123.21 秒。两遍的 66 张 PNG 逐字节一致，两个机器回执在解析后内容一致。4 张同图导出逐像素保持，13 号的 16 张跨景图均走普通空间路径。另从落盘 PNG 复算 480 组区域与条件读数。4 项既有工作台测试通过。首次启动缺少研究 SciPy 路径，补齐已有路径后运行，无需安装。原件、成片和运行目录保留本机。[数值摘要和文件哈希](2026-12-06-sidd-s6-cross-scene-evidence.json) · [出片与评分脚本](../../experimental/adaptive-reference-20261113/probe_sidd_s6_cross_scene.py)
