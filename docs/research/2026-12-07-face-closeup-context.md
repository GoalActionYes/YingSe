# 人脸近裁切不能决定全图暖调的作用范围

只给近裁切的人脸参考时，把成片调色限制在目标脸周围，确实消除了两侧远处浅背景的串色，并保住了脸颊变化。但预览中出现了可见的头部色晕。在有作者成片可核对的全图暖调里，同一规则还抹掉了脸周围以外的暖调。当前规则停止进入产品的尝试。 [初次协议](../../experimental/adaptive-reference-20261113/face-closeup-context-protocol.md) · [全图暖调补充协议](../../experimental/adaptive-reference-20261113/face-closeup-authored-control-protocol.md)

## 跨场景近脸参考

两张 CIC33 混光图版都超过 40% 的人脸检测框占比。映色课程候选正常分析和导出 80% PNG 后，只按目标人脸框做平滑混合。用混光参考和作者局部调整参考分别出片，比较两张目标成片各区的变化量。

| 目标区域 | 原课程候选 | 加上近脸限制 |
| --- | ---: | ---: |
| 左脸颊 | 4.96 | 4.96 |
| 右脸颊 | 4.89 | 4.89 |
| 左远处浅背景 | 2.92 | 0.00 |
| 右远处浅背景 | 2.98 | 0.00 |

单位为 RGB8 平均绝对差。这里比较的是参考变化造成的两个目标输出之间的差，两个脸颊数值保持相同。头部周围的色晕在远处测区以外，图中可直接看到。剪映对照中的两张完整参考人脸框只占约 21%，两份输出逐像素保持课程候选结果，因此规则也未触及已知的主要跨场景人像问题。原定 REPID 两个方向均未成功启用规则。室内多人照在参考或目标位置时都不满足单一可靠人脸条件，不能据此宣称保住全图风格。 [跨场景对照图](../../outputs/adaptive-reference-20261113/face-closeup-context-20261207-a/gros-comparison.png) · [源图角色和限制](2026-12-07-cic33-mixed-light-portrait.md)

## 已知为全图暖调的触发反例

补充对照沿用已产出的 REPID 0804 同一人脸裁切，参考分别为原版和作者正 25 暖调。目标用该照片的完整原片，作者完整成片按同样强度只供离线计分。这样既能让检测规则实际触发，也能用真实的全图作者效果核对退化。它是同画面反例。

| 参考形态与算法 | 整帧距作者成片的平均误差 | 近脸区以外的暖调方向响应 |
| --- | ---: | ---: |
| 完整参考，课程候选 | 4.80 RGB8 | 76.5% |
| 脸部裁切，课程候选 | 13.45 RGB8 | 61.5% |
| 同一裁切，加近脸限制 | 14.55 RGB8 | 0% |

方向响应取两张参考造成的目标成片变化，向作者的真实暖调变化投影。零权重区域约占 96.5%，包含背景及身体像素。该区域恢复原片后，单是这里的差就让全帧误差至少达到 14.19 RGB8。脸部即使完全正确，也无法恢复该区域的作者暖调。本例触发后全帧误差增加 1.10 RGB8，超过事前的 1 RGB8，暖调保留也低于事前的 75%。头部色晕与这个反例分别说明需要更贴合实际物体边缘的处理，以及能判断编辑作用范围的依据。仅改椭圆边缘无法消除全图风格被限制的风险。 [全图暖调对照图](../../outputs/adaptive-reference-20261113/face-closeup-authored-control-20261207-a/held-outside.png) · [作者素材来源与全图控件](2026-12-03-repid-shared-temperature-replay.md)

## 复验与版本

固定课程候选 `c50a7a8`、本机 YuNet 和两份事前协议。跨景组正反执行的报告及 25 份 PNG 哈希一致，补充对照的报告及 9 份 PNG 哈希一致。首次调用复用图版脚本时缺 PDF 依赖路径，补入本机已有环境。补充对照沿用 OpenCV 可读取的模型相对路径。没有训练或安装。应用功能和模型权重沿用课程候选。研究素材已用过，正式独立验收继续封存。 [跨景数值](2026-12-07-face-closeup-context-evidence.json) · [全图暖调数值](2026-12-07-face-closeup-authored-control-evidence.json)

采用与图版研究相同的本机 Python 依赖和环境变量。待测候选指向同一课程工作树。补充程序读取第一条命令生成的固定裁切，两条命令的输出目录均需为空。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$course = 'C:/Users/HP/.codex/worktrees/course-irregular-alpha/创新联合大作业'
$probe = 'experimental/adaptive-reference-20261113'
$runtime = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1205-1369-0_26.1205.1369.0_x64__3k8sg7r9htsxt/dependencies/python/Lib/site-packages'
$env:PYTHONPATH = ".tools/tf-convert-env/Lib/site-packages;$runtime"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$probe/probe_face_closeup_context.py" $base $course "$base/face-closeup-context-repro"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$probe/probe_face_closeup_authored_control.py" "$base/face-closeup-context-repro" "$base/face-closeup-authored-control-repro" --reverse
~~~
