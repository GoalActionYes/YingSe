# 已知显示曲线时，原尺寸 PNG 的局部对比度可以恢复

前一轮只交换局部对比度与显示亮度映射的顺序，就复现了浅色和肤色的偏差。本轮从原尺寸 16 位 sRGB PNG 的像素近似恢复显示映射前的亮度关系，在原尺寸上应用相同作者的对比度操作，再重做显示映射。原来的直接处理只有客厅过线，恢复亮度关系后三组全部达到原有测区门槛。 [事前协议](../../experimental/adaptive-reference-20261113/author-contrast-tone-inverse-protocol.md) · [本机实际成片](../../outputs/adaptive-reference-20261113/author-contrast-tone-inverse-20261206-b/compare.png)

| 测区 | 直接处理 PNG 的响应误差 | 校正后的响应误差 | 风格幅度，直接 → 校正 |
| --- | ---: | ---: | ---: |
| 复印室浅色 | 7.7884 RGB8 | 0.1275 RGB8 | 149.1% → 99.7% |
| 复印室近中性色 | 3.2345 RGB8 | 0.1560 RGB8 | 110.9% → 99.7% |
| 人像左颊 | 2.7579 RGB8 | 0.1971 RGB8 | 159.9% → 100.4% |
| 人像右颊 | 1.8252 RGB8 | 0.0868 RGB8 | 98.0% → 100.0% |
| 客厅应改色区 | 2.2139 RGB8 | 0.1755 RGB8 | 82.8% → 100.4% |

关闭编辑时，往返输出的整图误差为 0.063–0.133 RGB8，三组均低于事先规定的 0.5 RGB8。已有过线测区没有跨线退化。亮度恢复的 64 倍场景线性上限在三组照片中未触发。画质测量固定为长边 1024 输出、80% 强度合成，其余门槛维持 3 RGB8 和 75%–125%。

## 校准和信息来源

把已声明的 darktable 5.6.2 默认 sigmoid 用于合成 Rec.2020 色块，获得显示端的三通道映射。拟合前向查表及有界逆表时只读取合成色块。使用固定种子独立生成的色块复核实际往返，排除任一通道超出 1%–99% sRGB 编码范围的样本，保留 2,048 个有效色块。编码误差均值 0.297 RGB8，第 95 百分位 1.007 RGB8，两个指标均通过事前门槛。

反演处理只读取原尺寸 PNG 的 16 位像素，通过浮点 Rec.2020 TIFF 暂存，再渲染局部对比度和已声明的同一显示映射。作者操作字节及显示曲线在本轮都已知。候选渲染完成后，才从离线记录读取目标 RAW 的关／开出片用于合成与评分，同一作者照片也没有用于拟合逆表。原 8 位成片、JPEG、其他显影曲线、裁切过的高光、用户自然评价及视频仍需独立验证。 [上一轮顺序证据](2026-12-06-author-contrast-tone-order.md) · [darktable 的 sigmoid](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/sigmoid/)

对曲线未知的普通素材，往返相近仅表明某个逆表能重新编码输入，无法证明恢复了真实的显示映射前状态。下一轮优先用同画面的多种真实显影导出测试曲线选错时的风险，再验证缺少可信曲线时的退回条件。跨场景仍要独立判断参考图想表达的编辑和影响范围。当前实现保留为开发对照，暂无接入默认软件的依据。

初次校准只抽到 506 个符合 sRGB 取值条件的色块，按协议停止出片。使用同一随机种子扩充抽样后通过校准。正序和反序分别耗时 56.06 和 57.17 秒，逆表、区域数值、输出哈希和对照图一致。另从落盘结果重算 102 项区域读数，4 项工作台回归通过。 [复验回执与测区数据](2026-12-06-author-contrast-tone-inverse-evidence.json)

## 本机复现

沿用原尺寸顺序实验的 Python 环境。额外从本机固定目录加载已有 tifffile wheel，脚本验证 wheel、Rec.2020 配置来源、渲染器和输入成片的文件身份。两遍使用全新输出目录，第二遍添加 `--reverse`。输入、权重、运行组件和成片留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$env:OPENCV_IO_ENABLE_OPENEXR = '1'
$env:PYTHONPATH += ";$b/rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl"
& $py -X utf8 "$r/probe_author_contrast_tone_inverse.py" $b $cli `
  "$b/author-contrast-equalizer-20261205-c" "$b/author-contrast-precision-20261205-b" `
  "$b/darktable-562-module-order-source/iop_order.c" "$b/author-contrast-tone-inverse-repro"
~~~
