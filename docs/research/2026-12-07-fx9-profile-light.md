# Sony FX9 灯色与相机曲线的交叉开发对照

剪映原生对照中，参考现场的青光染到映色输出的脸颊。此前的实拍灯具研究把四种灯固定在同一相机预设，隔离不出相机曲线带来的外观变化。本轮用 Alfonso Parra 摄影测试第 43 页下半图的 2 × 2 条件，检查同一款相机曲线内换灯和同一名义灯色下换曲线各自对映色成片的影响。 [已复验的竞品样片](2026-12-07-current-course-vs-jianying.md) · [摄影师源图版](https://alfonsoparra.com/images/articulos/investigacion/hd/fx9/English-FX9.pdf#page=43)

- 固定 PDF 内嵌的 X95 JPEG。取两行 S-Cinetone、S-Log3／S-Gamut3.Cine 显示版及两列 LED 3200 K、5600 K 的全部四格。每格裁除相同高度的标注区并避开拼接线，保持嵌入图的像素尺寸。检查脸部地标的梯度相关与平移，采用 ≥0.90 和不超过 1 像素。人物姿态和背景渲染条件可能不同，脸部读数使用各格相同解剖部位的 RGB8 中位数差，不冒充逐像素同机位对照。相机白平衡、曝光和 S-Log3 显示转换以作者实际披露范围为准。
- 固定课程版 `ef94536` 和已使用的剪映对照目标。采用普通双图实际 PNG 导出、默认微调、80% 强度。四格各输出一次，再用同一既有 OpenStill golden-hour-skin 色表生成四格有意暖调并出片。保留目标原片、目标同图输出以及同一色表直接作用于目标的离线暖调答案。任何测区或目标答案均不进入软件分析。
- 分别比较原始四格在保持曲线或灯档时的成片差，报告两颊和两处浅背景的 RGB8 平均绝对差、红减蓝方向、脸颊明暗。沿用成片偏移 ≤3 RGB8 和已知暖调投影 75%–125%、增量误差 ≤3 RGB8。输出同时随灯色和曲线显著变化，则以后比较时锁定曲线，当前图版只做压力测试。只有几何和已知拍摄条件同时满足严格要求时才转为训练准入候选。
- 无训练和新环境。从作者站取得不超过 6 MB 的 PDF，仅在本机保存原件与派生媒体。单遍出片预算 180 秒，按相反顺序复跑，另从落盘图独立重算关键区。范围只覆盖一组内容和四种相机条件；独立图片、人评、视频和导出要求沿用原目标。


## 实验结果

在名义灯色同为 3200 K 的两格图版之间切换参考，映色目标两颊平均相差约 **16.5 RGB8**，约等于两颊的明暗变化。保持同一曲线标签，只在 3200 K 和 5600 K 之间切换时，两颊的红蓝方向在两种曲线下相反。这批图版显示，拿不同相机曲线的样张比较时，不能把成片变化全部算到灯色上。 [本机四组并排成片](../../outputs/adaptive-reference-20261113/fx9-profile-light-20261207/verified/comparison.png)

| 参考条件变化 | 左颊差 | 右颊差 | 左浅背景差 | 右浅背景差 | 左／右颊红减蓝变化 |
| --- | ---: | ---: | ---: | ---: | ---: |
| S-Cinetone，3200 K → 5600 K | 6.78 | 6.21 | 5.98 | 4.36 | −3／−4 |
| S-Log3 显示版，3200 K → 5600 K | 8.64 | 8.24 | 4.38 | 5.91 | +3／+5 |
| 3200 K，S-Cinetone → S-Log3 显示版 | 16.65 | 16.42 | 14.61 | 13.62 | −3／−5 |
| 5600 K，S-Cinetone → S-Log3 显示版 | 2.24 | 2.70 | 4.40 | 3.35 | +3／+4 |

误差列为两份成片在同一目标区域的平均绝对差，单位为 RGB8。红减蓝是两成片的区域差分中位数，正数表示编码数值向暖方向变化。参考上叠加已知暖调后，脸颊方向响应为 −1.4% 至 71.8%，浅背景为 16.6% 至 47.9%，16 个测区均未通过原联合门槛。同图输出逐像素保持。

原图一格一拍，人物表情和位置变化。两人四组的八个面部配准全部未达标，梯度相似度最高 0.258。PDF 内嵌 JPEG 没有 ICC 和独立逐镜头曝光、白平衡设置，测量按常规 sRGB 显示图处理。S-Log3 标签描述作者的相机和显影条件，不能当作可直接解码的原始 Log 信号。来源不进入逐像素训练或正式验收。后续需把相机曲线、曝光和白平衡固定或有文件记录，再用真实换灯前后和真实作者调整验证可用的参考线索。 [原始第 43 页](https://alfonsoparra.com/images/articulos/investigacion/hd/fx9/English-FX9.pdf#page=43) · [源图测区](../../outputs/adaptive-reference-20261113/fx9-profile-light-20261207/regions-verified.png)

## 复现

固定公开 PDF 长度 4,773,166 字节，用桌面运行时的 pypdf 提取第 43 页第二个内嵌对象 `X95.jpg`。直接保存 `PdfReader(pdf).pages[42].images[1].data` 为 `page43-1-X95.jpg`，和原 PDF `English-FX9.pdf` 放入 `$b/fx9-profile-light-20261207`。两个源文件的 SHA-256 在脚本和数值记录中固定。第一次脚本启动先补上既有 pypdf 搜索路径，随后调整研究辅助导入顺序并核对应用模块确实来自指定候选。首次图版读数发现几个脸框贴近发丝，改正源图测区后重跑，19 张参考、成片和图板均与改正前逐字节一致。正式两遍用时 14.64、14.78 秒，19 张图和数值回执逐件一致，另从落盘图独立复算 32 个目标区域误差或投影。 [机器可读读数、版本和哈希](2026-12-07-fx9-profile-light-evidence.json)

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
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_fx9_profile_light.py" $b $course "$b/fx9-profile-light-20261207/replay" --reverse
~~~
