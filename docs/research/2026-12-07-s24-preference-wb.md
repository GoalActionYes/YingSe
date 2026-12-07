# 同一相机原始像素的中性、相机和偏好白平衡

FX9 图版显示不同相机曲线可能令成片差异大于换灯，但不能把拍摄与相机曲线分开。S24 上游给同一 RAW 同时标注了中性白平衡、相机估计和人工偏好。使用同一原始像素和颜色矩阵，可单独比较这两种白平衡改变在普通参考模式里的响应。 [FX9 实拍对照](2026-12-07-fx9-profile-light.md) · [S24 发布与白平衡标签](https://github.com/SamsungLabs/time-aware-awb/blob/55d193db82fe0d92738a22833657c3cfa58468ab/s24-raw-srgb-dataset/README.md)

- 固定已经登记的训练段拍摄标识 0004、0007、0027。0004 和 0027 为自然室内场景，0007 为夜景，三组均标为人工光。固定下载三个 16 位 PNG，合计 49,649,851 字节，下载上限 53 MB。使用本机已核验的标签文件和 S24 公开衍生固定提交。依许可仅用于本机非商业研究。 [数据许可](https://github.com/SamsungLabs/time-aware-awb/blob/55d193db82fe0d92738a22833657c3cfa58468ab/LICENSE.md)
- 对各场景用同一原始样本、照明到相对通道增益的固定规则、发布的色彩矩阵及该场景共同曝光倍率。以发布中性版线性 RGB 的 98 分位把曝光固定到 0.60，随后统一 sRGB 编码。只改变白平衡向量。相机估计态作为由显影引入变化的控制，偏好态作为已知人为选择。用现有剪映对照的真人目标及 S24 0004 中性目标，公开素材只用作开发。
- 真正的普通两图经 `ef94536` 候选的线上同款本地分析和 PNG 导出，以 80% 强度和默认微调重放三个参考状态。人像比较三个参考原片，S24 0004 比较异景 0007、0027。对照臂在参考的中性、偏好两个显示成片上拟合线性 RGB 的 3 × 3 变换，再重放到目标。该臂使用额外的参考前图，不当作单图自动成绩。目标答案由已知的参考白平衡变换按显示线性 RGB 转换后施加到同一目标，最终保持相同的 80% 口径。它定义的是已知调整的重放目标，未代替目标摄影师作主观选择。
- 分区检查全图、浅色、人像两颊和两处背景。保持误差使用 ≤3 RGB8，有意变化投影 75%–125% 且增量误差 ≤3 RGB8。目标已知变化小于 3 RGB8 的区域只报告，不把它计为有效风格通过。另记录参考相机态与偏好态的直接像素差，及参考变化被转移的各项成片。若已知前后臂通过而普通双图未通过，保留证据用于开发参考意图识别；若两臂都未通过，检查变换表达或参考支持，停止盲目加训练。
- 无训练，单遍运行上限 180 秒，反序复跑。保留同图旁路和完整失败。所有标注、相机参数及目标效果只用于测试输入构造、评分或已标明的离线对照。此来源不验证实体换灯、完整视频或正式独立自然评价。


## 实验结果

两份白平衡版本来自同一 RAW，额外给出参考中性版后，固定白平衡偏好能在另一张照片上有效重放。普通双图在 11 个有足够变化的区域通过 4 项风格响应，已知前后图通过 11 项。普通模式在五个组合里的中性参考整图偏差均高于 3 RGB8。两条结果说明，这组经过标注的偏好变化能够表达，普通输入对照仍会把参考自身的外观一起迁移。 [五组合实际成片](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/forward/comparison.png)

| 夜景 0007 的参考变化传到真人目标 | 普通双图方向响应 | 已知参考前后重放方向响应 | 重放增量误差，RGB8 |
| --- | ---: | ---: | ---: |
| 左颊 | 84.4% | 99.9% | 0.06 |
| 右颊 | 81.2% | 100.0% | 0.06 |
| 左浅背景 | 59.0% | 99.9% | 0.04 |
| 右浅背景 | 57.1% | 99.7% | 0.05 |

不叠加偏好时，0007 的中性参考仍令普通模式的两颊分别偏离原片 25.29 和 25.80 RGB8。改用相机估计态，成片在两颊相对中性参考进一步变化约 8 RGB8。上表中的方向是已知变化的投影，不能抵消底色偏差。0004 的相机态与偏好态全图平均只差 0.151 RGB8，每像素三通道均不超过两码值，但该方向的目标调色信号也弱，只有两处浅背景刚好达到 3 RGB8 的有效信号线。因此保留这个近似外观例，继续把真实复杂风格和实际灯光留作独立验证。 [逐区数据和输入身份](2026-12-07-s24-preference-wb-evidence.json)

## 固定 CUBE 的交接结果

从已验证的 0007 中性与偏好前后图提取矩阵，采样为 64³ sRGB CUBE，其中已烘入 80% 强度。用前一轮的 FFmpeg 浮点输入、三线性及显式输出转换，与直接重放比较。真人照片平均误差 0.0054 RGB8，室内照片 0.0023 RGB8，最大通道误差均为 1。这个 CUBE 表达全图固定白平衡变换，已验证范围为两张 sRGB 照片。课程版普通双图算法、视频和 Premiere／达芬奇原生导入另有独立的验收范围。 [本机 CUBE](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/cube/yingse-s24-paired-wb-80-srgb.cube) · [外部查表回执](2026-12-07-s24-preference-cube-evidence.json)

## 复现

RAW 来自固定公开衍生版的 `train/raw_images`，名称为 `img_0004.png`、`img_0007.png`、`img_0027.png`。三张合计 49,649,851 字节。派生版保持原线性色彩空间，以 OpenCV 解码时核验为 16 位三通道。实际评分使用和课程入口同样的 8 位 sRGB。沿用两颊和两处浅背景的原有测区，全部预测、同图旁路和参考出图正反序合计 37 个文件逐件一致。两遍用时 24.73、24.30 秒。另独立从落盘图重算 15 个成片数值和两个外部查表误差。CUBE、两个读回图和数值回执两遍逐字节一致。相应源码可运行，限制许可的数据、完整媒体和 CUBE 只留本机。 [固定衍生版](https://huggingface.co/datasets/Lukhausen/S24-Raw-sRGB-2k/tree/c233b3ab441d24b8fd57c33b0ab99a205fc8b84b)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$runtime = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1205-1369-0_26.1205.1369.0_x64__3k8sg7r9htsxt/dependencies/python/Lib/site-packages'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$runtime"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$course = 'C:/Users/HP/.codex/worktrees/course-linear-png/创新联合大作业'
$work = "$b/s24-wb-preference-20261207"
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_s24_preference_wb.py" $b $course "$work/replay" --reverse
& $py -X utf8 "$r/probe_s24_preference_cube.py" "$work/replay" "$work/cube-replay"
~~~
