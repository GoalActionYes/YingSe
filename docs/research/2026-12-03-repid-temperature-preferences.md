# 真人色温对照同时出现偏好原版和较暖版的案例

REPID 发布了同一原片的九个色温版本及真人选择。用其中的原始票据核对最小测试档，在正 25 档，19 张照片有 11 张多数票支持原版、7 张支持修改版、1 张打平。两张人物照有超过三分之二的明确票支持较暖版。统一回到基准色会错过这些案例里的偏好。发布对照同时有亮度变化，而且原版始终在左侧，暂不能把这项偏好单独归因于色温。 [事前协议](../../experimental/adaptive-reference-20261113/repid-temperature-protocol.md) · [作者数据固定版本](https://huggingface.co/datasets/vsevolodpl/REPID/tree/62b05892a8b5344fa5fd2d321120a314b071ae97/extreme_styles)

## 哪些原始证据被使用

读取作者固定版本的 `Temperature_full.tsv` 和 `extreme_style_temperature.csv`。按文件中左右图路径确认同一个原片编号和两个版本。原表共 23,525 行，排除 2,150 个无状态空记录及 4,275 个已知答案的检查项。剩下 17,100 条已批准记录，覆盖 19 张原片各 36 对，每对 25 条。FiveK 官方索引把其中 5 张标为人物。这里的 `original` 是发布者的基准显影，正负数是公开文件夹档位，无法直接等同于映色的调色强度、开尔文或色温变化的一项绝对尺度。

作者汇总表的 684 个左右版本键都能对应原始票据。将平局票各分半的简单左侧得分仅与作者表 408 行数值一致，因此后续统一用原始 `LEFT`、`RIGHT` 和 `BOTH` 计数，不从作者的 `mos` 反推票数。统计不使用或输出参与者身份，也未把同一照片的多次评审当成不同原片。实际左右顺序以发布票表为准。 [REPID 数据说明](https://huggingface.co/datasets/vsevolodpl/REPID) · [FiveK 原片索引](https://data.csail.mit.edu/graphics/fivek/)

## 原版与色温版的票况

下面各行对同一档位的 19 张照片计数。修改版强支持指单张至少有 15 票明确选择某个版本，其中至少三分之二投给修改版。每行的原片多数由两版票数直接比较，平局票保留在票况里。

| 档位 | 原版多数 | 修改版多数 | 原片级打平 | 给原版／修改版／平局的票 | 修改版强支持 |
| --- | ---: | ---: | ---: | --- | ---: |
| 正 25 | 11 | 7 | 1 | 254／203／18 | 4 |
| 负 25 | 16 | 3 | 0 | 329／116／30 | 2 |
| 正 50 | 16 | 3 | 0 | 313／144／18 | 2 |
| 负 50 | 18 | 1 | 0 | 377／82／16 | 0 |
| 正 75 | 15 | 4 | 0 | 330／133／12 | 1 |
| 负 75 | 19 | 0 | 0 | 406／55／14 | 0 |
| 正 100 | 16 | 3 | 0 | 350／113／12 | 1 |
| 负 100 | 19 | 0 | 0 | 425／38／12 | 0 |

按每张照片等权，正 25 的修改版在明确票中的平均占比为 44.38%，负 25 为 26.40%。正 25 的四个强支持案例含两张人物照，原片号 1831 的票为原版 8、修改 17、平局 0，4383 为原版 6、修改 17、平局 2。负 25 也有一张人物照达到强支持，票况为原版 7、修改 14、平局 4。原版在 152 个对照中始终在左侧，未取得左右换位证明，不能据此校准普遍的偏好强度。19 张照片也未按拍摄家族完成抽样，因此不用于估计新用户的偏好比例。

## 两组实际成片核对

按每个完整配对 16 MiB 的取件上限，选取一组正 25 强支持的 1831 和一组原版支持更明显的 0804。另两组备选 4383 和 4639 分别需要约 23.16 和 45.57 MiB。1831 与 0804 都在 Adobe 非商业研究名单中。四份原件共 25,567,200 字节，与作者 LFS 哈希一致。源图均为 3072×2048，遵循嵌入 ICC 转入 sRGB 后缩到 640×427。两组各自的几何梯度相似度高于 0.992，横纵各轴的平移绝对值均小于 0.006 像素，可直接比较。 [本机并排图](../../outputs/adaptive-reference-20261113/repid-temperature-source-20261203-a/temperature-sample-comparison.png) · [作者成片目录](https://huggingface.co/datasets/vsevolodpl/REPID/tree/62b05892a8b5344fa5fd2d321120a314b071ae97/extreme_styles/temperature_9)

| 原片号 | 原版／正 25／平局 | 正 25 的 Lab 中位变化 |
| --- | --- | --- |
| 1831 室内人物 | 8／17／0 | L* +7.81，a* +3.25，b* +13.66 |
| 0804 户外人物 | 18／6／1 | L* +8.42，a* +2.09，b* +14.59 |

两个正 25 版本都更黄、也更亮，真人票的主要方向却相反。可保留为两种输出都需要适应目标场景的开发反例。数据没有参考风格配对、局部肤色偏好、白墙评价或有意暖调的作者意图，无法支持“固定色温档位”“始终偏暖”或修改正式自然评价门槛。下一轮筛查候选时继续同时保留有意迁移和真实换灯负例，并把明暗与色度分开计分。

复算样例时，从成片目录的 `original` 和 `temp+25` 子目录取编号 1831 和 0804 的同名 JPEG。用 Pillow 按 EXIF 定向和嵌入 ICC 转 sRGB，以 Lanczos 缩图。把 RGB8 除以 255 后转 OpenCV 浮点灰度和 Lab。对灰度分别计算横、纵 Sobel 梯度，两项拼接后取余弦相似度，并用相位相关估计平移。Lab 变化为正 25 图减原图，在全图分别对三通道取中位数。四张原件的 SHA-256 和精确数值存于本机 `sample-results.json`。

## 复现

两遍统计分别用时 0.50 和 0.41 秒，报告内容完全一致。另从原票独立复算 38 个正负 25 对的三项票况。原表、报告、示例图及媒体留本机。REPID 作者 Plohotnyuk 等的原始标注为 CC BY 4.0，本文做了统计和选例，FiveK 媒体使用其研究许可。 [作者数据许可](https://huggingface.co/datasets/vsevolodpl/REPID/blob/62b05892a8b5344fa5fd2d321120a314b071ae97/LICENSE.md) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$source="$base/repid-temperature-source-20261203-a"
$index="$base/lutbench-fivek-source-20261203-a/index"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/audit_repid_temperature.py "$source/Temperature_full.tsv" "$source/extreme_style_temperature.csv" $index "$source/report-new.json"
~~~

| 文件 | SHA-256 |
| --- | --- |
| 原始选票 | `d35512d4acc2a0d6925f9bec93cb879a2d7ba13bbcaabf11806e158a95b5ed0a` |
| 作者汇总 | `4a23cda57a7bd9f94a7662285fc59cd78fcea9c40415495fd44ff858bf2ec3b7` |
| 两次统计报告 | `ecca776eb263742b58c62dc993d3ad85ca5ac9e42688b1eda9b3096fbca71bf7` |
| 本机两个成片对照报告 | `aff578680bf16a03baec9b943708a5200a9b7958ce17c90d39a3c80303dd2059` |

本轮没有映色软件改动、训练或候选独立验收。课程交付按既定 1.3 版本。
