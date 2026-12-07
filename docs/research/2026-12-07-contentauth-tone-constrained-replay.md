# 用已知明暗编辑重放时，两张人像明显少染色

同一个公开 Lightroom 湖景参考，分别用完整前图和来源小预览估计明暗。把拟合限制为一条明暗曲线后，两套出片在两张目标人像的脸部差异均降至 1 RGB8 以下，浅色测区也达标。脸部仍有明确压暗，归一化线性色度的变化明显小于旧三通道拟合。该结果通过事前的一致性门槛，可进入同款操作跨照片验证。 [事前协议](../../experimental/adaptive-reference-20261113/contentauth-tone-constrained-replay-protocol.md) · [实际成片并排图](../../outputs/adaptive-reference-20261113/contentauth-tone-replay-20261207-a/compare.png)

## 对照和结果

素材沿用已有的 Lightroom 湖景原图、最终 JPEG、256 × 192 前图预览和两张实际目标人像。编辑记录涉及曝光、对比度、阴影、高光、白色和黑色。参考图对分别对齐，沿用原来的棋盘留出和 80% 强度。旧方案分别拟合三个 RGB 通道。本轮每个像素的三个线性通道使用同一个倍数来匹配目标亮度，超色域时限制倍数。签发者仍未获官方清单信任。这份记录只作为离线编辑证据。 [旧拟合、原件与签名实测](2026-12-05-contentauth-real-edit.md) · [原件发布](https://github.com/contentauth/example-assets/tree/c37f93e115289ac1ef00f899a860e6e08ab9886f/images)

| 目标及测区 | 旧拟合两份成片的差 | 明暗约束两份成片的差 |
| --- | ---: | ---: |
| Gros 脸部 | 11.20 | 0.75 |
| Gros 亮近中性色 | 1.02 | 0.53 |
| Linus 脸部 | 4.64 | 0.69 |
| Linus 亮近中性色 | 1.26 | 0.77 |

表内单位为 RGB8。相对原片，Gros 脸部亮度中位数降低 12.42／13.13 RGB8，Linus 降低 10.57／11.57 RGB8，分别对应完整前图和小预览。在参考留出格内，两种输入的亮度误差为 0.75／1.38 RGB8，保留的有效明暗幅度为 99.9%／97.8%。先用同曝光的已知线性亮度改动作正控，误差 0.029 RGB8，幅度 100.0%，同图逐像素保持。两张真实人像均无新增通道端点。 [数值与复验回执](2026-12-07-contentauth-tone-constrained-replay-evidence.json)

参考湖景的 RGB 留出误差为 5.31／5.97 RGB8，因此一维曲线只重放了明暗成分。真实目标尚无作者同款成片，现有改善是完整前图与小预览更一致、脸部附加色度变化更少。此前的真人原生显影证据也表明，编辑器的曝光和反差调整可同时改变颜色。后续先用同一原生编辑器在两份不同照片上执行同一明暗操作，确认这一约束传达的目标效果，再判断普通单张参考是否有足够线索选用它。课程版和独立画质验收保持原状态。 [真实作者的曝光和 filmic 对照](2026-12-01-portrait-author-tonal-edits.md)

## 复现

两次处理从载入已冻结图像到写入回执，约 12–14 秒。七份 PNG 和完整数值回执逐字节一致，从落盘图和同一既有测区独立复算 36 项 RGB8 差值及亮度。复用原 C2PA 辅助库、分区模型和已登记的本机素材。无训练或新依赖。

沿用[真实 Lightroom 样本的研究环境](2026-12-05-contentauth-real-edit.md#复现)。输出目录应为新目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$p = "$r/probe_contentauth_tone_constrained_replay.py"
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $p $b "$b/contentauth-tone-repro-$stamp-a"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $p $b "$b/contentauth-tone-repro-$stamp-b" --reverse
~~~
