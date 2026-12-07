# 映色课程候选修复线性 PNG 导入偏色

旧课程版把部分带线性声明的 PNG 像素当成已经编码的 sRGB。用户导入同一张参考的线性版和标准 sRGB 版时，亮度、肤色及白色物体会不同。课程候选依据 PNG 的 `gAMA=1` 将线性样本编码到原有的 sRGB 工作空间。支持明示 sRGB/D65 原色或未声明原色的 PNG。缺少原色声明时沿用产品的 sRGB 假设。ICC、已识别的 cICP 和 sRGB 声明保持优先级，未知原色和其他伽马值沿用既有读取范围。 [PNG 色彩声明优先级](https://www.w3.org/TR/png-3/#gAMA-chunk) · [W3C 的 PNG Suite 样片](https://dev.w3.org/SVG/profiles/1.1F2/test/images/PngSuite/)

| 同一参考的线性与 sRGB 两种编码 | 旧版成片差 | 候选成片差 |
| --- | ---: | ---: |
| 室内人像 | 23.38 RGB8 | 0 |
| 白球服与户外背景 | 20.03 RGB8 | 0 |

差值为 80% 强度、默认手动设置下的全图 RGB8 平均绝对差。线性和标准 sRGB 两份校验图由同一批量化后的线性样本产生，避免把 8 位来回量化损失算成程序差异。以线性图作为目标时，0% 的图片导出也与对应 sRGB 图逐像素一致。W3C 测试库的 1.0 伽马样片与规范计算出的 RGB8 逐像素一致。 [本机前后对照](<E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113/course-png-linear-20261207/comparison.png>)

## 回归和交接

- 两种参考的预览、PNG、90 帧有声 MP4、完整视频解码 RGB 和 PCM 音频均一致。已认证的同画面参考导出的固定 sRGB CUBE 逐字节一致。空间调色继续使用渲染后的 PNG、MP4 或 ProRes 交接。 [固定 CUBE 与剪辑交接](OLD13_COURSE_CUBE_HANDOFF.md)
- 浏览器验证原有预览、调整、撤销重做、恢复工程和导出。PNG、MP4、ProRes MOV 及四种图片与视频 CUBE 下载与上一课程版逐字节一致。
- 基础回归 92 项、空间与导出回归 37 项通过。新工作树接入本机权重、公开视频样本和原证据关联的 FFmpeg 后跑全量。独立候选的启动、服务身份及关闭已验证。 [浏览器回执](../outputs/adaptive-reference-20261113/spatial-workbench/course-linear-png-browser-20261207/results.json)

在本机打开 [课程候选启动器](../00-从这里开始/15-打开映色课程版.cmd)。候选使用本机既有 Python、FFmpeg 和课程权重，保存到独立的数据目录。旧工程可恢复，跨构建的调色缓存需重新分析。需要回退时，关闭候选，打开上一版同名入口。此次实测范围为 PNG 导入色彩管理。普通参考的跨场景迁移、独立真人画质与完整视频验收仍按原目标执行。 [上一课程版启动器](<C:/Users/HP/.codex/worktrees/course-webp-alpha/创新联合大作业/00-从这里开始/15-打开映色课程版.cmd>)
