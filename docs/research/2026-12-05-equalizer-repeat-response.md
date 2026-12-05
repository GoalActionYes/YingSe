# 重复施加草叶编辑可区分同场景状态，统一阈值未通过

对一张普通参考图重复施加同一个真实草叶编辑，比较第二次与第一次的改变量。同一拍摄条件下，已调色的参考在 14 个三态组中的 13 组读数最低，其中两批整组留出的 8 组均符合这一排序。读数随房间和灯光变化明显。三间训练房的阈值只能在避免已见负例触发的同时找回 2／6 的草叶参考，低于事前要求的 4／6。自动分支没有启用，MIT 八个方向的普通双图联合成绩维持 0／8。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-repeat-response-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/equalizer-repeat-response-20261205-a/compare.png)

上一轮已经证明，给到这个实际作者操作后，目标 PNG 可以获得有效的跨场景草叶调色。此前普通参考的颜色分布、邻域变化和去换灯投影没有解决识别。本次用草叶操作自身的第二次响应作为唯一新信号。输入为同规则缩放至长边 512 的无编辑元数据 PNG。只计算首次改色强到足以测量的区域，42 张参考均有足够像素。 [已知编辑的出片](2026-12-05-equalizer-embedded-delta.md) · [此前普通参考识别](2026-12-05-equalizer-matched-light-recognition.md) · [darktable 模块说明](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/color-equalizer/)

| 拍摄组 | 已调草叶参考的读数区间 | 未编辑参考的读数区间 | 草叶在同一拍摄的三态中读数最低 |
| --- | --- | --- | --- |
| SyncLight 三间训练房，两档灯 | 0.520–0.858 | 0.549–0.921 | 5／6 |
| SyncLight 两间留出房，两档灯 | 0.558–0.886 | 0.630–0.914 | 4／4 |
| MIT 两间留出房，两档灯 | 0.681–0.883 | 0.700–0.904 | 4／4 |

读数是同一批像素中第二次改变量除以第一次，数值小表示变化减弱。训练三房中，所有未调或雪地参考的最小读数为 0.54395。保留预设 0.01 间隔后，只能接受 2 张草叶训练参考。训练反例为房间 1 的单灯组，草叶读数 0.660，高于未调的 0.591 和雪地的 0.596。留出样例也存在分布重合，例如复印室环境光的草叶读数 0.883，高于复印室另一灯档的未调读数 0.700。逐个场景看得到的变化无法用这一个绝对数字区分。

同一目标在不同参考状态下，普通 13 号和候选的输出逐像素对应一致。给定实际草叶操作、且参考关闭时维持目标原色的诊断对照，在上述两房四目标与另一房两档参考构成的八个方向中 8／8 通过。该对照只用于说明识别缺口，普通推理得分仍为 0／8。雪地真有改色与仅需保色的情况均保留。没有启用自动判断，因此本轮零触发不能作为识别正确的证据。 [三态读数、哈希和区域摘要](2026-12-05-equalizer-repeat-response-evidence.json)

停止直接用统一阈值判断是否做过草叶编辑。可复用的证据是，大多数同一次拍摄的三态存在稳定的相对差异。后续如果能从同一张图找到未受编辑影响的颜色结构，才值得验证它能否提供可迁移的比较尺度。继续搜同一个全局阈值不具备这个条件。当前没有接入软件，正式的独立画质、真人自然评价和视频验收仍按原标准执行。

## 本机复现

两遍分别用时 106.66 和 96.36 秒。179 张统一编码后的 PNG 和完整数值报告逐份同哈希。另从落盘作品复算 42 个参考读数、408 个区域误差和 96 个方向幅度。现有工作台 4 项回归通过。使用既有本机依赖，无新增下载或训练。执行环境与 [上一轮复现](2026-12-05-equalizer-embedded-delta.md#复现与复核)相同。原图、每次重复调色、目标成片和完整区域评分留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py -X utf8 "$r/probe_equalizer_repeat_response.py" $b $cli "$b/equalizer-repeat-response-repro-a"
& $py -X utf8 "$r/probe_equalizer_repeat_response.py" $b $cli "$b/equalizer-repeat-response-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~
