# 真实 Lightroom 前图预览仍缺少跨场景肤色支持

发布方的一张 Lightroom JPEG 引用真实编辑记录。单独取回 79,661 字节的清单后，签名、JPEG 摘要和唯一前图链接都通过相应检查。签发者未获当前官方信任，故本轮按离线对照处理。用同一预览和同源前图分别拟合，再给两张人像实际出片，脸部两种输出相差 11.20 和 4.64 RGB8。两者均超出预先沿用的 1 RGB8 重放一致性线。这份前图预览可以帮助定位来源，当前拟合无法稳定迁移到人脸。 [事前协议](../../experimental/adaptive-reference-20261113/contentauth-real-edit-protocol.md) · [数值与文件身份](2026-12-05-contentauth-real-edit-evidence.json)

## 新增的来源信息

采用 Content Authenticity Initiative 文档仓库的 `crater-lake-cr.jpg` 和 `crater-lake.jpeg`。两张的 Git blob、长度、解码及方向已核对。成片中只有外置清单的地址，纯离线直接读 JPEG 时没有可用内嵌记录。仅从该固定公开地址取清单副本，验证器仍禁用远端查询和 OCSP。官方信任列表的 Git blob 与 12 月 4 日归档相同。签名和文件摘要通过时，状态仍为 `Valid`，失败项为 `signingCredential.untrusted`。 [发布方图像与复现身份](https://github.com/contentauth/example-assets/tree/c37f93e115289ac1ef00f899a860e6e08ab9886f/images) · [官方信任列表](https://github.com/c2pa-org/conformance-public/blob/dd91e6860a3328e400e9988bc6511915907ae43f/trust-list/C2PA-TRUST-LIST.pem)

活动清单描述了打开图像以及六项 ACR 调整。动作名对应黑色、对比度、曝光、高光、阴影和白色。引用的 256 × 192 预览在同尺寸下与同源早期 JPEG 相差 1.76 RGB8，与已编辑 JPEG 相差 15.04 RGB8。两份前图分别与成片配准时，梯度余弦都超过 0.997。早期 JPEG 没有活动清单。一个以裁切、缩放为主的独立 Photoshop 示例没有符合本轮规则的父项。证据只适用于所选示例。 [读取器和来源预览字段](https://opensource.contentauthenticity.org/docs/getting-started/inspect/)

## 实际出片

旧 1.3 和 13 号分别通过正常入口导出未编辑湖景参考与编辑后参考的成片，统一 80% 强度、默认手调。另用同一尺寸的完整早期 JPEG 或前图预览训练既有颜色重放，两臂使用同一个编辑后参考、同一个留出格和同一个目标。参考留出格误差分别是 0.80 和 1.87 RGB8，两个拟合都低于 3。随后重读实际出片比较目标测区。

| 目标 | 两种离线重放的整图差 | 脸部差 | 亮中性色差 | 原 13 号用未编辑参考时的亮中性色偏差 |
| --- | ---: | ---: | ---: | ---: |
| Gros | 2.47 | 11.20 | 1.02 | 19.14 |
| Linus | 2.72 | 4.64 | 1.26 | 14.58 |

上表均为 RGB8 平均绝对差。前三列比较用完整同源前图和低分辨率预览得到的两份成片。末列比较未编辑参考的 13 号输出与原目标。没有目标的作者成片，无法把任一离线重放当成目标的正确调色。浅色测区采用现有自动条件，含亮近中性色，与真实墙面类别并非逐像素对应。 [本机并排图](../../outputs/adaptive-reference-20261113/contentauth-real-edit-20261205-checked-b/compare.png)

判断依据有两层。签名状态决定是否能在产品中自动信任这条记录。即便来源关系准确，参考图中的拟合误差也不能代表跨场景肤色误差。这次保留一组实际明暗编辑来源和相应失败成片。后续只有独立的编辑证据能给出可验证的作用范围，再用对应画质对照决定是否值得接入。正式评估素材和视频验收未启用。

## 复现

本次复用本机 c2pa-python 0.39.0 与两代工作台，无额外安装。图片来自以上固定仓库提交所列原件，仓库许可与照片一同归档，本机仅用于开发检查。Adobe 清单 SHA-256 为 `a5c03c2d08b3811584675a541cf3e8816f376a056ce6c154425fec04bc8eb435`，冻结副本命名为 `crater-lake-cr.c2pa`。固定原件大小、Git blob 与校验代码见探针。照片、原清单、预览及完整成片留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$source = "$b/contentauth-real-photo-intake-20261205"
$env:PYTHONPATH = ".;$r;$b/reference-signed-parent-source/site;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_contentauth_real_edit.py" $b $source "$b/contentauth-real-edit-replay-a"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_contentauth_real_edit.py" $b $source "$b/contentauth-real-edit-replay-b" --reverse
~~~

## 独立复算

正序和反序的 23 个输出文件逐字节一致。另用不相关的 Photoshop JPEG 配同一份真实清单，读取器报告图像摘要不匹配。重新解码 8 张工作台导出和 4 张离线重放，核对输出哈希与 6 个目标测区的误差。现有工作台的 4 项评分测试通过。

在每个目标测区取 4,096 个等间隔像素，把三通道最大差作为颜色距离，只检查参考是否见过相近目标颜色。Gros 脸部像素中，在预览和完整前图里能找到距离不超过 3 RGB8 的比例分别是 0.63% 和 0.83%，亮中性色分别为 26.15% 和 13.92%。Linus 脸部分别为 18.82% 和 16.14%，亮中性色均超过 74%。参考和目标的取色覆盖结果支持优先检查各颜色区域是否有匹配样本。这批比较无法单独证明颜色覆盖是误差的唯一原因。

对 Gros 的脸部，沿相同目标原片计算的红减蓝中位变化，1.3 和 13 号分别为 −32 和 −47，完整前图和预览重放分别为 −1 和 −11。两个重放都没有新增通道端点。预览重放仍比完整前图更暗、更偏冷，说明只检查裁切也会漏掉这一类偏色。其余测区的亮度、色差与端点比例见数值摘要。
