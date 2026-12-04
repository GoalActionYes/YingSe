# 平坦区高频残差无法稳定区分实拍光线与后期暖调

2026-12-04。从普通参考照片读取平坦区三通道高频残差，在拍摄来源留出后，原样只识别出 3／16 张有意暖调，统一 JPEG 重存后为 4／16。拿它控制已知暖调的开关，MIT 两档误加暖色、Gros 两档漏加暖色，四个成片组合均未通过。停止这套固定高频读法。 [事前方案](../../experimental/adaptive-reference-20261113/capture-noise-warmth-protocol.md) · [数值摘要](2026-12-04-capture-noise-warmth-evidence.json)

## 为什么测高频残差

实拍换灯和后期加暖在局部颜色接近时，13 号仍会跟随拍摄条件。真实换灯影响传感器接收到的光，数字处理会改变照片中已有的信号和波动，因此试着从平坦区域的细小波动判断来源。普通成片的高频残差也受相机处理、纹理和压缩共同影响。方案固定了主体无关的图块选择，比较颜色统计与三通道高频统计的辨别效果。留出组的照片不参与校准。JPEG 重存时采用质量 92 和 4:2:0，校准值沿用原样。 [近色实拍的既有门槛](2026-11-30-global-warm-light-look-overlap.md) · [sRGB 相机噪声研究](https://openaccess.thecvf.com/content/CVPR2022/papers/Kousha_Modeling_sRGB_Camera_Noise_With_Normalizing_Flows_CVPR_2022_paper.pdf)

## 真实照片和配方的判断结果

| 留出资料 | 原样正确 / 总数 | JPEG 重存正确 / 总数 | 高频臂的主要失败 |
| --- | ---: | ---: | --- |
| Clemons 两位真人 | 10 / 20 | 10 / 20 | 两种格式都是全判实拍，漏掉全部 10 张数字暖调 |
| Gros 人像 | 2 / 4 | 4 / 4 | 原样漏掉两个暖调，重存后通过 |
| MIT 室内 | 2 / 4 | 2 / 4 | 两种格式都误把未编辑参考判为暖调 |
| PIXLS 两位摄影者的公开作者配方 | 1 / 4 | 2 / 4 | 重存后两张作者暖调均漏掉 |
| 全部 | 15 / 32 | 18 / 32 | 同一颜色基线两种格式均为 18 / 32 |

每个来源的实拍态和编辑态都需达到 75%，完全留出的作者配方还需两个编辑态都判对。32 张参考在两种格式下均取得足够图块，最少 216 格，失败不能归于这项素材缺测。Gros 重存后的局部成功也未跨到另两组。Clemons 的原件包含相机曝光、自动白平衡和实拍姿态变化，只有论文明确对应的一档有公开灯档标签。PIXLS 成片由真实社区配方经本地原生流程重放，额外含该配方的显影变化和颗粒。两类资料都保留用于开发。 [Clemons 原件](2026-12-01-clemons-frontal-warmth.md) · [PIXLS 作者配方及许可](2026-12-03-pixls-creator-gold200.md)

## 误判怎样影响成片

探针只决定固定的一款暖调开不开，每次只有一张普通参考。渲染使用目标原图、同一固定表和相同强度，离线测区与标准成片不进入判断。正常 13 号及减半成片通过旧回执、参考哈希和同图控制确认，复用已知结果。

- **MIT 左墙。** 两档未编辑参考都被判为暖调，左墙因此偏 5.81 RGB8，超过 3 的门槛。两档的开态成片可达到已知的预期暖调，但相应关态已经同样偏暖，真正随参考开启的风格增量为零。
- **Gros 右脸颊。** 两档实拍参考均保住原色，但两档有意暖调也保持原图，右脸颊相对预期差 5.52 RGB8，风格增量为零。

这两个相反错误表明当前读法不足以决定哪些参考颜色应该迁移。重存后偶然过线的单组没有晋级。没有训练新权重或更换可交付版本。 [本机成片](../../outputs/adaptive-reference-20261113/capture-noise-warmth-d/comparison.png)

## 复现

复用上一阶段已核验的回执和本机素材。前一轮核对发现软件归档的模型标识与权重哈希是两个字段，已分别核验。出片验证同时比对了旧的 80% 合成顺序，避免把强度差计入研究结果。图像、运行数据和已有模型留在本机。

两遍分别用时 32.91 秒和 32.75 秒，73 张 PNG 逐字节一致。验证器独立重算 256 个分类决定、360 项区域成绩，并检查探针实际成片逐像素符合各自的开关状态。既有工作台与渲染测试共 8 项通过。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$root = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$py = './.tools/adaptive-env/Scripts/python.exe'
$a = "$base/capture-noise-warmth-replay-a"
$b = "$base/capture-noise-warmth-replay-b"
& $py "$root/probe_capture_noise_warmth.py" $base $a
& $py "$root/probe_capture_noise_warmth.py" $base $b --reverse
& $py "$root/verify_capture_noise_warmth.py" $base $a $b
~~~
