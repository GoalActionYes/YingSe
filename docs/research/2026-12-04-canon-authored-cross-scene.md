# 外部双图模型在真实作者成片上的表现

CanonCGT 最终 SSL 在四个开发方向中保住一个未编辑目标，四个有意编辑方向全部未通过。同一方向的参考前后重放四组通过。外部模型在室外人像上改善了脸部，同时加重了浅色区域的错误，当前停止将它作为整套替代方案。此次复用公开权重执行推理，没有训练。 [预先固定的比较协议](../../experimental/adaptive-reference-20261113/canon-authored-cross-scene-protocol.md) · [此前的 PST50 结果](2026-11-13-hist2style.md) · [外部作者仓库](https://github.com/Jinwon-Ko/CanonCGT)

| 输出 | 未编辑参考通过 | 有意调色参考通过 | 同方向两项均通过 |
| --- | ---: | ---: | ---: |
| 映色 13 号 80% | 0／4 | 0／4 | 0／4 |
| 13 号效果减半 | 1／4 | 0／4 | 0／4 |
| CanonCGT 80% | 1／4 | 0／4 | 0／4 |
| 已知参考编辑前后，离线重放 80% | 4／4 | 4／4 | 4／4 |

- Gold 200 室内浅墙用未编辑参考时，13 号与 CanonCGT 的误差分别为 6.08 和 22.37 RGB8。用编辑后参考时分别为 18.08 和 25.39，离线重放为 1.61。对照图可见 CanonCGT 的墙面偏黄。
- Gold 200 室外右脸颊用编辑后参考时，误差从 25.10 降至 17.34 RGB8，浅色材质误差却从 10.75 增至 20.26。判定是否采用时应保留这两条变化。
- REPID 1831 用未编辑参考时，CanonCGT 将脸部误差从 11.74 降至 2.48 RGB8。有意调色时虽然响应到 88%，脸部误差仍为 9.15。风格变化较强依然可能改错颜色。

这个比较定位了优先要补的反馈。在用户开始挑两版成片以前，先让懂调色的人看参考的前后变化和目标原图，指出「要迁移哪一处变化」「目标哪一处要保留」。例如，先确定室内例想保留墙面的底色，还是想让墙随作者画风整体变暗。然后再检查模型有没有执行这项意图。若看图者对同一参考的意图有分歧，应保留原话和位置，用于验证输入是否需要补充提示。该反馈用于开发选型，最终验收仍需独立照片和真人评审。参考了 Agency Agents 的 UX Researcher，把反馈记录细化为实际任务、画面位置与原话，便于查明意见对应哪项决定。 [UX Researcher](https://github.com/msitarzewski/agency-agents/blob/main/design/design-ux-researcher.md)

给同学做一次约 5 分钟的现场复核时，先打开图板前两行。从左到右是参考、13 号、外部模型、已知编辑重放和作者目标。先请同学看左边参考的变化并说明他的预期，再看成片，记录「哪处保得好、哪处改错、哪处变化漏掉」。图板标有算法名称，适合讨论问题。要收集盲评时可用课程文档里的匿名比较页。当前没有收集这组反馈。 [本机成片](../../outputs/adaptive-reference-20261113/canon-authored-cross-scene-20261204-a/compare.png) · [课程用匿名比较](../../outputs/adaptive-reference-20261113/portrait-product-comparison-a/compare.html)

## 复现

复用 `canonical_final.py` 检查作者源码提交、权重校验和、参数完整性并运行本机 CUDA 推理。四个方向各使用一个参考原片和一个编辑后参考，分别调用预测。目标编辑真值与区域标注只参与离线评分。两遍 33 张 PNG 和数值报告逐字节相同，另核对报告中的出片哈希和全部通过标志。测试范围为已用开发素材，本轮没有产品接入或视频评估。素材、完整出片与权重留存本机。 [数值与校验记录](2026-12-04-canon-authored-cross-scene-evidence.json)

```powershell
$base='outputs/adaptive-reference-20261113'
$root='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
& .tools/adaptive-env/Scripts/python.exe "$root/probe_canon_authored_cross_scene.py" "$base" "$base/canon-authored-cross-scene-repeat"
```
