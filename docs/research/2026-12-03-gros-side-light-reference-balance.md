# 校正参考半脸的明暗差，仍未保住跨人物 Film B 风格

2026-12-03。将刚取得的六张 Gros 左右侧灯原片和各自的 Film B 版放进正常工作台。比较稳定版 1.3、13 号、13 号统一减半，以及用单张参考自动平衡脸部左右明暗后送入同一 13 号的候选。三个方向固定为 01←02、02←03、03←01。正常导出使用 80% 参考强度，手动项默认。候选只接收目标及当前参考。目标 Film B 预期和测区在导出后读取。[事前协议](../../experimental/adaptive-reference-20261113/gros-side-light-reference-balance-protocol.md) · [实拍侧灯档案与原资格限制](2026-12-03-gros-opposite-side-light.md)

## 从输入变化到成片

在分割能给出左右两侧足够样本时，按一个横向亮度斜率校正参考面部。统一 RGB 倍率在量化前保持像素的线性色彩比例。合成梯度的左右亮度对数比由 −0.377 降到 −0.0065，实际无人室内图和合成无脸控制逐像素保持。

12 张参考状态中，4 张发生实际校正。它们都是两位参考人物在角度 2 的开／关状态。角度 6 全部回退，另一位参考在两个角度都回退。8 个回退状态的共同原因是明暗两侧可用像素不足。有变化的四张在固定的自动取样上都缩小左右差，例如 03 角度 2 无预设由 −1.536 降到 −0.354。取样数据只提供该片上的变化，不能证明已恢复凹凸表面、真实亮度或实际灯位。

| 比较对象 | 完整方向 | 02←03 右颊换灯差，Film B 关闭／开启 |
| --- | ---: | ---: |
| 稳定版 1.3 | 0／3 | 3.19／0.12 |
| 13 号 | 0／3 | 4.68／4.37 |
| 13 号统一减半 | 0／3 | 2.35／2.16 |
| 参考脸部明暗平衡 | 0／3 | 6.06／4.54 |

单位为 RGB8 MAE。完整判断同时检查参考换灯时的出片稳定、关态对原图的额外偏差、开态绝对误差及 Film B 开关响应。右颊反例中，校正只改变了一个灯位，关态换灯差反而增加。01←02 的整图 Film B 响应在可校正灯位亦由 58.2% 降为 55.3%，低于 75% 下限。三个方向的候选都缺另一灯位的有效校正。固定参考前处理收尾，实际成片保留供比较。[本机 02←03 成片](../../outputs/adaptive-reference-20261113/gros-side-light-reference-balance-a/comparisons/02-from-03.png)

## 复核范围

EGM 核对了实际工作台调用和目标预期的读取顺序，并指出整体 RGB 投影本身不足以证明暖冷颜色方向。追加独立诊断，计算 Film B 引起的逐像素 `R−B` 变化沿预期方向的投影。按 3 个方向、5 个区域及 2 个灯位分开计数，30 项中 1.3 有 10 项、13 号有 4 项、减半有 5 项、候选有 4 项反向。追加读数不改变已锁定通过规则，四种方法的结论仍为全部未达。正常同图导出六项逐像素保持，这些检查直接走原工作台的同图入口，尚未验证产品在同图参考上启用这项预处理。分区范围和强侧光在同一人物档案内，照片及其变体不能作为独立产品验收。

两遍分别为 110.4 和 110.7 秒。每遍 36 张跨图实际 PNG、6 张同图实际 PNG、24 张准备参考、3 张对照及 2 份报告，71 件非运行时文件逐一同哈希。独立复算 3 套实际导出在 90 项区域灯档上的数值。再从各遍原 13 成片和目标独立补存 12 张减半成片，两遍补存文件与暖冷诊断一致。主报告 SHA-256 为 `7287e52b6c5e7813725a76ada43e38ccc31f01d463e2a314622687a0563afef5`，派生诊断为 `3b0dd62aa6a97ca2021b1286536609e82dd8b1e53eb9f0e4d55d4d29ada9334e`。没有修改默认软件、下载新资产或安排训练。拍摄素材和生成图保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$a = "$base/gros-side-light-reference-balance-check-a"
$b = "$base/gros-side-light-reference-balance-check-b"
$dir = 'experimental/adaptive-reference-20261113'
& ./.tools/adaptive-env/Scripts/python.exe "$dir/probe_gros_side_light_reference_balance.py" $base $a
& ./.tools/adaptive-env/Scripts/python.exe "$dir/probe_gros_side_light_reference_balance.py" $base $b
& ./.tools/adaptive-env/Scripts/python.exe "$dir/verify_gros_side_light_reference_balance.py" $base $a $b "$base/gros-side-light-balance-derived-check"
~~~
