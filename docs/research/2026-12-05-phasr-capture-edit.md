# 光照还原没有稳定分开实拍换灯和后期暖调

在 MIT 复印室和 Gros 人像的真实换灯、数字暖调四态上，本机运行了 PhaSR 的 Ambient6K 权重。它根据每张参考的 RGB 图像估计深度和法向，配合 DINOv2 图像特征还原光照。这轮取还原图的红蓝比分数，检验它能否让映色分清现场光色与后期暖调。使用了旧测试完全相同的两套开发来源和 256 像素长边读图。只从另一来源的 PNG 建立阈值，再检查本来源 PNG 和 JPEG。 [事前协议](../../experimental/adaptive-reference-20261113/phasr-capture-edit-protocol.md) · [PhaSR 作者实现](https://github.com/ming053l/PhaSR/tree/8bbe312636ed7d8682c2bae4cf8fa21a3dae7704) · [旧图像分解对照](2026-12-03-intrinsic-warm-edit-separation.md)

| 场景与变化 | 原图红蓝比分数变化 | 还原后分数变化 |
| --- | ---: | ---: |
| 复印室，实拍换灯 | +0.301 | +0.251 |
| 复印室，基础灯下后期加暖 | +0.279 | +0.293 |
| 复印室，另一档灯下后期加暖 | +0.199 | +0.301 |
| 人像，实拍换灯 | +0.224 | +0.193 |
| 人像，基础灯下后期加暖 | +0.236 | +0.205 |
| 人像，另一档灯下后期加暖 | +0.215 | +0.134 |

表内对照为 PNG。分数是有效像素上线性红蓝对数比的中位数。复印室还原图的最低编辑分数高于最高未编辑分数 0.041，满足 0.02 的校准要求。把该阈值用于人像，八张均被判为未编辑，四张非编辑图判对，四张有意暖调漏判。人像自己的开关间隔只有 0.012，校准未通过，反向的八张复印室图全部弃判。直接读原 RGB 的两个来源都无法定阈值。PhaSR 共正确 4／16，距离进入实际调色比较所需的 16／16 还有 12 张。 [复印室本机图板](../../outputs/adaptive-reference-20261113/phasr-capture-edit-20261205-ready-a/mit-comparison.png) · [人像本机图板](../../outputs/adaptive-reference-20261113/phasr-capture-edit-20261205-ready-a/gros-comparison.png) · [数值与图像身份](2026-12-05-phasr-capture-edit-evidence.json)

人像还原图把黑衣调成了带青色的浅衣，4 个 PNG 状态的还原变化在 29.46–36.42 RGB8；开启暖调的换灯人像，有效像素还保留约 60%。因此，这批参考上直接使用还原色值会同时改动原有颜色，无法为跨来源风格判断提供稳定依据。结束用固定 PhaSR 校正后红蓝比判定有意暖调的路线。其余用途仍需单独验证，未用输出作为生产调色参考。

## 运行与复现

第一次启动在补光模型导入前报缺少 natsort，深度和法向已正常生成。补入独立试验目录的依赖后，RTX 4060 Laptop 上两遍分别用 27.64 和 26.44 秒。计时覆盖入口核验、模型加载、几何生成、还原和图板输出，未计取件时间。PyTorch 可见的 CUDA 峰值分配为 2,229 MiB。两遍的 48 份数组、34 张 PNG 和一份 JSON 逐文件一致。独立复算 64 项分数和 64 次判定。

作者公开模型目录的 Ambient6K 文件为 228,319,623 字节，本机取件结果与公开镜像的 SHA-256 相同。DINOv2 Large 原生权重为 1,217,586,395 字节，Depth Anything V2 Large 使用本机已核对的副本，模型页列出的权重条款为 CC BY-NC 4.0。PhaSR 源码为 MIT，作者权重单独的再分发条款未核实。仅在本机研究，源码、模型和实图未进入软件包。 [作者权重目录](https://drive.google.com/drive/folders/10h6CxVZpJGEkXd7g0e1HLTvibehOT-fq) · [PhaSR 公开镜像及校验值](https://huggingface.co/ming0531/PhaSR/blob/20c20dd825790903654228eb71dcbbcd07a286da/CHECKSUMS.sha256) · [Meta 官方 DINOv2](https://github.com/facebookresearch/dinov2#pretrained-models-via-pytorch-hub) · [Depth Anything V2 Large 权重页](https://huggingface.co/depth-anything/Depth-Anything-V2-Large)

复用本机视觉研究解释器、已取件的 DINOv2 源码和 Depth Anything V2 几何模型。临时目录内的 timm、einops 和 natsort 轮子通过 PyPI 发布哈希核验，现有环境未安装或更新包。新的输出目录分别执行下面的正反两遍。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$intake = "$b/phasr-intake-20261205"
$depth = '.tools/StyleGallery-audit/source/pretrained_models/dpv2'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
$wheels = (Get-ChildItem -LiteralPath "$intake/wheels" -Filter '*.whl' | Select-Object -ExpandProperty FullName) -join ';'
$env:PYTHONPATH = ".;$r;$wheels;.tools/StyleGallery-audit/vendor;$b/rlpixtuner-dependencies-v1/vendor;$b/scipy-capacity-20261122/wheel;.tools/tf-convert-env/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:XFORMERS_DISABLED = '1'
$env:HF_HUB_OFFLINE = '1'
& $py "$r/probe_phasr_capture_edit.py" "$b/shared-warm-look-shading-bend-a" $intake $depth "$b/phasr-capture-edit-recheck-a"
& $py "$r/probe_phasr_capture_edit.py" "$b/shared-warm-look-shading-bend-a" $intake $depth "$b/phasr-capture-edit-recheck-b" --reverse
~~~
