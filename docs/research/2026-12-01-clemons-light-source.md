# 已追溯五张真人换灯示例，同朝向灯档仍待确认

从 Clemons 和 Straub 的公开档案核对全部 505 张 JPEG 的内嵌预览，将论文图 3 的五张示例逐一定位到同一个归档参与者。图中五个朝向分别标注了五个灯档。目标是找到可在固定朝向比较暖灯和较中性灯光的真人，同时量到脸颊、手和白背景的变化。本轮确认了五张原片的标签，满足这项实验的同朝向配对为 0 组。 [论文图 3、采集方法和光量表](https://www.mdpi.com/2306-5729/4/1/3) · [Mendeley 第 1 版及 CC BY 4.0 许可](https://data.mendeley.com/datasets/t2y7cm69m6/1) · [事前协议](../../experimental/adaptive-reference-20261113/clemons-light-source-protocol.md)

| 论文标出的朝向 | 灯档 | 相机原片编号 | 在该参与者相机序列中的位置 | 与图示的 RGB8 平均差 |
| --- | --- | --- | ---: | ---: |
| 左侧 | 5600 K／100% | `IMG_3210.JPG` | 1 | 3.76 |
| 左前 | 3300 K／100% | `IMG_3216.JPG` | 7 | 6.34 |
| 正面 | 4400 K／25% | `IMG_3222.JPG` | 13 | 4.56 |
| 右前 | 4400 K／60% | `IMG_3228.JPG` | 19 | 4.68 |
| 右侧 | 4400 K／100% | `IMG_3234.JPG` | 25 | 4.99 |

这五张在 RGB 和居中亮度两项匹配中都排第一，离第二名的最小间距分别为 2.89 和 1.80 RGB8。另用中心裁切后的低分辨率灰度相关在 505 张预览中复核，五张仍排第一。序号 1、7、13、19、25 与论文说明的五朝向、每朝向五张相容，剩余的光源设置仍缺可核查的逐文件记录。EGM 复核也确认论文未说明每个朝向内的拍摄顺序。分组目录中有 19 个参与者各 25 张，另有一人 30 张，不能将原片编号连续视为通用灯档规则。 [全部匹配数值和哈希](2026-12-01-clemons-light-source-evidence.json)

优先关注的 3300 K 与 4400 K 两档在作者表中的光量为 545 和 570 lm。论文图里的这两个例子分别左前和右前，无法据此测量同一部位的换灯响应。作者相机也使用自动白平衡和光圈优先，取得配对后仍需核对快门、ISO 与姿态，测量的是实际拍摄条件共同变化下的结果。当前不为其余文件推断灯档，不采用这套档案作为独立验收或现场暖灯与有意暖色的已配对口径。需要逐原片的灯档索引或有明确记录的小组实拍才能执行这种比较。 [作者设备和拍摄方式](https://www.mdpi.com/2306-5729/4/1/3#sec3-data-04-00003) · [现有人像成片与换灯诊断](2026-12-01-portrait-product-comparison.md)

公开 ZIP 的发布长度为 2,000,774,230 字节。本次正式扫描只读取中央目录和 505 段 JPEG 前缀，共 16,600,227 字节，约 101 秒；另读取 3,408,883 字节的论文图。固定 ETag、状态码 206 与逐段长度。第二次用本机预览复算，匹配报告逐字节一致，SHA-256 为 `68efc8231bfa73fec901212de7912fd785d082f8bd0a3bb9694d44b25a5a9a8b`。本机保留 505 张内嵌缩图与完整回执，没有下载完整原片、重跑调色或训练。 [匹配脚本](../../experimental/adaptive-reference-20261113/audit_clemons_light_labels.py)

复现使用已有研究解释器。先新建输出目录，从论文取图 3 保存为 `paper-figure-3.png`。第一次扫描会生成 `previews` 和 `preview-index.json`。第二次读取同一目录，使用 `--offline` 生成复查报告。

~~~powershell
$out = 'outputs/adaptive-reference-20261113/clemons-light-source-replay'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/audit_clemons_light_labels.py "$out/paper-figure-3.png" $out
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/audit_clemons_light_labels.py "$out/paper-figure-3.png" $out --offline
~~~
