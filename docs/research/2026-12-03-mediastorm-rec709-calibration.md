# 官方 Rec.709 转换未能复现发布成片

2026-12-03。直接将 ARRI 官方 LogC4→Gamma 2.4 Rec.709 D65 转换应用于 R025 的公开中间帧，再与发布的同位 R024 中间帧对比。转换后全图平均绝对误差为 **21.61 RGB8**，超过事前上限 3。左墙和远处亮区的色调均有明显差异。独立 FFmpeg 渲染复现该差异。[事前协议](../../experimental/adaptive-reference-20261113/mediastorm-rec709-calibration-protocol.md) · [本机出片对照](../../outputs/adaptive-reference-20261113/mediastorm-rec709-calibration-a/compare.png)

## 实际成片

| 与发布 R024 比较 | 全图 MAE，RGB8 | 四个象限 MAE，左上／右上／左下／右下 | 单像素平均通道误差 ≤5 的占比 |
| --- | ---: | --- | ---: |
| R025 原始编码数值 | 38.43 | 33.40／83.56／13.14／23.60 | 8.79% |
| R025 经 ARRI 标准转换 | 21.61 | 21.21／23.54／22.23／19.47 | 1.48% |
| 标准转换准入上限／下限 | ≤3 | 每象限 ≤5 | ≥90% |

两张公开帧保持 1920×1080，来源与几何沿用 [中间帧准入核验](2026-12-03-mediastorm-graded-frame-alignment.md)。原始码值一行只作数值参照。标准转换输出比发布版的红、绿、蓝通道中位值分别高 40、12、2 个码值，这些数值按对应位置先求差再取中位数。归因范围限固定公开帧与标准转换的组合。发布者的显示变换、数据电平、拍摄及抽帧链仍缺独立证据。[发布抽帧说明](https://huggingface.co/datasets/mediatech-tech/MediaStormBench/blob/234a74607d82869c740eec0021584da5f4963eba/CameraLogBench/README.md) · [ARRI 显示变换定义](https://www.arri.com/en/learn/camera-systems/image-science/color-faq)

这轮到此结束 CameraLogBench 当前两组的创意风格分解。R161→R283 保留为同位的无人场景形态对照。由于标准显示未复现，没有对 R283 计算所谓创意差值。已有的人像与浅色区开发基线继续适用，实际软件未改动。若后续取得发布者技术处理与创意处理的明确记录，才重新评估这一组能否作为已知配方控制。

## 核对与复现

ARRI 官网列出的下载包为 33,031,672 字节，HTTP ETag `70eb7f92cf5e8a2aeeff09285517dbe4`。通过既有范围读取器取中央目录及唯一的 33 点成员，实际传输 345,953 字节。成员为 `ARRI_LogC4_v1-1_LUT_Package/LUTs/ARRI_LogC4-to-Gamma24_Rec709-D65_v1_33.cube`，长 1,185,936 字节，ZIP CRC32 `ff57e7bf`，SHA-256 `ab9618bc72dc3fab3e1d23a0c25ffd9cfb0491ed715448a629e44939cbd3f4b4`。本机将该成员保存为 `standard-display.cube`，媒体、厂商色表与全部成片留在本机。[ARRI 官方下载入口](https://www.arri.com/en/learn/camera-systems/technical-downloads)

两遍 OpenColorIO 渲染各约 1.25 秒，PNG、并排图和数字报告全部一一同哈希。报告 SHA-256 为 `560b66bb29773a2ef08735969db0783be6d5a42602c6ec673282dadfedb82bf0`。另用本机 FFmpeg 的 `lut3d` 四面体插值处理同一原片，单通道结果与 OpenColorIO 最多相差 1 个码值，FFmpeg 对发布成片的整图误差是 21.37 RGB8。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$frames = "$base/mediastorm-graded-frame-p50-20261203-a"
$cube = "$base/mediastorm-rec709-calibration-source-20261203-a/standard-display.cube"
$env:PYTHONPATH = ".tools/tf-convert-env/Lib/site-packages;$base/sparks-aces-ocio-2.5.2/wheel"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_mediastorm_rec709_calibration.py $frames $cube "$base/mediastorm-rec709-calibration-verify"
~~~
