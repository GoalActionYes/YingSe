# Deep Preset 的温度参数没有区分实拍换灯与暖调

用作者公开的 wPPL 模型，从普通目标图与参考图预测 69 项 Lightroom 参数。56 个输入给出了同一个取整后预设，预选的温度参数全部为 0。闭集合成中的 28 张未编辑参考都保住了目标颜色，28 张有意后期加暖也全部保持原图。1.3、13 号、13 号减半和新读出各有 **0／14** 个开关组合通过原成片门槛。结束这套参数读出及固定阈值。 [事前协议](../../experimental/adaptive-reference-20261113/deep-preset-control-readout-protocol.md) · [作者的固定推理入口](https://github.com/minhmanho/deep_preset/blob/04eb47352e2f4cd643d466c7c6835f17d9513c92/dp.py) · [数值证据](2026-12-05-deep-preset-control-readout-evidence.json)

## 成片说明

四个参考来源为 MIT、Gros、Ambient6K、UW。复用之前固定的两档现场拍摄条件与暖调开关，分别提供 PNG 和 JPEG。目标为同一张已用开发人像，包含皮肤和亮近中性测区。留源阈值只取其他来源的 PNG 读数，UW 不参与定阈值。未编辑时应保持目标，暖调开态的期望由同一固定表得到。按照事前规则，参数只负责在这两个端点之间选择，未用 Lightroom 重放整个 69 项预设。 [开发素材与正常工作台出片](2026-12-04-warm-codec-training.md)

| 参考输入及目标测区 | 关态偏离原图，13 号 → 参数读出 | 开态偏离预期，13 号 → 参数读出 | 开态响应，13 号 → 参数读出 |
| --- | ---: | ---: | ---: |
| MIT，JPEG 基准灯，亮近中性 | 5.24 → 0.00 | 2.94 → 9.57 | 53.1% → 0% |
| Gros，JPEG 基准灯，肤色 | 5.86 → 0.00 | 8.57 → 6.34 | 51.6% → 0% |
| UW 第二段，JPEG 基准灯，肤色 | 36.85 → 0.00 | 36.68 → 6.34 | 30.3% → 0% |

误差单位为 RGB8 MAE。独立逐像素核对的 56 张候选全部等于目标原图，原 13 号的 15 个通过分项在这一选择中退化。UW 人像两项绝对误差降低较多，同时所有有意暖调均漏掉。因此不能据此推进自然画质验收。 [Gros 本机对照](../../outputs/adaptive-reference-20261113/deep-preset-parameter-result-20261205-a/gros/jpeg/compare.png) · [UW 本机对照](../../outputs/adaptive-reference-20261113/deep-preset-parameter-result-20261205-a/uw-zoom_video2/jpeg/compare.png)

## 核验与后续

正反两遍的 56 张候选、14 张图板、一张同图和三份 JSON 共 74 件，逐文件哈希一致。另逐层用矩阵乘法重算作者的参数输出。抽查 12 张实际 JPEG、同图及三张强改色对照，未取整的归一温度最大跨度为 0.00000116，其余任一维的最大跨度为 0.00002688。这支持该发布模型的测试输入响应接近常值，而非仅因输出取整。该结论覆盖固定 wPPL 查询方式及这批素材。作者也发布了不带 PPL 的版本，本阶段未使用。 [作者的两版分别用途](https://github.com/minhmanho/deep_preset/blob/04eb47352e2f4cd643d466c7c6835f17d9513c92/README.md) · [69 个参数的定义及范围](https://github.com/minhmanho/deep_preset/blob/04eb47352e2f4cd643d466c7c6835f17d9513c92/data/base_presets.json)

在既有 47.5 MB 图像权重之外核验 21 段、1,023,705,412 字节的参数头。取件从作者声明的归档进行，按 64 MiB 分割各张量范围，逐段核对长度、Content-Range 和 SHA-256。沿用现有隔离环境，没有训练。源码和权重许可仅用于非商业研究，文件和成片留在本机。后续需要能在普通图像里对真实光和有意后期给出有区分力的证据，才值得投入渲染器或监督训练。 [作者许可](https://minhmanho.github.io/deep_preset/#license)

## 本机复验

使用同一固定发布的参数回执及局部字节文件，工作台原版和素材路径使用先前已冻结的开发归档。本轮未读取独立验收素材。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
$assets = "$b/deep-preset-parameter-screen-20261205"
& $py -X utf8 "$r/probe_deep_preset_control_readout.py" $b $assets "$b/deep-preset-parameter-repro-a"
& $py -X utf8 "$r/probe_deep_preset_control_readout.py" $b $assets "$b/deep-preset-parameter-repro-b" --reverse
~~~
