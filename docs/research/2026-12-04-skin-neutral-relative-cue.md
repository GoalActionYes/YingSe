# 脸颊减去同侧浅幕的颜色差，仍会把换灯误当调色

上一轮确认两套旧调色方向合成不出一处冷灯右脸颊的目标颜色。这轮在三个已用人像的六个跨人方向上，比较直接从参考脸颊取色，以及先扣除同侧浅幕的颜色差，再用同一方法对目标肤色调色。相对颜色法在个别冷灯脸颊上改善明显，但六组完整通过仍是 0，四组的暖灯开态也缺少足够像素。停止把固定浅幕差用作自动暖肤依据。 [事前协议](../../experimental/adaptive-reference-20261113/skin-neutral-relative-cue-protocol.md) · [上一轮成片](2026-12-04-signed-direction-replay.md)

## 实际出片

四种方法均按既有 80% 暖肤开发口径核对冷暖灯、编辑开关、整图和分区。暖肤编辑只应作用于肤色，所以浅幕在这轮充当保护区。这里只检验扣除浅幕颜色能否改善肤色，没有测白墙风格迁移。区域和软边范围都由离线标注提供，预期成片只进入评分。

| 方法 | 具备四个参考状态的读数 | 完整通过 |
| --- | ---: | ---: |
| 原 13 号归档成片 | 6／6 | 0／6 |
| 普通两图，直接测脸颊差 | 2／6 | 0／6 |
| 普通两图，脸颊差扣除同侧浅幕差 | 2／6 | 0／6 |
| 已知参考编辑前后的离线回放，同一渲染器 | 2／6 | 0／6 |

- **冷灯下确实获得新颜色。** 2 号参考给 4 号目标的右颊，扣除浅幕后，暖肤开态相对预期的误差从 13 号的 12.36 降到 4.23 RGB8，编辑开关所产生的色变误差从 7.37 降到 1.81 RGB8，色变幅度为预期的 106.6%。直接取脸颊的开态误差已经是 4.19 RGB8。主要改善两种取色方法都有，不能归给扣浅幕这一步。 [本机对照图](../../outputs/adaptive-reference-20261113/skin-neutral-relative-20261204-admitted-a/skin/4-from-2/compare.png)
- **像素充足时，换灯依然会误传。** 用同一 3 号人物的两档灯给 2 号目标调色，右颊暖灯关态误差由直接取脸颊的 13.52 降到 9.80 RGB8，开态误差由 12.55 降到 10.19。换灯导致的两个关态之间仍差 14.25 RGB8，高于 3 RGB8 门槛，也高于原 13 号的 12.48。另一个完整支持的方向 4 ← 3，同项为 14.87 RGB8。两个方向共用同一参考人物，不能算两个独立参考来源。 [本机对照图](../../outputs/adaptive-reference-20261113/skin-neutral-relative-20261204-admitted-a/skin/2-from-3/compare.png)
- **已知参考前后也只能恢复部分效果。** 该对照在六组有支持的关态逐像素保持原图。4 ← 3 右颊冷灯开态误差为 2.48 RGB8，暖灯则为 8.84 RGB8，暖调幅度达到预期的 161.6%，超过 125% 上限。在同一输入已知编辑的情况下，当前两颊取样加固定亮度的渲染仍有幅度和换灯问题。这一结果限定在本轮取样和渲染方式。 [本机对照图](../../outputs/adaptive-reference-20261113/skin-neutral-relative-20261204-admitted-a/skin/4-from-3/compare.png)

每个测区要求至少 256 个三通道均处于 8–247 的 RGB8 像素。4 号参考暖灯开态的左颊为 0、右颊为 395。2 号参考对应为 9 和 85。四个受影响方向仍保留其他三种状态的成片，缺测的暖灯开态用原 13 号成片占位，完整计分不予通过。首跑在首个缺测处中止，后续正反序版保留相同像素范围和门槛，将缺测显式记入回执。所有对照和失败分项均保留。 [数值、缺测和文件指纹](2026-12-04-skin-neutral-relative-cue-evidence.json)

## 复核与路线决定

正反序各生成 84 张 PNG 和一份 JSON，85 个文件逐字节相同。从落盘图独立重算 72 张实验成片的支持情况、保护区与评分，6 张同图逐像素保持。已有评分回归 4 项通过。排除固定同侧浅幕差后，本批素材没有证据支持投入自动定位、再训练或产品接入。若继续验证普通双图，新的输入线索应当能在两档真实灯光下保持可计算，并在同一套分区门槛下改善灯光误传和开态，避免把保色和保风格拆开只报有利的一项。课程版与正式画质验收状态未发生变化。

## 本机复现

使用[已有工作台评分环境](2026-11-30-target-anchored-response-gain.md#复现和核验)和冻结的旧成片回执。脚本核验输入、分区和归档哈希。图片和完整分区回执留在本机。两次运行使用不同的新输出目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
& $py "$r/probe_skin_neutral_relative_cue.py" $base "$base/skin-neutral-relative-recheck-a"
& $py "$r/probe_skin_neutral_relative_cue.py" $base "$base/skin-neutral-relative-recheck-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~