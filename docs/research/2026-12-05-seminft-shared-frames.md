# 相关画面找到局部对应，仍未能可靠提取参考调色

用 SemiNFT 作者公开的 Synthetic50，在映色正常接口重放全部 50 组。冻结的几何与颜色验证路径在四组中找到足够的共同图块，但四组均未过原颜色留出门槛。全部 50 张实验成片沿用 13 号。另有四个实拍换光方向均被颜色校验拒绝。当前开发结论是共同画面的可用性取决于几何和稳定的颜色关系，两者都需验证。 [事前协议](../../experimental/adaptive-reference-20261113/seminft-shared-frames-protocol.md) · [作者数据说明](https://arxiv.org/html/2602.08582v1#S3.SS5)

## 取件和比较范围

公开固定版本压缩包为 5,982,169 字节，下载后按作者列出的 SHA-256 核验。实际图像是 50 对源图、参考与对应目标的三元组，共 150 张 512×512 RGB JPEG，另有操作提示文件。作者用相关视频帧和同一预设构造对照，并在参考中加入生成式内容变化。此批只能检验相关场景和合成内容变化，不等同于任意跨场景的真值。发布页标记 Apache-2.0，原图、压缩包、目标成片及完整输出保留本机。 [固定归档与许可标记](https://huggingface.co/datasets/Melany-zju/SemiNFT-dataset/blob/b33d99dc507dc2847bf93d4b3362a372f3fc2e0a/Synthetic50.zip)

1.3、13 号正常上传源图和单张参考、分析、导出 PNG。实验路径先做局部特征匹配与几何校验，再仅用自动筛出的共同区训练已有三次颜色映射。图片内容和成片尺寸使用原目标，不随注册移动。预测落盘后读取目标答案并评估。共 49 组通过源图与目标成片的几何核验，编号 0037 的两张图梯度相关低于 0.75，结果保留并标记无法正式计分。15 张检测到可评分正脸区域，50 张都有近中性色代理测区。脸部和近中性色属于开发代理，未做正式真人评价。

## 出片结果和原因

| 新路径的最终决定 | 样例数 |
| --- | ---: |
| 双向特征匹配点不足 | 19 |
| 匹配点未达到几何约束 | 17 |
| 几何成立，共同图块不足 | 10 |
| 共同图块足够，颜色留出失败 | 4 |
| 正常采用新映射 | 0 |

在有留出读数的四组中，颜色误差为 3.98–6.19 RGB8，高于 1.5 门槛。编号 0026 的厨房人像具有 404 个几何内点，共同图块覆盖 35.55%。该例颜色留出误差仍有 3.98 RGB8，留出 P95 为 11，超过原门槛 4。现有 13 号正式出片相对目标的全图误差为 7.90 RGB8，实验回退后一致。编号 0001 也有 108 个几何内点，独立色差为 6.19 RGB8。 [厨房人像本机对照](../../outputs/adaptive-reference-20261113/seminft-shared-frames-20261205-recovered/new/synthetic/0026/compare.png) · [另一组局部对应本机对照](../../outputs/adaptive-reference-20261113/seminft-shared-frames-20261205-recovered/new/synthetic/0001/compare.png)

49 组可计分样例中，原图、1.3、13 号、13 号减半和实验成片的完整通过数均为零。四个实拍换光方向均具有足够的几何和局部块证据，但在颜色留出阶段失败。它们说明只扩大几何触发范围会引入已知无意调色的输入。复核结果不足以把某一单项认定为全部失败的原因。依据预定条件结束这套几何匹配加三次拟合路径。新对照保留用于检验后续方法是否能区分拍摄内容、结构与编辑。 [逐例数值与文件身份](2026-12-05-seminft-shared-frames-evidence.json)

## 复现

正序的两条工作台出片先完成，后续评分读取 OpenCV 分类器时遇到 Windows 中文路径问题。改为从内存加载同一个分类文件，重新核对工作台已完成的导出回执、映射身份、像素与原 PNG，再评分。校验阈值未变。合成对照中整块遮挡且存在足够共同区域时，已知变换的成片误差为 0.0199 RGB8。遮挡跨越共同块边界并混进颜色检验时，最坏块误差超过门槛，候选正确回退。

恢复的正序与完整逆序输出中，324 张导出、同图和图板 PNG 以及完整 JSON 逐字节一致。两版各 54 张同图逐像素保持。另从落盘图和作者目标复算 580 项整图、近中性色或已登记浅墙指标，并核对实验结果与 13 号逐像素一致。四项已有工作台测试通过。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
$zip = "$b/seminft-synthetic50-source-20261205/Synthetic50.zip"
& $py -X utf8 "$r/probe_seminft_shared_frames.py" $b $zip "$b/seminft-shared-frames-repro-a"
& $py -X utf8 "$r/probe_seminft_shared_frames.py" $b $zip "$b/seminft-shared-frames-repro-b" --reverse
~~~
