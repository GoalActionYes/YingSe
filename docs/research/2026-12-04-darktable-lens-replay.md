# 使用保存的镜头参数恢复作者人像发布图坐标

同一张人像的两个作者发布版本，用 JPEG 内嵌历史重放时都有坐标偏差。仅关闭镜头校正，两张结果都与原开态逐像素一样。继续核查发现，记录已保存镜头型号、焦距及 1.017168 倍缩放，但把这一组参数标为自动。darktable 在这时会重新取当前环境的默认值，保留校正方法。改为显式使用原有参数后，两个发布版本均恢复同坐标，简化版完整过线，首版整图误差仍略超线。 [事前协议和追加对照](../../experimental/adaptive-reference-20261113/darktable-lens-geometry-protocol.md) · [开发者实现](https://github.com/darktable-org/darktable/blob/release-5.6.2/src/iop/lens.cc#L2988-L3021) · [本机成片](../../outputs/adaptive-reference-20261113/darktable-lens-saved-20261204-a/compare.png)

| 作者发布版本 | 原重放梯度余弦 | 显式使用记录参数后的梯度余弦 | 原重放整图误差 | 显式使用参数后的整图误差 | 完整过线 |
| --- | ---: | ---: | ---: | ---: | --- |
| 首版 | 0.2250 | 0.9879 | 18.04 | 3.08 | 否，整图高于 3 |
| 简化版 | 0.2283 | 0.9885 | 16.78 | 2.51 | 是 |

误差单位为 RGB8 平均绝对差。首版双颊、浅衣袖、暗背景的最高测区误差为 1.61，简化版为 1.81。两张中间列的上下局部纵向位移由约 −5.8 和 +5.0 像素，降到绝对值不超过 0.10 像素。整个过程未对图像拟合配准。只改镜头模块参数块中的 `has_been_set` 一个字节，原相机、镜头、焦距、缩放和色彩处理等参数保持。包内 Lensfun 数据库含指定相机与镜头。 [前序同版结果](2026-12-04-darktable-author-version-replay.md)

用发布简化版减首版作为实际变化，再用两份重放做同样相减。两种变化的整图平均绝对差为 1.54 RGB8，沿实际变化方向的幅度为 98.5%。双颊差为 0.96 和 1.09，浅衣袖为 1.01。这里检验的是两张成片之间的变化是否被保留，首版的整图失败仍计入。保留这对作为已知作者变化的开发参照，下一步可在不同拍摄场景上核验哪些调整能迁移、哪些会改变目标肤色或中性色。该参照仍依赖同源 RAW，普通双图自动分析和发布验收尚未完成。

## 复核与复现

原记录开态来自固定的 5.6.2 流程。关闭和显式指定两个对照，各自按正序和倒序对两张发布图重放。四份数值回执两两逐字节一致，四组输出图和两组图板也各自一致。独立核验八次显影日志和设置文件，复算四个梯度余弦及二十条测区误差。原始文件、运行环境和完整输出留本机。 [数值与输入身份](2026-12-04-darktable-lens-replay-evidence.json)

沿用 [5.6.2 验证的依赖和路径](2026-12-04-darktable-author-version-replay.md#复现与复核)，先复现 `off`，确认它与原开态一致，再用新目录执行 `saved`。交换顺序时加 `--reverse`。

```powershell
$base='W:/outputs/adaptive-reference-20261113'
$driver='W:/experimental/adaptive-reference-20261113/probe_darktable_lens_geometry.py'
$cli="$base/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& W:/.tools/adaptive-env/Scripts/python.exe $driver $base $cli "$base/darktable-lens-off-repro" --arm off
& W:/.tools/adaptive-env/Scripts/python.exe $driver $base $cli "$base/darktable-lens-saved-repro" --arm saved
```
