# 映色课程候选的不规则透明参考修复

旧版会把不规则 PNG 里不可见的 RGB 当成参考颜色。两张参考在透明度和可见内容上完全一样，只把透明区的隐藏 RGB 从黑色改为品红，旧版就能把人物和白背景染成另一种颜色。这个候选按像素透明度统计参考颜色，消除了实测的这部分偏差。 [本机成片对照](<E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113/irregular-alpha-course-candidate-20261207-b/透明参考成片对照.png>)

## 实测

| 两张可见内容相同的透明参考 | 旧课程版输出差 | 候选输出差 | 改动可见颜色后，候选输出变化 |
| --- | ---: | ---: | ---: |
| 樱花参考调室外人物 | 42.30 | 0 | 12.62 |
| 屏幕补光参考调浅背景人像 | 42.33 | 0 | 17.06 |

单位为 RGB8 平均绝对差。两组预览和 PNG 对照结果一致。换成原先的全不透明参考，两组成片与课程版逐字节相同。用带音轨的短片验证，两种隐藏色的 MP4 逐字节相同，完整解码的 90 帧和音轨也一致。同画面有透明孔洞时，两种隐藏色参考均通过可见区校验，输出的 CUBE 逐字节一致。 [事前协议](../experimental/adaptive-reference-20261113/irregular-alpha-protocol.md) · [数值和哈希](research/2026-12-07-course-irregular-alpha-evidence.json)

在浏览器中重新验证了撤销重做、重开工程、异场景隐藏固定 CUBE、预览与下载。PNG、有声 MP4、ProRes MOV 以及照片和视频的两种 CUBE 编码共七份下载，均与原课程版逐字节一致。常规 Python 回归 79 项通过。包含真实视频固定色表的空间回归 27 项通过。前端 13 项中 12 项通过，唯一失败是对「10 位输入、MP4 输出为 8 位」提示文字的断言。原课程版也复现相同的文字断言。

## 使用与回退

打开[课程版启动入口](../00-从这里开始/15-打开映色课程版.cmd)。依赖沿用本机已有 Python、FFmpeg 和固定的 13 号权重，候选目录已接好本机资源，启动器完成启动和停止验证。候选使用独立的数据目录。需要回退时，关闭候选，从原 1f21f34 课程工作树打开同名入口即可。 [原课程版和标准 CUBE 导出说明](OLD13_COURSE_CUBE_HANDOFF.md)

适用输入为作为参考上传、同时含可见像素和完全透明像素的不规则 PNG。已有全透明兼容路径和完整矩形前景裁切继续使用。源预览保留原画幅。固定 CUBE 从位置对应且完全可见的样本求解，并在其他可见样本上核验。普通 CUBE 仍对应一套全局颜色映射，空间调色以 PNG、MP4 或 ProRes 交接。此次修复覆盖透明参考引入的额外偏色，普通照片的跨场景画质仍需独立验收。

## 复验

~~~powershell
$b = 'E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/verify_irregular_alpha.py" $b "$b/irregular-alpha-repro" --reverse --extra-exports
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 -m unittest -q test_reference_alpha test_spatial_store test_spatial_jobs test_spatial_restore test_spatial_video_finish test_aligned_spatial
~~~
