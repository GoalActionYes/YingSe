# 同款外观在两档显影下的人像和白墙对照

2026-12-04。日光和暖光两套 FL2 的颜色变化互换后，Gros 暖灯人像右脸颊误差为 25.32 RGB8，MIT 两次实拍的白墙最大为 1.12 RGB8。两组没有同时超过事前的 3 RGB8 门槛。正常输入一张参考时，稳定版 1.3、13 号和固定减半均为 0／8 完整通过。 [事前方案](../../experimental/adaptive-reference-20261113/sony-profile-capture-cross-protocol.md) · [数值摘要](2026-12-04-sony-profile-capture-cross-evidence.json)

## 两种失败发生在不同地方

上一轮使用同一个数字暖调跨实拍灯档，留下一个问题。同一款外观可能本来就需要随拍摄条件采用不同的颜色参数，即使准确识别了外观名称，直接搬用参考那一档也会出错。本轮取 Sony Look Bridge 的 ST 和 FL2 各两个公开 DxO CUBE。每档的调色变化由 FL2 减该档 ST 得到。对同一张目标，固定正确档 ST 底图，分别叠加正确档和另一档的调色变化，两者都用 80%。这样比较把 ST 基线的改变和需迁移的风格变化分开。 [作者对暖光和日光参数的说明](https://github.com/751K/sony-look-bridge/blob/02cec23dd48efeb5f9c7a951fd8aca90331dd423/docs/photo.md#日光版暖光版与自动版) · [上一轮实拍换灯](2026-12-03-target-lamp-crossed-look.md)

| 目标及测区 | 错用外观档位，RGB8 平均绝对误差 |
| --- | ---: |
| Gros 冷灯，右脸颊 | 8.24 |
| Gros 暖灯，右脸颊 | 25.32 |
| Gros 暖灯，两块白幕最大 | 0.77 |
| MIT 目标第一档，两面墙最大 | 0.62 |
| MIT 目标第二档，两面墙最大 | 1.12 |

普通双图实验独立运行两版软件。Gros 暖灯目标配同档参考时，从参考 ST 换到 FL2，13 号右脸颊只传出了所需变化的 1.1%，固定减半为 0.5%。MIT 第二档目标配第一档参考时，完全未开 FL2 的参考使 13 号右墙偏离 20.70 RGB8。固定减半降到 10.58，打开 FL2 后，右墙的风格增量只剩 32.3%。因此，给整体调色加一个档位选择无法单凭这里的结果解释白墙偏色，降低强度也会继续损失本来需要的风格。 [本机人像成片](../../outputs/adaptive-reference-20261113/sony-cross-b/gros.png) · [本机室内成片](../../outputs/adaptive-reference-20261113/sony-cross-b/mit.png)

Gros 的实拍暖灯很强。数字标准成片用来检验开关与档位，不代表自然肤色标准。公开的表按照 ProPhoto γ1.8 应用，当前输入来自已显影的其他相机图像，没有 Sony 原配 RAW 底座。MIT 两档来自灯位变化，日光和暖光是试验指定的表，不能用于判断实拍色温。四张参考、四张目标、测区及已有许可沿用原来的两组实拍，不计入正式独立评估。 [原件与区域说明](2026-12-03-target-lamp-crossed-look.md)

按原决策保留这组人像强光回归，暂不采用固定的全图档位选择，也不据此启动训练。更有价值的下一项证据是同一真实调色流程中的较温和人像，以及白墙在原生显影前后对应的变化。它能核对这次强光下的肤色现象能否推广，也能继续区分光照本身与编辑意图。

## 复现

从固定提交的 [profiles/dxo](https://github.com/751K/sony-look-bridge/tree/02cec23dd48efeb5f9c7a951fd8aca90331dd423/profiles/dxo) 取四份表，去掉文件名的 SonyA7M5 Look 前缀，放进本机表目录。脚本逐份校验 Git blob、SHA-256、尺寸和数值范围。使用项目已有 1.3、13 号、模型和研究 Python。表和全部 PNG 留在本机。

两遍以相反顺序运行，用时 121.06 秒和 120.19 秒，108 张固定路径 PNG 逐字节一致。软件任务目录的随机编号不同，按内容哈希集合另核对。独立从两遍成片复算 760 项区域指标并核对同图控制。另用 262 个 RGB 测点核对恒等表回转，在四张表上独立复算 24 个插值点。既有工作台与渲染测试共 8 项通过。这些时间对应本次静态图测试，不用于估计完整视频速度。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$root = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$py = './.tools/adaptive-env/Scripts/python.exe'
$tables = "$base/sony-profile-capture-cross-tables"
$first = "$base/sony-cross-replay-a"
$second = "$base/sony-cross-replay-b"
& $py "$root/probe_sony_profile_capture_cross.py" $base $tables $first
& $py "$root/probe_sony_profile_capture_cross.py" $base $tables $second --reverse
& $py "$root/verify_sony_profile_capture_cross.py" $first $second
~~~

验证命令可加 --evidence 并指定新路径，以写出同格式的数值摘要。
