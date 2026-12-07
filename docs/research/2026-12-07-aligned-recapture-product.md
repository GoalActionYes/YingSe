# 三组旧同画面误判对实际成片的影响

现有候选仍会接受三组有真实重拍记录的输入。先检验阻止固定 CUBE 后，普通空间调色能否同时减轻这些样片中的浅色误染。从冻结的 47 组反例和 14 组已知前后图里取当前软件已经接受的全部五组，保留三组重拍和两组已知同原片前后。该小样用于判断回退动作，不作为完整分类器的验证。 [原候选的认证对照](2026-12-07-s24-native-cube.md)

用当前课程候选 `ac6469f`，相同目标、参考、默认微调和 80% 强度出两份 PNG。第一份走正常固定映射，第二份只在本机研究调用里关闭同画面固定拟合，走同一候选的常规空间渲染。实际 PNG 导出接口和模型保持一致。对已知重拍，看用户希望保持目标颜色时的偏离。对已知前后图，按其 80% 写出已知期望。测区沿用目标原片中亮度 40–220、最大与最小通道差 ≤20 的近中性色像素和全图，前者至少 256 个像素。评估素材身份不会进入正常软件推理。

只有三组重拍的整体和近中性色偏离均下降且不新增可见退化时，再验证是否值得修改默认回退。继续保留既有 ≤3 RGB8 检查线。真实同原片的重放需要保持，关闭固定路径对正例的影响也在同一表报告。无训练，单遍预算 3 分钟。两组出图按正反顺序重复，所有本机媒体保留。


## 实际出片

回退到常规空间调色只能改善两个蓝灯重拍。白灯重拍的近中性色误差扩大，且两个已知调色前后案例丢失原本可重放的变化。五组只有明确同原片并通过固定映射的两组能满足近中性色 3 RGB8 门槛。回退试验没有达到修改默认渲染的条件。 [十张实际 PNG 的并排图](../../outputs/adaptive-reference-20261113/aligned-recapture-product-20261207/final/comparison.png)

| 固定输入 | 全图原路径 → 空间回退，RGB8 | 近中性色原路径 → 空间回退，RGB8 |
| --- | ---: | ---: |
| CHROMA，白灯强度变化重拍 | 12.21 → 17.41 | 11.53 → 17.66 |
| MLS 02，蓝灯重拍 | 13.24 → 8.89 | 12.57 → 8.38 |
| MLS 03，蓝灯重拍 | 15.31 → 8.02 | 13.63 → 7.54 |
| MLS 02，已知同原片调色 | 1.07 → 3.78 | 1.80 → 8.34 |
| MLS 03，已知同原片调色 | 0.91 → 2.82 | 2.04 → 8.21 |

辅助检查中，采用已有平坦块细纹理读数，三组重拍的相关系数为 0.176–0.293，两组同原片为 0.962–0.971。它在这几个用过的案例中能区分重拍，成片仍需要明确的调色方向。以白灯重拍为例，浅色相对原片的编码亮度平均绝对差从 11.68 增至 18.09，红减蓝差也从 1.58 增至 9.96。把固定映射关闭时还引入了额外色变化。若继续验证，应为真实换灯和有意调色分别评估后续处理，保留 CUBE 资格与成片质量的独立决策。 [数值和输出身份](2026-12-07-aligned-recapture-product-evidence.json)

未改动课程版。首遍驱动将 HTTP 服务包装器的返回值误作服务本身，在首次分析前退出，保留该目录；修正后正反序的 10 张 PNG、并排图和报告逐字节一致。另用 Pillow 和 NumPy 从落盘图独立复算 20 项误差。

## 本机复现

同一研究仓库的既有 `probe_aligned_cubic_fine_residual.fixtures()` 提供冻结的正反例。用 S24 导出阶段生成的 `candidate-controls.json` 选取 `candidate.accepted` 为真的全部五组。在本机 `$study` 目录把这五组各保存为 `{name}-target.png` 和 `{name}-reference.png`，同时写入 `inputs.json`。其 `rows[name]` 包含 `group`（positives 或 negatives）和 `inputs`（PNG 文件名对应 SHA-256）。按 `sort_keys=True, indent=2` 写 JSON，并在顶层 `parent` 记录旧控制回执 SHA-256。完整输入及成片保留在本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$course = 'C:/Users/HP/.codex/worktrees/course-linear-aligned-fallback/创新联合大作业'
$study = "$b/aligned-recapture-product-20261207"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_aligned_recapture_product.py" $study $course "$study/replay" --reverse
~~~
