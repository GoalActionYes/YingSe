# 红蓝细节读数识别到一组暖调，JPEG 重存后全部漏判

从普通参考图的平坦区域测量红蓝通道的细微波动，只在识别到已知暖调时应用固定配方。Gros 人像的 PNG 候选同时保住原色和有意的暖调，是四个主成片组里唯一完整通过的组。四张主测 JPEG 暖调参考全部漏判。将 JPEG 改为 4:4:4 以保留原有色度采样分辨率，四个判断仍全部漏掉。结束这套固定读数。 [事前协议](../../experimental/adaptive-reference-20261113/reference-channel-noise-protocol.md) · [JPEG 对照协议](../../experimental/adaptive-reference-20261113/reference-channel-noise-jpeg-protocol.md)

## 为什么检查细微波动

相近的参考色差可能来自光照，也可能来自后期。理想原始传感器的泊松模型中，多收光会使方差随平均光子数成比例变化；对既有图像乘上数字增益时，方差按增益平方变化。本轮在显影后的 RGB 中反向线性化，取平坦小块里的 2×2 对角线差，并以平均信号归一化。用固定的带色模拟增益对齐两种图的平均颜色，所得红蓝读数差为 0.550，最大线性通道平均差约 0.00010。实际图像的读数也包含纹理、去马赛克和压缩，只称为高频残差。 [原始传感器噪声模型](https://pubmed.ncbi.nlm.nih.gov/18784024/)

冻结 MIT 复印室、Gros 人像、Beyond RGB 边界样片的两档现场光，以及同一预设开、关状态。原 PNG 与 JPEG85／4:2:0 从同一像素阵列导出。MIT 与 Gros 只用对方的 PNG 做校准；Beyond RGB 仅在两个校准同意时使用判断。24 张参考都达到 32 个有效区块，支持数为 384–2272。评分使用普通目标与单张参考的出片，闭集诊断提前知道暖调配方，只检验能否决定何时应用它。

| 主开发对照 | 原 13 号完整通过 | 固定减半 | 红蓝读数 |
| --- | ---: | ---: | ---: |
| MIT PNG、JPEG | 0／2 | 0／2 | 0／2 |
| Gros PNG、JPEG | 0／2 | 0／2 | 1／2 |
| 两来源主参考分类 | — | — | 11／16 |

Gros 换灯后的左脸颊，原 13 号关态误差为 4.44 RGB8，预期暖调只迁移了 57.5%。候选在 PNG 上的关态保持原图、开态完全应用已知配方。相同参考重存 JPEG 后，候选把暖调也当成关闭，与预期暖调的脸颊相差 6.98 RGB8。MIT PNG 漏掉一档有意加暖，Beyond RGB 四个开态全漏。11 项原通过检查失守，其中主来源 9 项。 [Gros PNG 成片](../../outputs/adaptive-reference-20261113/reference-channel-noise-a/gros/png/compare.png) · [同源 JPEG 成片](../../outputs/adaptive-reference-20261113/reference-channel-noise-a/gros/jpeg/compare.png)

## 拆开 JPEG 里的色度降采样

追加对照从相同的 12 张 PNG 输出重存，统一 JPEG85。按 4:2:0 重存的 12 张解码像素全部复现原归档，4:4:4 仅取消色度降采样。未修改读数和校准中心。

| 固定编码 | 主关态正确 | 主开态正确 |
| --- | ---: | ---: |
| PNG | 4／4 | 3／4 |
| JPEG85 4:2:0 | 4／4 | 0／4 |
| JPEG85 4:4:4 | 4／4 | 0／4 |

Gros 基础灯下的开减关读数在 PNG 为 −0.136，JPEG 4:2:0 为 +0.040，JPEG 4:4:4 恢复为 −0.151。只恢复变化方向不足以恢复跨拍摄来源的绝对判定。MIT 两档用 4:4:4 后仍与 PNG 的方向相反。这说明在这批样片上，仅取消色度降采样无法解决问题。该试验未单独隔离量化、颜色转换及边缘变化的贡献。

## 复验与决定

两遍主出片分别耗时 28.09 与 26.01 秒，24 张候选、6 张同图、6 张图板、3 个 JSON 共 39 件逐字节一致。另按逐块实现从原参考重算全部 24 个读数，核对 30 张候选和同图，独立复算 28 个区域的两档误差、风格响应及漂移。JPEG 补充对照的两遍回执也逐字节一致。 [机器摘要及文件指纹](2026-12-04-reference-channel-noise-evidence.json)

单组通过说明固定已知风格确实能在普通双图时恢复，真实 JPEG 的漏判仍会让用户得到没有暖调的成片。该线索因此不进入软件。当前没有用新数据或新模型放宽既定门槛。后续仍需保留现场光与有意调色的交叉测试，不以对单一素材或编码的正确判断代替产品验证。

沿用 [旧原尺寸成片环境](2026-12-04-reference-local-contrast.md#复验与后续)，从仓库根运行。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$root = 'experimental/adaptive-reference-20261113'
$python = '.tools/adaptive-env/Scripts/python.exe'
& $python "$root/probe_reference_channel_noise.py" $base "$base/channel-noise-new-a"
& $python "$root/probe_reference_channel_noise.py" $base "$base/channel-noise-new-b" --reverse
& $python "$root/verify_reference_channel_noise.py" $base "$base/channel-noise-new-a" "$base/channel-noise-new-b" "$base/channel-noise-jpeg-new.json"
~~~
