# 结构检查放行的配方，仍会让人像和浅色区偏色

用独立外部工具 Grade Images 的标准档搜索，对比映色 13 号处理同样的四组真实作者样片。新比较关注配方选择时的结构和裁切检查能否提前发现偏色。外部工具在 Gold 200 两组未编辑参考下改善明显，四组有意编辑均未过线。 [事前协议](../../experimental/adaptive-reference-20261113/grade-images-safety-search-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/grade-images-safety-search-20261205-a/compare.png)

| 目标 | 未编辑参考，浅色区误差 13 号 → 外部工具 | 有意调色，脸部误差 13 号 → 外部工具 | 有意调色，浅色区误差 13 号 → 外部工具 |
| --- | ---: | ---: | ---: |
| Gold 200 室内 | 6.08 → 1.04 | 15.80 → 16.96 | 18.08 → 8.81 |
| Gold 200 室外 | 4.83 → 1.32 | 25.10 → 18.57 | 10.75 → 9.21 |
| REPID 0804 | 9.17 → 11.22 | 8.90 → 7.23 | 7.36 → 9.38 |
| REPID 1831 | 12.90 → 8.42 | 8.54 → 9.70 | 7.40 → 9.07 |

单位 RGB8 MAE，开发门槛为 3。Gold 200 表中的脸部读数取原方案登记的右脸颊，整组评分保留两侧。两个 Gold 200 的未编辑参考完整通过，REPID 两组未编辑参考失败。四组作者调色的脸部幅度分别为 32.4%、40.9%、74.1%、47.2%，均低于原 75% 下限。同图基准中，两张 Gold 200 逐像素保持，两张 REPID 分别有 308 和 2,320 个像素发生变化。旧对照中，给出参考前后图的离线重放对这四组均过线。 [本轮证据](2026-12-05-grade-images-safety-search-evidence.json) · [之前的处理对照](2026-12-04-canon-authored-cross-scene.md)

工具原生标准搜索在三档配方中按接近参考统计的程度选择，同时检查强边缘方向、裁切、近黑和极端饱和。24 个跨场景配方全通过这些检查。把已保存的全部原尺寸候选复读后，用作者标准离线打分。有意编辑的 12 个候选全未通过，调整这三档的排序无法救回此次结果。保留 Gold 200 两个未编辑方向作为可复用的保色对照。边缘和裁切信息仍可用于发现相应问题，无法判定这组作者意图是否正确迁移。 [上游选择实现](https://github.com/liwushu128-debug/grade-images/blob/02c857d4c6b25872c7a9d49f26683faecd8735ea/skills/grade-images/scripts/search_match.py)

## 核验与复现

来源为 Apache 2.0 的上游固定版本。只取 198,656 字节的源码、配方、许可和依赖文本，逐件核验 Git blob。本机复用现有环境，未安装技能、依赖或模型。正反序运行约 48 秒和 46 秒。25 张 PNG 逐字节一致，另 60 张来自上游渲染的 PNG 仅 ICC 配置生成时间不同，像素逐一相同。另复算选中成片的 40 个区域和 24 个已保存配方。既有评分相关测试四项通过。媒体、配方完整回执与上游源码留本机。

退出用该三档搜索替换映色默认调色的路线。没有新增产品依赖，原独立评估和视频验收尚未开始。锁定的上游文件列表见数值回执。复用[前次人像对照环境](2026-12-04-canon-authored-cross-scene.md#复现)，使用新输出目录。

```powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$tool = "$b/grade-images-upstream-20261205"
$a = "$b/grade-images-safety-search-repro-a"
$c = "$b/grade-images-safety-search-repro-b"
& $py "$r/probe_grade_images_safety_search.py" $b $tool $a
& $py "$r/probe_grade_images_safety_search.py" $b $tool $c --reverse
& $py "$r/verify_grade_images_safety_search.py" $b $a $c "$a/evidence.json"
```
