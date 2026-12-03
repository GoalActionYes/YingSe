# 已知参考编辑时的空间重放与暗部检查

2026-12-03。四组室内 REPID 开发对照的旧三次映射已经保住了整体风格，部分通道被额外压到 0。为判断换一种空间渲染方式是否值得，比较同一批参考编辑前后图驱动的全局三次映射和外部 MetaDC-INR 重放。两种方法均用同一目标原图和同一 80% 强度。外部模型可以根据邻域和位置改变同色像素的输出。此对照用于离线诊断，不能说明普通参考图中如何取得正确编辑信息。[事前协议](../../experimental/adaptive-reference-20261113/metadc-repid-dark-detail-protocol.md) · [旧成片及测法](2026-12-03-repid-held-targets.md)

## 成片与判断

| 参考 → 目标 | 整图，三次／空间 | 肤色，三次／空间 | 浅色区，三次／空间 |
| --- | ---: | ---: | ---: |
| 1831 → 4383 | 0.88／3.99 | 0.49／1.71 | 0.51／6.16 |
| 0804 → 4383 | 1.28／5.05 | 0.63／2.27 | 0.50／4.67 |
| 1831 → 4639 | 0.82／3.25 | 1.50／6.43 | 1.44／5.25 |
| 0804 → 4639 | 1.37／4.64 | 2.62／7.43 | 1.23／3.42 |

各数值以同一目标的发布编辑在 80% 下的成片为参照，单位为 RGB8 平均绝对误差。四组空间成片的整图误差都低于 1.3、13 号和固定减半中的最好结果，仍高于 3，浅色区也全部高于 3。1831 → 4639 的脸部新增极值通道比例由全局三次的 3.44% 降到 0.57%，接近预期的 0.52%。目标 4639 两个方向的脸部超额比例均值由 2.88 降至 0.023 个百分点，超过事前的减半要求。与此同时，1831 → 4639 的浅色区仅保留预期暖调的约 38%，0804 → 4639 的脸部约为 61%。浅色区取自旧工作台登记的亮低彩度像素，涵盖浅色材质，不能由此推出白墙实际得分。[本机出片对照](../../outputs/adaptive-reference-20261113/metadc-repid-dark-detail-10-a/compare.png)

两组原样参考前后相同的负例均未通过。4383 的浅色区误差为 3.70。4639 的脸部和浅色区为 5.53 和 6.71。图板的前四行依次展示目标原图、13 号、全局三次、空间重放、预期，最后两行保留无编辑负例。肉眼可见 4639 的空间成片保留的橙暖效果比发布结果弱。此观察由实际成片与区域读数支撑，未取得真人审美评价。

按已有暗区定义另做解释检查。原图 Rec.709 亮度不超过 32 的像素内，旧方法的暗部平均误差为 0.57–0.77，空间重放为 1.33–3.14，四个方向均增加。旧重放新增的零主要来自原图码值 1 或 2 的单个通道，旧复核没有发现整像素误变纯黑。因此新增极值减少，只代表该计数改善。在这些照片中，暗区实际颜色离发布成片更远。[旧暗部复核与测区](2026-12-03-repid-near-endpoint.md)

结束这套 10 步空间重放配置。增加步骤、替换模型或降低通过线不足以作为继续投入依据。事前 100 步的严格运行被算子阻断，允许算子提示的同配置测试近四分钟仍未完成第一组，已在出片前停止。100 步画质未测定。全局三次映射保留作诊断基准。下一轮应先取得普通两图中可复验的编辑线索，再决定如何渲染。候选须在实拍换灯和有意暖调两类成片上同时减少误迁移、保住参考风格，并按原门槛核对暗区、肤色和浅色区。

## 复现与许可

两遍各生成四份空间调色和两份无编辑对照。仅计外部模型逐参考拟合与整图渲染，两遍分别为 237.64 和 239.67 秒，CUDA 分配峰值为 4,146,658,304 字节。单张成片有 3–13 个颜色通道相差 1 码值，其他通道一致。六组的平均差均低于 0.000012 RGB8，区域极值误差和全部通过判定符合复验要求。独立脚本从原图、落盘成片和原评分区域重算 80% 混合、各门槛和暗区误差。既有工作台评分的四项测试通过。这些耗时不包含独立评估、视频解码和编码。[数值与文件身份](2026-12-03-metadc-repid-dark-detail-evidence.json)

上游文件来自固定 GitHub 提交 `f9692d7cf83fc1e479a4bd72f5151a573765de8c`。取 `LICENSE`、`dataset.py`、`model.py`、`predict.py`、`utils/__init__.py`、`utils/losses.py`、`utils/metrics.py`、`weights/meta_model_ft.pth`，共 2,025,877 字节。每份按对应 Git blob 核查。权重 1,982,040 字节，SHA-256 为 `e284b6c1380f8de042b17d524b34bbd0d51a65922f403b5edcb248d32c81fdcd`，只从作者固定发布加载，启用 PyTorch 权重张量加载模式。上游为 CC BY-NC-SA 4.0。第三方实现、权重和媒体保留本机研究目录。[作者固定发布](https://github.com/birdortyedi/MetaDC-INR-retouching-transfer/tree/f9692d7cf83fc1e479a4bd72f5151a573765de8c) · [许可](https://github.com/birdortyedi/MetaDC-INR-retouching-transfer/blob/f9692d7cf83fc1e479a4bd72f5151a573765de8c/LICENSE)

现有 Python 3.12、PyTorch 2.6.0 CUDA 12.4、torchvision 0.21.0、Kornia 0.7.0 和 RTX 4060 Laptop 环境保持。上游模块导入需要 scikit-image 0.25.2 和 lazy-loader 0.4，已有环境缺这两项，分别从 PyPI 取固定 Windows CPython 3.12 wheel 和纯 Python wheel。按 PyPI 发布摘要核对，解包到研究目录的 `site`，无需改动任何应用的依赖。两件共 12,911,571 字节。[scikit-image 发布](https://pypi.org/project/scikit-image/0.25.2/) · [lazy-loader 发布](https://pypi.org/project/lazy-loader/0.4/)

从仓库根运行，需已有 REPID 研究输出及上述文件。使用两个没有占用的输出目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$scripts = 'experimental/adaptive-reference-20261113'
$vendor = "$base/metadc-inr-upstream-f9692d7"
$env:PYTHONPATH = ".;$scripts;$vendor/site;.tools/harmonizer-eccv2022-20261118/deps;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;.tools/tf-convert-env/Lib/site-packages;.tools/vision-advisor-env/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:CUBLAS_WORKSPACE_CONFIG = ':4096:8'
$env:TORCH_FORCE_WEIGHTS_ONLY_LOAD = '1'
$python = './.tools/adaptive-env/Scripts/python.exe'
$parent = "$base/repid-held-targets-a"
$first = "$base/metadc-repid-dark-detail-check-a"
$repeat = "$base/metadc-repid-dark-detail-check-b"
& $python "$scripts/probe_metadc_repid_dark_detail.py" $parent $vendor $first --steps 10
& $python "$scripts/probe_metadc_repid_dark_detail.py" $parent $vendor $repeat --steps 10
& $python "$scripts/verify_metadc_repid_dark_detail.py" $parent $first $repeat
~~~
