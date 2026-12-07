# 映色 MP4 与预览色彩一致性

从正常工作台取得两组 REPID 人像的 0% 和 80% 预览、MP4 及 ProRes MOV。旧 MP4 的 H.264 流带 BT.709 矩阵，原色和传递函数字段均为未知。将它按 Rec.709 曲线读取时，两组 80% 整图相对预览误差为 8.60／8.38 RGB8。显式重编码两组误差降到 2.55／1.71，但同样两份成片在本机 Chrome 解码后相对预览的误差反升到 8.41／7.97。原文件没有声明该曲线，接收方的默认解释会影响读数。先查标记，再比较成片。 [事前协议](../../experimental/adaptive-reference-20261113/workbench-export-transfer-parity-protocol.md) · [FFmpeg 滤镜](https://ffmpeg.org/ffmpeg-filters.html#zscale) · [ICC sRGB 编码登记](https://registry.color.org/rgb-registry/srgb)

| Chrome sRGB 画布取样 | 旧 MP4 | 试用版实际 MP4 |
| --- | ---: | ---: |
| 0804，0% | 2.18 | 1.63 |
| 0804，80% | 2.68 | 1.82 |
| 1831，0% | 2.22 | 1.38 |
| 1831，80% | 2.23 | 1.47 |

试用版只补写 sRGB 传递和 BT.709 原色标记。在正常入口重新导出，四个输出共 240 帧与旧版本的解码 YUV 及呈现时间校验一致。四张实际预览 PNG 和四份 ProRes 逐字节一致。两遍原程序实验换序，37 份产物的 SHA-256 和全部评分一致。Chrome 抽样两遍一致。首次并发 Chrome 抽样有一次图像解码错，独立重跑恢复。 [试用版和回退](https://github.com/GoalActionYes/YingSe/blob/861bdd6583b516c402c940d9bd93ab0ec8341b20/docs/COURSE_MP4_SRGB_TRANSFER.md) · [数值回执](2026-12-07-workbench-export-transfer-parity-evidence.json)

Edge 正常工作台的两次回归通过。带音轨 MP4 为 90 帧，边播边调连续运行，撤销重做、项目恢复、切镜标记和图片导出均通过。剪辑用 MOV 为原生 25 fps、75 帧，PCM 回读最大误差 1。CUBE 浮点回读通过，FFmpeg 对其中一张照片用 RGB24 直接查表仍超严格均差线，误差最高 1 RGB8。旧的模拟浏览器脚本在前后两个版本都缺少 canvas 方法，真实浏览器结果为准。外部剪辑软件及独立跨场景画质未验证。

复现用 `probe_workbench_export_transfer.py`，指定上一轮 REPID 输入目录和新的输出目录。研究环境与 [REPID 成片步骤](2026-12-07-jianying-repid-authored.md) 相同。候选复现时把脚本中的版本常量改为候选提交，保留原输入。只补标记的参照可用 FFmpeg `-c copy -bsf:v h264_metadata=colour_primaries=1:transfer_characteristics=13:matrix_coefficients=1` 加 sRGB 传递、BT.709 矩阵及原色标记后复用本地浏览器测量脚本。逐帧校验用 `-map 0:v:0 -pix_fmt yuv420p -f framecrc`。音轨使用带声实拍另测。所有媒体留本机。
