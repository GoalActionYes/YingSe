# 已知高光算法在两张发布照片上的表现

2026-12-04。用作者发布时的高光算法替换三次拟合，只允许从参考校准一个曝光量。外墙高光误差由 4.66 降至 2.37 RGB8，体育场高光却从 12.13 增至 14.44。两方向均未达到完整开发条件。再用体育场的作者目标作离线诊断，测试固定的全部 33 档，太阳附近最小误差仍为 5.15。对这张发布图，仅换一档全局曝光无法挽回该区域。 [事前协议](../../experimental/adaptive-reference-20261113/agx-known-profile-bridge-protocol.md) · [原生尺寸成片对照](../../outputs/adaptive-reference-20261113/agx-known-profile-a/comparison.png)

## 做法和适用范围

沿用上一轮作者的夕阳外墙与体育场两组已使用照片、测区及正常工作台成片。作者文章用 `--format rt-clut --max-exposure 0.75 --shoulder 1`。先核对了 12 月仓内最新版，发现默认鲜艳度和暗部参数与发帖时不同，还更换了命令格式。实际测量前固定作者发帖时最新的 10 月 24 日提交 `6e89900`，按当时默认配置运行原版 `renderImage`。公开 JPEG 未附显影侧车，本文使用发帖时间边界推断版本。两次共取 18 份小型源码和说明，41,804 字节。许可证为 0BSD，未安装包。 [作者对照与参数](https://discuss.pixls.us/t/hacking-an-agx-like-display-transform-into-rawtherapee-using-haldcluts/61681) · [固定作者源码](https://gitlab.com/warningnonpotablewater/ketchunnaise/-/tree/6e89900f0dd1001a522e683f0fbad5487f45db26) · [原工作台对照](2026-12-04-agx-authored-highlights.md)

作者算法期待已做白平衡的场景线性数据。本轮把可见的 8 位发布 JPEG 解码到线性 sRGB，用求得的曝光倍率做输入，再调用原版高光算法。接收方仍按显示 sRGB 输出，与原图做 80% 强度合成。此处直接走算法内部颜色空间，避开中间的 Rec.2020 Hald 色表格点和 RawTherapee 其他显影步骤。复核后只在参考的一半交错块内取 8,192 像素校准 EV，另一半留块检验。目标作者成片只用于最终评分。该路径仍然需要参考编辑前图，属于离线开发方法。

## 实际出片

| 目标 | 校准曝光 | 参考留块整图／高光 | 目标整图，旧三次 → 已知算法 | 目标高光，旧三次 → 已知算法 | 目标高光响应 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 夕阳外墙 | −0.75 EV | 0.77／14.42 | 2.33 → 1.48 | 4.66 → 2.37 | 90.7% |
| 体育场天空 | −0.75 EV | 1.48／2.37 | 2.06 → 0.77 | 12.13 → 14.44 | 36.2% |

误差单位为 RGB8。外墙两测区及整图随这一曝光改进，但提供曝光的体育场参考高光留块未过 3 RGB8。反方向参考留块过线，体育场高光却出现进一步漏调。零曝光臂的高光误差为外墙 25.68、体育场 8.83，整图误差分别为 13.40 和 19.13。四张原生尺寸 PNG 与对照板均保留。 [逐例数值](2026-12-04-agx-known-profile-bridge-evidence.json)

## 单一曝光的验证边界

在不改变原测区和 33 档预算的情况下，额外允许目标成片参与选择。外墙只有 −0.75 EV 同时满足两个测区的误差和响应门槛。体育场阴影有三档通过，太阳附近没有一档通过。高光在 −0.25 EV 达到最低 5.15 RGB8，已经超过原 3 RGB8 线。把全局选取改为优先照顾太阳附近也无法使这套规定档位过线。上一阶段得到的精确逐色下界低于 0.5，说明这个配方接到发布 JPEG 再乘一次曝光所受的约束，比该图可以表达的颜色变化更强。需要原作者更早的输入或不同的目标适配方式，才能进一步归因。对该桥接已结束当前配置，不拿它生成训练真值。 [离线穷举协议](../../experimental/adaptive-reference-20261113/agx-known-profile-regional-range-protocol.md)

## 复核与复现

分别正反顺序执行。两遍各约 17.6 秒，六件输出逐字节一致。两遍曝光穷举 JSON 一致。另从实际 PNG 重算 12 项区域误差和可测响应，并独立复验四项区域最小误差。使用本机 Node 24.22.3 与既有研究 Python，源码和成片均留本地。没有改动应用推理，也未启动主模型训练。

依赖沿用[正常工作台环境](2026-12-04-real-reference-regression.md#怎么复现)。在本机 `agx-ketchunnaise-october-source` 保存证据所列源码和对应 `intake.json`。此前输入及成片保留在 `agx-authored-highlights-a`。运行时使用新目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113'
$src = "$base/agx-ketchunnaise-october-source"
$original = "$base/agx-authored-highlights-a"
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py "$driver/probe_agx_known_profile_bridge.py" $src $original "$base/agx-known-profile-recheck"
& $py "$driver/probe_agx_known_profile_regional_range.py" $src $original "$base/agx-profile-range-recheck"
~~~
