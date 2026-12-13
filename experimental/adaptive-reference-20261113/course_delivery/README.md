# 课程候选版的复验与本地交接

本目录提供可读的构建、测试、回放和交接程序。先读 [启动与使用](../../../docs/FINAL_COURSE_CANDIDATE.md) 和 [本轮数字记录](../../../docs/COURSE_DELIVERY_CHECK.json)。应用冻结在 `ac6ea48`，旧版副本来自 `4bb87ff`。后续测试、说明和交片核对工具不替换模型。跨场景独立验收未通过，新曲线只供选择。

## 已有本机交付包时

在交付文件夹打开 PowerShell。以下示例只调用本机程序。渲染时要有足够的写入空间，已有交付成果不要用作新的实验输出路径。

```powershell
& '.\07-回退与环境\检查交付文件.cmd' --root $PWD.Path
& '.\08-剪辑时间线\交片核对.cmd' --demo photo
& '.\08-剪辑时间线\交片核对.cmd' --demo movie
& '.\启动映色.cmd' --check
& '.\启动映色.cmd' --stop
```

- 文件检查按本机生成的清单核对大小、SHA-256 和 CUDA 可用性。仅做本地一致性核查，清单不是签名。它不遍历用户新增的工程。回退入口也接受 `--check` 和 `--stop`。
- 交片核对的三个位置参数依次为原片、映色直接导出的 64³ CUBE、同一设置的映色 PNG 或视频。可追加 `--report 新路径.json`。工具不读取参考图或模型，不会覆盖已有报告。返回 0 表示数值通过，1 表示不符合，2 代表输入或执行异常。不要用它核验位置相关的空间调色、时间平滑、任意第三方调色表或剪过的成片。
- PNG 要求 RGB8、无透明、无额外 ICC、相同尺寸，最大通道偏差不超过 1。视频只支持普通 SDR 短片和相同原尺寸，按映色 MP4 的 30 fps 或 ProRes 422 HQ MOV 的原帧率对齐。检查最差帧平均误差不超过 1.5 及音轨存在情况和解码时长。音质和口型仍需真人核对。

## 从已有获准资产重建

仅源码无法运行。应用环境需要 Windows x64、Python 3.12、已有 PyTorch CUDA 运行库、NumPy、Pillow、Hist2Style 实现与原权重，FFmpeg 7.1，13 号权重和参考曲线参数。数值复算另用 scikit-image、OpenColorIO。离线页面测试用 Node.js 和 jsdom。字幕使用 Windows 本机字体。未改系统环境，也不需要访问外部服务。以下均在独立空目录操作。

约定 `D` 是新的本地交付目录，`Q` 是独立临时目录，`F` 是 FFmpeg 可执行文件，`S` 是当前版本启动后的本机 session.json。原 35 个条件及剪映开关前后的本机导出为 `OLD`。开发第二轮、保留组、冻结结果和导出核对位于 `EXP`。这些符号都是本地路径占位符。运行脚本时从仓库根目录调用本目录下的对应程序。需要导入应用时，用原启动入口一致的 PYTHONPATH，包含仓库根目录、上级实验目录和已有的 tf-convert-env/Lib/site-packages。评估脚本可以使用独立的指标环境。不要用 Python 的 -O 跳过断言。

1. 先在研究分支按 `course_sprint/protocol.md` 准备开发与保留结果。开发冻结提交为 `80d34cb`，独立评估为 `5539235`。源图、标注、剪映实际导出、权重、环境、评审键与答卷都不在仓库中。通过 `verify_course_images.py` 获得软件导出与冻结结果的核对记录。没有实际成片的条件保留空位。
2. `panels.py D OLD EXP` 构建 67 个条件的图和逐图数据。`face_audit.py D` 复核五个目标、同一对参考的换墙测试。`photo_readback.py D F --from-old OLD` 独立解码、量化真实剪映导出。照片应用程序没有读核验图的入口。
3. `prepare_examples.py D D/04-全部对照 人像样片目录 原电影.mov F` 从公开课例重建前七组输入。人像目录已有 target.mp4 与 reference.png。参考图只基于一帧和一条固定变换。另用 `occlusion.py D Q/occ S F` 在暂存区生成运动控制对、四份 MOV 和测量。按相同子目录合入第 08 和 09 组，另将其实际导出记录命名为「遮挡实测导出.json」。
4. 把已核准并通过指纹核对的 tone.npz 放在 `D/运行依赖`，先完成前七组输入。用应用环境运行 `bundle_local.py D 旧版源码根目录`，按已列出的源文件清单复制新旧两版和离线运行库。原材料和模型位置见应用说明。两个程序各自记录源码指纹。不要在原有用户工程目录中重新打包。
5. 启动待测入口并记下它的独立 S 路径。`cold_start.py D Q/cold.json` 预期五个按钮的数据和导出结果与冻结数据一致。旧程序用独立 S 和 `--previous`。再用 `api_replay.py D S Q/回放.json` 逐一导入 67 组原片和参考并核对两条路线的 134 张 PNG。运行 `export_examples.py D S` 生成前七组实际文件。`playback.py D Q/播放 S F` 检验 73% 强度代理、正式导出和色表。`full_hd.py D Q/性能 S F` 比较相同测试素材的 3 条路线。每次复跑使用新目录，输入哈希须相同。
6. 相同设置下独立重跑主导出，保存原始回执、交付构建回执及最终复跑回执。用 `verify_exports.py D F`、`verify_ocio.py D F OpenColorIO库目录` 和 `verify_spatial_clip.py D F` 分别检查实际编码、色表与分区输出。空间重演属于工程一致性测试，不能评价审美。`occlusion_color.py D F` 另验遮挡前的暖调。`make_reels.py D F` 和 `occlusion_reel.py D Q/occ F` 生成四段演示。文档中的读数对应本轮的原始回执，复跑后要根据新记录更新，禁止复用旧结论充数。
7. [找帧预设](locator_protocol.md) 用交付包自己的 python.exe 执行 `locator_sample.py D 原电影.mov Q/新目录`。[遮挡预设](occlusion_protocol.md) 和 [MLT 时间线预设](editor_protocol.md) 分开保存。`editor_timeline.py D D/08-剪辑时间线 Q/mlt 官方melt.exe F` 用 [Shotcut 26.11.15](https://github.com/mltframework/shotcut/releases/tag/v26.11.15) 自带的 MLT CLI 渲染。便携包 SHA-256 为 `d704c12a8ce6d1fbe1a13155578ee5cf36b749a26503500cce38d8e68f900b0d`。本轮核验了此发行包。主程序不依赖 Shotcut。MLT 的 3D LUT 滤镜和 FFmpeg 共享 libavfilter，独立插值检验另由 OpenColorIO 完成。
8. `review_build.py D` 准备随机顺序的盲评材料。映射表留在组织者自己的核验目录中，不可把它与问卷一起发给评价人。不要覆盖已经收到答卷的卷组。`publish_pages.py D` 复制页面，`backup.py D` 将四张图和四段视频无损内嵌到现场备演页。`manifest.py D --install-only` 安装自检入口，`exercise_handoff.py D Q/工具结果.json` 测试 13 种输入。
9. `audit_media.py D F` 对全部交付素材解码。归档的多次实测回执有独立文件名，见 `summarize_results.py`。它需要原始记录，否则失败，不会推算缺失结果。由 `share_receipt.py D 输出.json` 按允许字段生成小型数值记录。交接前先停掉两个服务，把只用于测试的目录与交付目录分开。最后执行 `manifest.py D` 并用本机检查入口实测整包。
10. 设置环境变量 YINGSE_PACK_TEST 指向 D，用 Node 运行 `node --test test_handoff.cjs`。测试只在内存模拟页面操作和匿名答卷，检查本地链接、所有样本、报告数值和内嵌媒体字节。不是真人投票或图形界面实机评审。

完整核验依赖以往被保留的源回执和受限资产。安装或复现请使用已有合法本地副本。仓库只放实现、方法、指标定义和必要的小型数值记录。

## 手调视频补充检查

按 [事前设定](manual_protocol.md) 执行 `manual_video.py D Q/新目录`。使用启动后的本机课程包，正式测试必须使用新目录。已测量的原始导出和逐帧报告齐全时，可以加 `--verify-only` 重核指纹和结果。[数值记录](../../../docs/COURSE_MANUAL_VIDEO.json) 保留两种映射、两种表和故意选错表的对照。

同一段 3 秒人像，同时启用 73% 强度、亮度、色温、蓝色 HSL 和总曲线。四种正确设置的最差帧平均误差都不超过 1.001 级，错表为 11.069。两种 MOV 导出用时为 38.67 秒和 42.97 秒，其中逐帧渲染分别占 37.04 秒和 41.75 秒。这组结果说明手调可以随表交接，也暴露了叠加手调时的渲染瓶颈。上台应准备好样片，不能用无手调时的 1080p 速度估计这一段。
