# INRetouch 附录补到一个人像场景，跨人物同款配对仍缺

取得并校验 INRetouch v4 的图 8、附录图 C 与 F，合计 **6,191,441 字节**。附录图 F 给出一张室内人像的原图和 Lightroom 预设实际成片，配对参考来自拱廊。同图另有一张人物照片作街景的参考，两行并未提供同一款预设在两张人物照片上的前后图。室内人像的目标前后格位也未达到原配准条件，因此保留为可查看的开发材料。本轮有 **0 组可用的跨人物同款配对**。[事前协议](../../experimental/adaptive-reference-20261113/inretouch-portrait-figure-intake-protocol.md) · [本机格位对照](../../outputs/adaptive-reference-20261113/inretouch-portrait-figure-audit-a/development-comparison.png) · [数值与源文件哈希](2026-12-03-inretouch-portrait-figure-intake-evidence.json)

## 已确认的来源范围

| 原始图件 | 图里实际有什么 | 对本项目的用处 |
| --- | --- | --- |
| 图 8，852 × 312 | 两组参考前后使用拼缝，两个目标是风景和花。 | 核对作者对不同场景预设表现的说明。拼接参考不能作完整前后图。 |
| 图 C，744 × 504 | 四组拼缝参考与非人像目标。两组在参考侧出现模特假人，相同背景重复。 | 不将假人当作肤色，也不将非人像的多款结果计作新增人像。 |
| 图 F，1632 × 1237 | 九行目标原图与 GT 参考，另有不同模型的成片。第 5 行是室内人像目标，第 8 行是人物参考与街景目标。 | 可查两个方向为什么都无法构成同款跨人物。只读取 Before、After、Input、GT 四列。 |

发布说明解释了同一预设在不同 RAW 显影和照明下可能得到不同视觉结果。其基准通过未编辑颜色分布挑选参考，以降低这样的差异。证据采用论文标记的预设前后与 GT 关系，没有外推为真实人工逐幅选色。三图采用 arXiv v4 的 CC BY-NC-SA 4.0，数据部分沿用 FiveK 非商业研究许可与原署名。研究照片、拼图、裁片和完整对照仅留本机。[论文与照片来源说明](https://arxiv.org/html/2412.03848v4#S7) · [附录 F](https://arxiv.org/html/2412.03848v4#S12) · [FiveK 许可](https://data.csail.mit.edu/graphics/fivek/legal/LicenseAdobeMIT.txt)

## 可保留的格位和失败项

按事前坐标取 F 的第 3、5、8 行各四格。玫瑰和室内人像前都出现拱廊参考。两行拱廊的前片和后片在原定格位的像素误差分别为 4.70、5.21 RGB8，不能当作字节相同或当作两个拍摄来源。它们的来源 ID 没有从图件中取得。第 8 行的人物与第 5 行的室内人像也没有同款标签。未得到照片原件、同摄者拍摄组或可留出两个人像来源。

| F 图关系 | 参考梯度余弦 / 最大位移 | 目标梯度余弦 / 最大位移 | 两侧均允许逐像素比较 |
| --- | ---: | ---: | --- |
| 拱廊 → 玫瑰 | 0.964 / 0.754 px | 0.935 / 0.947 px | 是，非人像 |
| 拱廊 → 室内人像 | 0.980 / 0.298 px | 0.890 / 1.116 px | 否 |
| 人物 → 街景 | 0.972 / 0.886 px | 0.879 / 1.057 px | 否 |

室内人像裁片为 172 × 108，登记近侧脸颊 110 像素、近中性色代理 136 像素，其中浅色代理 70 像素。发布文件经过拼版，轻微移动、缩放和预设本身都可能影响梯度。没有在看过评分后平移、重挑区域或放宽 0.90 和 1 px 的条件。F 只留在开发素材目录，按原协议没有进入新版出片或训练。要支持人像算法阶段，还需不同人物使用有共同依据的编辑前后组，最好提供原发布 JPEG 而非拼图。作者附录的有效非人像片段可单独用作风格与结构回归。

补查了 CanonCGT 的固定代码树。其 8 组示例每组有输入、参考及模型输出，未在示例目录找到明确的同款成片真值。论文有同款监督训练的制作方法，代码发布的预设链接和模型输出不提供成对真值。CanonCGT 已有项目内外部基准记录，不重复筛查。[固定示例目录](https://github.com/Jinwon-Ko/CanonCGT/tree/229a7d3ec24af19ea5d97bb136f0317762bb9261/samples) · [既有软件对照](2026-11-13-cross-scene-countertest.md)

## 复现

完整 PNG 保存在本机 `inretouch-portrait-figure-source-checked`。前两图按发布地址获取，第三图的大文件请求多次超时后，保留已收到的连续前缀，再请求七个连续字节区间。逐段核对 HTTP Range 响应，重组后核对长度、PNG 校验和类型。用正、反两种行顺序运行两遍，十二个裁片及对照图的哈希一致，结果 JSON 完全一致。另从三张源图独立核对来源哈希和全部裁片坐标。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/audit_inretouch_portrait_figures.py'
& $python $script "$base/inretouch-portrait-figure-source-checked" "$base/inretouch-portrait-figure-audit-new"
~~~
