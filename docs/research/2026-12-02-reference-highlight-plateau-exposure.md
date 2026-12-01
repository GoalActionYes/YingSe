# 剪白痕迹只在一组有足够高光的参考中读对了压暗

预检从参考图读取一小片没有细节的高光落在什么亮度。已有大面积剪白的 Clemons 10 组，两档数字压暗在原解码与 JPEG 转存条件下各读对 5／5。其余两个开发组和真实作者压暗都没有读数。现有条件下覆盖不足，结束这条固定估计。[事前协议、取样和门槛](../../experimental/adaptive-reference-20261113/reference-highlight-plateau-exposure-protocol.md) · [上一阶段的已知曝光控制](2026-12-02-paired-style-axis-control.md)

## 为什么只有一组能读出来

如果参考原片已有一片亮部被剪成 255，后续统一降低曝光会把这一片相同的像素推到 255 以下。预检读参考图里高亮、接近中性、纹理很少且紧邻较暗图块的区域。若原亮度低于白点，相同读数也可能来自普通浅色表面或相机自身的色调处理，无法单独反推出后期曝光量。

| 开发组 | 未编辑图中有剪白块且紧邻较暗块 | 数字压暗 −.14 准确 | 数字压暗 −.24 准确 |
| --- | ---: | ---: | ---: |
| Clemons 09 | 0／5 | 0／5 | 0／5 |
| Clemons 10 | 5／5 | 5／5 | 5／5 |
| Gros | 0／6 | 0／6 | 0／6 |

原解码与 JPEG 92／4:4:4 转存后的准确计数一致。Clemons 10 组对应两档读数为 −0.138 和 −0.244，自然对数增益。原片各有 9–27 个满足邻接条件的剪白块。Clemons 09 组三张虽有少量完全白像素，在这套选块规则下均未形成符合条件的相邻区域。将合成亮平台相对 JPEG 网格移动 3 像素，支持块数从 124 降至 119，读数仍为 −0.138。这里测的是一种固定编码，其他压缩和缩放条件仍无结论。

## 实拍曝光和作者压暗的边界

DAST 五组用数字压暗成功匹配实际轻欠曝档 `ue1` 的中位绿色亮度。数字增益为 −1.038 至 −0.872，均超出该读数约 −0.493 至 −0.018 的范围，五个匹配对没有一个进入判别计分。30 张原相机输出均没有误报，但不能据此说已区分真实曝光与后期压暗。补查同一五组中不同曝光标签的 50 对相机输出，排除同档重复拍摄，匹配增益也没有落入 −.36 至 −.06。这批样例可以验证较大采集差，仍缺与当前轻度压暗相近的相机对照。[DAST 原档案核验](2026-11-19-dast-exposure-intake.md)

Mairi 的两个已登记暖调显影均缺测。另一真实作者的曝光和 filmic 联合编辑也在两种编码下缺测。Clemons 和 Gros 的全部未编辑、已有暖编对照没有误报，只有 Clemons 10 的已知数字压暗有足够实际覆盖。缺测不能当作判断参考无须曝光。下一步优先找能核验较小实拍曝光变化和作者编辑开关的开发对照，供其他曝光线索做同亮度验证。改变当前平台范围尚无证据能为没有空间剪白结构的照片补足信息。[真实作者的曝光和 filmic 对照](2026-12-01-portrait-author-tonal-edits.md) · [计数及读数摘要](2026-12-02-reference-highlight-plateau-exposure-evidence.json)

## 复现

首次报告序列化收到 NumPy 布尔值，统一转为原生数值后重跑。两遍 CPU 耗时约 7.36 和 7.27 秒，结果逐字节一致。独立复算耗时约 7.43 秒，从归档重新读取 194 个实际图片与编码观测。EGM 复核后，匹配先在可读增益范围内完成并锁定，两种编码使用同一配对，空间剪白结构单独登记。未进入调色候选、训练或最终评估。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$base = 'outputs/adaptive-reference-20261113'
$a = "$base/reference-highlight-plateau-replay-a"
$b = "$base/reference-highlight-plateau-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_highlight_plateau_exposure.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_highlight_plateau_exposure.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_reference_highlight_plateau_exposure.py $base $a $b
~~~
