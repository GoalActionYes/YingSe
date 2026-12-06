# 映色课程候选的 PNG 色彩标签修复

同样的 Display P3 参考像素，用 ICC 或 PNG 的 cICP 声明颜色空间时，旧课程版会得到不同的成片。此版本识别全范围 RGB 的 Display P3 与 sRGB cICP，使用原有的 sRGB 工作空间完成调色。两种受支持的声明按 PNG 第三版优先于 ICC。其他声明沿用原先可读取的色彩配置。 [PNG 第三版](https://www.w3.org/TR/png-3/#cICP-chunk)

## 实测

| 同像素的两种 Display P3 标签 | 旧版成片差 | 修复后成片差 |
| --- | ---: | ---: |
| 暖调参考到真人 | 0.30 RGB8 | 0 |
| 局部冷调参考到白球服 | 0.60 RGB8 | 0 |

人像组旧版两侧脸颊的平均差为 1.67 和 1.80 RGB8，修复后均为 0。把同一标签图改为目标并导出，两份 PNG 也逐像素一致。在独立的输出核对中，两种标签的有声 MP4、90 帧解码 RGB、音频和同画面固定 CUBE 均逐字节一致。当前修复是在既有算法进入分析之前正确解释像素。普通跨场景画质及正式独立验收仍有待完成。 [人像旧成片](<E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113/course-png-cicp-before-20261207/portrait/p3-cicp-graded.png>) · [人像修复后成片](<E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113/course-png-cicp-verified-20261207-a/portrait/p3-cicp-graded.png>)

已有 ICC、无标签、标准 sRGB 的两组 PNG 输出逐像素一致。浏览器实测撤销重做、预览、工程恢复和导出，七份已有下载的哈希一致。既有透明参考回归的 21 份文件保持原哈希，曾通过的 CUBE 仍可导出。基础回归 92 项、空间工作台回归 31 项通过，单独启动和停止已验证。 [此前透明参考验证](COURSE_IRREGULAR_ALPHA.md)

## 使用与回退

使用 [课程候选启动器](../00-从这里开始/15-打开映色课程版.cmd)。候选使用单独的数据目录，沿用本机 Python、FFmpeg 和固定课程权重。项目内的 480 字节 Display P3 配置采用 Compact ICC Profiles 的 CC0 版本，参与程序与缓存身份校验。需要回退时，关闭当前候选，从原 `c50a7a8` 工作树打开同名入口。 [Display P3 配置和许可](https://github.com/saucecontrol/Compact-ICC-Profiles/tree/bdd84663061bc4ae95ca70decff54f581e27f702) · [原课程候选与回退入口](<C:/Users/HP/.codex/worktrees/course-irregular-alpha/创新联合大作业/00-从这里开始/15-打开映色课程版.cmd>)

当前软件仅在有对应声明且像素为既有 SDR 工作范围时使用这套修复。把经过空间调色的画面交给剪辑软件时，使用渲染成片；同画面固定调色可用相应编码的 CUBE。 [CUBE 与 ProRes 交接](OLD13_COURSE_CUBE_HANDOFF.md)
