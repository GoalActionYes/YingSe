# 同一轻暖调在五个实拍状态下仍会传得忽强忽弱

取 Clemons 档案两组正面站姿，各保留相机序号连续的五张照片。给每张参考应用同一轻暖调，再分别用原片和编辑版给两张不同人像调色。1.3 和 13 号各通过同一正常工作台路径导出 40 张成片，强度 80%，手动项默认。比较的是实际可复现的后期操作如何随实拍状态变化。 [事前协议](../../experimental/adaptive-reference-20261113/clemons-frontal-warmth-protocol.md) · [照片来源、许可以及原标签](2026-12-01-clemons-light-source.md)

09 的 `IMG_3222.JPG` 可由论文确认灯档，其他九张仍按相机序号记作实拍状态。两组均为 f/4 和自动白平衡，实际 ISO 分别为 100–125 和 125–250。拍摄状态的比较包含现场灯、曝光、相机处理和小幅姿态差。十张原 JPEG 共 39,798,759 字节，ZIP 范围读取共 39,392,802 字节。校验 CRC 和原内嵌预览后，按统一方向和颜色解码缩至 683×1024 作为参考输入。两张目标使用既有原尺寸 PNG，工作台均按目标尺寸导出。

## 同样的暖调，肤色反应不同

暖调取自 Mairi 编辑前后图已固定的通道增益。这里只把它用作可重复的数值操作。给新参考加暖后，整体红减蓝中位数增加约 7–10 RGB8，亮度中位数下降不到 1 RGB8。直接把同一增益施加到目标和 80% 强度合成，作为固定的离线色度预期。 [增益的出处和拟合误差](2026-12-01-portrait-white-balance-choice.md)

| 目标／参考拍摄组 | 1.3 暖调响应通过 | 13 号暖调响应通过 |
| --- | ---: | ---: |
| Gros／09 | 18／20 | 2／20 |
| Gros／10 | 11／20 | 5／20 |
| Linus／09 | 5／5 | 3／5 |
| Linus／10 | 3／5 | 2／5 |
| 合计 | 37／50 | 12／50 |

通过须同时满足预期色度投影 75%–125%、响应误差不超过 3 RGB8。Gros 右颊用 09 组参考时，13 号暖调幅度从 41.2% 到 131.5%，同一后期操作既可能偏弱也可能过强。以每个对应关态出片为新的起点，重新算同一增益的期望后，幅度仍有 33.2%–103.3%。同区在五状态的开关差之间最高相差 2.07 RGB8，覆盖 100%。对曝光比例不敏感的线性归一红蓝读数也有一张向冷偏，数字投影本身没有反向。该检查说明原目标与成片明暗不同并不足以解释暖调大幅波动。 [Gros／09 真实成片](../../outputs/adaptive-reference-20261113/clemons-frontal-warmth-a/gros-09-comparison.png)

## 白幕较稳，皮肤仍会受实拍状态影响

只换未编辑参考的实拍状态，13 号使 Gros 两个参考组的右白幕最坏色度差分别从 12.96 降到 5.91 RGB8、从 8.52 降到 4.94。09 组右颊的最坏色差则从 10.66 升到 14.52。保留全部五个状态时，两版在四个目标和参考组组合里都没有通过暖调与实拍稳定性的联合要求。10 组的稳定版白幕共同有效像素覆盖率有两处不足 50%，补充判读记为缺测。 [Gros／10 真实成片](../../outputs/adaptive-reference-20261113/clemons-frontal-warmth-a/gros-10-comparison.png)

这组资料补上了同姿势、同一编辑跨多个真实拍摄状态的开发对照。接下来如果给 13 号调整暖色，统一加量会把已经过强的状态推得更远。新方案需要用全部状态同时验证肤色的有意改色与无意偏色，并保留白幕已有的改善。真实作者照片、旧联合门槛与独立验收仍各自使用。该材料属于开发阶段。

## 核验与复现

两遍进程从启动到退出分别约 364.74 秒、224.96 秒，含解释器和依赖加载。排除工作台临时缓存后，110 份产物逐字节一致，包含 80 张原尺寸工作台成片与 4 张逐像素同图保持。独立复算 200 项实拍状态间比较和 100 项暖调状态评分，核对补充的共同有效区域、关态重放与线性色度。4 项既有工作台测试通过。本轮验证的是现有两版在新开发对照上的响应，完整画质升级、独立图片评估、真人评价与视频仍待完成。 [数值和文件身份](2026-12-01-clemons-frontal-warmth-evidence.json)

使用已经校验的 `clemons-light-source-v1` 和原有工作台环境。首次运行读十张原始 JPEG，后续复跑读同一批本机入库文件。图像、完整回执和成片保留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$source = "$base/clemons-frontal-source-replay"
$a = "$base/clemons-frontal-workbench-replay-a"
$b = "$base/clemons-frontal-workbench-replay-b"
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_clemons_frontal_warmth.py fetch "$base/clemons-light-source-v1" $source
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_clemons_frontal_warmth.py run $base $source $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_clemons_frontal_warmth.py run $base $source $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_clemons_frontal_warmth.py $base $source $a $b "$base/clemons-frontal-replay-audit.json"
~~~
