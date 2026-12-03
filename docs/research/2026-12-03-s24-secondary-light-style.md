# 已知参考编辑能减少混合光成片误差，固定二次映射仍不足

2026-12-03。选择两张已有次光源标注、此前未取成片的 S24 照片，分别用在不同场景上实际渲染的 Lightroom 预设作对照。用样式 3 互相作参考时，普通两图的平均误差明显高于知道参考编辑前后的二次拟合。后者仍未达线，而且将同一目标自己的前后图交给相同算子，在未参与拟合的区域评分也未达线。现有证据同时指向跨场景迁移和固定二次表达的不足。[事前协议](../../experimental/adaptive-reference-20261113/s24-secondary-light-style-protocol.md)

## 输入、出片与适用范围

从固定发布取六张 JPEG，共 11,232,635 字节。逐件核对 LFS 长度与 SHA-256，解码为 2000 × 1500 RGB8。两张照片分别为户外街景和室内毛绒玩具。它们可以测混合照明和低彩度物体，画面无可用于本轮评分的肤色。发布的次光源掩膜覆盖 43.05% 和 4.02%，标注哪些位置受次光源影响，未提供次光源色值。掩膜沿用发布坐标，在保存成片和回执后读入。照片与用过的衍生物仅留本机，按各自原始内容列入开发，遵守发布方的非商业研究许可。[上游样式和掩膜说明](https://github.com/SamsungLabs/time-aware-awb/blob/55d193db82fe0d92738a22833657c3cfa58468ab/s24-raw-srgb-dataset/README.md) · [发布许可](https://github.com/SamsungLabs/time-aware-awb/blob/55d193db82fe0d92738a22833657c3cfa58468ab/LICENSE.md) · [既有掩膜核验](2026-11-18-s24-mixed-light-availability.md)

各方向的 13 号通过正常上传、分析和 PNG 导出，比较对象使用相同的 80% 强度及默认手动设置。样式 1 为固定基准，它也是一个 Lightroom 预设。目标预期是其样式 1 与相应成片的 80% 混合。固定减半把 13 号成片与目标基准等权混合，二次拟合沿用原 S24 算法。目标自身拟合只用来诊断表达能力，在未参与拟合的像素上评分。样式 2 的室内照片结构相似度为 0.8749，低于 0.90。正常输出全部保留，该对自身成片排除逐像素评分，它作为参考时也排除配对拟合。样式 3 两张均达到旧结构条件，本节的对照仅给出双向可比的样式 3。[上次同款迁移结果](2026-11-18-s24-donor-delta.md)

## 同款样式 3 的实际出片

下表为相对目标发布成片的区域 RGB8 平均绝对误差。预设门槛为各项误差 ≤3，并检查相对基准的有效改色幅度。

| 目标区域 | 13 号两图 | 固定减半 | 已知参考编辑前后 | 目标自身拟合，离线留出 |
| --- | ---: | ---: | ---: | ---: |
| 户外，整图 | 24.32 | 28.79 | 9.81 | 8.33 |
| 户外，低彩度代理 | 20.92 | 29.94 | 6.16 | 6.66 |
| 户外，次光源 | 20.56 | 23.18 | 11.64 | 8.29 |
| 室内，整图 | 37.15 | 36.08 | 9.71 | 5.77 |
| 室内，低彩度代理 | 21.52 | 25.95 | 5.27 | 5.02 |
| 室内，次光源 | 39.53 | 36.54 | 14.02 | 8.11 |

两张目标用样式 1 参考时，13 号整图已有 12.26 和 19.63 的误差。切到样式 3 后，13 号在次光源区分别只给出预期方向改色幅度的 39.9% 和 29.9%。提供参考编辑前后图可恢复到 96.9% 和 81.7%，同时保留明显的颜色误差。室内案例的实际二次成片有偏红紫，目标自身拟合在同一位置仍不完全吻合。两方向的各算法均无完整通过。两张同图对照均逐像素保持。[室内工作台成片](../../outputs/adaptive-reference-20261113/s24-secondary-light-style-a/img_0014-3-compare.png) · [户外工作台成片](../../outputs/adaptive-reference-20261113/s24-secondary-light-style-a/img_0002-3-compare.png)

同一配方的不同显影会随照片变化。当前只证实了这两张图和这一固定二次拟合的边界，不能将所有误差都归到灯光或预设局部性。若接续同一来源，先核对两块受光区域中原先颜色接近的像素是否需要不同的输出。这个检查能区分是否值得引入位置相关映射，或先提高颜色函数的表达能力。现有肤色和真实换灯门槛继续单列。没有新的训练和候选接入。

## 核验与复现

两次工作台及离线出片各用 86.0 秒和 83.1 秒，共 35 份输入、成片、对照图和回执逐件同哈希。独立从落盘图片重算 44 项算法与测区的误差及投影，重新核对六份发布 JPEG、两张同图和六张正常工作台出片。源图与完整输出留在本机。复现沿用已核验的掩膜目录，使用下列命令在新目录复跑。尚无六张素材时，可以在同一脚本使用 `fetch $assets` 补取事前登记的对象，需要时带上本机代理选项。[小型数值及哈希](2026-12-03-s24-secondary-light-style-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$root = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$assets = "$base/s24-secondary-light-style-source-20261203"
$python = './.tools/adaptive-env/Scripts/python.exe'
& $python "$root/probe_s24_secondary_light_style.py" run $assets "$base/s24-mixed-light-index-v1" "$base/s24-secondary-light-style-new"
~~~
