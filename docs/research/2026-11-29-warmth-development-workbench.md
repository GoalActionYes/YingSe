# 暖墙、暖肤、Film B 和无人串色可以用同一入口比较

统一出片脚本已在稳定版 1.3 与研究版 13 上复跑。每版固定 20 个开发组合，每个组合有两个灯档和各自的编辑开关。通过普通导入、分析和原尺寸 PNG 导出，实际得到 160 张跨图成片及 16 张同图检查。两版同图逐像素保持，20 个跨图组合均未完整通过。今后内部候选可使用同一入口，直接与这里的 13 号工作台成片比较。[事前协议](../../experimental/adaptive-reference-20261113/warmth-development-workbench-protocol.md) · [脚本](../../experimental/adaptive-reference-20261113/probe_warmth_development_workbench.py)

## 实际基线

| 固定开发组 | 1.3 完整通过 | 13 完整通过 |
| --- | ---: | ---: |
| 暖肤参考到无人物浅墙，保持目标 | 0／6 | 0／6 |
| 实际换灯及有意暖墙 | 0／2 | 0／2 |
| 实际换灯及有意暖肤 | 0／6 | 0／6 |
| 实际换灯及整图 Film B | 0／6 | 0／6 |
| 同图保持，按唯一目标 | 8／8 | 8／8 |

MIT 客厅墙面上，未编辑参考造成的偏差，1.3 为 22.21 和 21.49 RGB8，13 为 12.83 和 15.68 RGB8，都超过 3 RGB8。13 的两档暖墙成片仅有 6.66% 和 4.48% 的预期响应。相对 13，1.3 在 Film B 的分项比较中多通过 68 项，同时少通过 25 项。这个分项数包含不同测区、灯档和有交集的条件，用于定位退化。两版在任何完整组合上都未达成绝对保色、参考换灯稳定和风格响应的共同要求。[暖墙实际成片](../../outputs/adaptive-reference-20261113/warmth-development-workbench-b/comparison/wall/mit/comparison.png) · [Film B 实际成片](../../outputs/adaptive-reference-20261113/warmth-development-workbench-b/comparison/film/01-from-02/comparison.png) · [分项差异和哈希](2026-11-29-warmth-development-workbench-evidence.json)

## EGM 复核与验证范围

EGM 区分了历史直接调用与当前正常软件入口。暖肤和无人物对照曾走工作台，双版本共 96 张历史出片均逐像素匹配。暖墙和 Film B 的历史结果来自直接调用。当前 13 号的 8 张暖墙与双版本的 48 张 Film B 也均逐像素匹配。1.3 的这 8 张暖墙没有同输入的历史直接调用对比。核对两版实际映射记录，13 的 80 张跨图均走空间网格，1.3 的 80 张均走现有全局路径。

两次完整出片约 229 秒和 240 秒。160 张跨图成片、16 张同图检查及 20 张对照板共 196 张 PNG 逐字节一致。第二遍在第一次评分前查完全部 176 张出片和哈希。随后用最终的格式核验重读同批全部成片，重算区域和分项，逐值一致。四项自动测试覆盖分项改善与退化同时存在、缺少组合或分项、PNG 尺寸和格式，以及 Pillow 会解为 8 位的 RGB16 PNG。评分入口用于可信内部候选，完整开发报告与照片留本机。[全部测区和分析回执](../../outputs/adaptive-reference-20261113/warmth-development-workbench-b/results.json) · [回归测试](../../experimental/adaptive-reference-20261113/test_warmth_development_workbench.py)

## 外部路线取舍

本次核对 OrionEdit 的官方正常流程。作者建议至少 40 GB GPU 显存。公开版本中 Qwen 底模 10 个安全张量文件及 OrionEdit 两个附加文件合计约 59.31 GB。当前设备 RTX 4060 Laptop 总显存 8,188 MiB，本轮不下载。作者公开样本含生成结果，可作方法示例，尚未取得可作为暖墙、暖肤与真实换灯监督的数据。该路线只完成资源核对，未评价画质。[作者仓库](https://github.com/cityuhkai/OrionEdit#environment) · [底模固定发布](https://huggingface.co/Qwen/Qwen-Image-Edit-2511/tree/6f3ccc0b56e431dc6a0c2b2039706d7d26f22cb9) · [附加权重固定发布](https://huggingface.co/ZeyuJiang1/OrionEdit-qwen/tree/9cfebbf570839c99a9f224e94193a0158588a4e7)

本轮完成的是候选比较入口，未改变产品算法，也未启动训练。可用此入口先跑任何有新信号的内部候选，分别看到底色偏差、迁移不足和已有通过项的退化。旧分区统计、直接减弱风格与参考位置训练已有反例，只有具备此前缺失的可核验监督或可观测线索，才进入下一次候选试跑。独立图像、真人自然评价、功能及完整视频验收仍待可用候选。[位置训练反例](2026-11-24-positional-warmth-formal.md) · [工期与后续验收](2026-11-21-phase-cost-and-gates.md)

## 复现

在项目根执行。使用现有研究环境、固定素材及新输出目录。CLI 默认运行两版，可以用 `--13-only` 仅复跑研究版。可信内部候选的本机工厂可直接调用脚本的 `run(base, out, {"13": research13, "candidate": factory})`；工厂启动提供普通导入、分析和下载 API 的工作台。候选只应读取收到的两个 RGB 输入，目标开态及计分区由评分端使用。此接口不执行任意第三方代码的文件系统隔离。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/test_warmth_development_workbench.py
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_warmth_development_workbench.py $base "$base/warmth-development-workbench-new"
~~~
