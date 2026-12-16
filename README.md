# 映色 YingSe

## 2026 年 12 月交付版本

继续开发请使用本分支 `codex/yingse-grade-guard-20261216`。体验软件请在完整的 Windows 交付目录中双击 `启动映色.cmd`。GitHub 只保存源码、测试和文档，下载源码无法直接获得权重、运行环境和演示素材。

| 版本 | 对应源码 | 主要变化 |
| --- | --- | --- |
| UI 交回原稿 | [dd26b34](https://github.com/GoalActionYes/YingSe/tree/dd26b34d9bc382fcd286ea6fe01a8f7ece7cd473) | 在 24 款预设版上增加参考图上下黑边的去除与撤销按钮，调整精调撤销、重做图标及样式。 |
| UI 整合版 | [640e53f](https://github.com/GoalActionYes/YingSe/tree/640e53ff51a29c4840f9d7024d15ff56c24f4af9) | 将“恢复原画”明确为“参考强度归零”，保留预设和手动精调，修正参考图去黑边的提示和按钮状态。 |
| 调色交付版 | [c130264](https://github.com/GoalActionYes/YingSe/tree/c130264101cd131d307a7c04398d5bbbdfa8a269) | 在整合版上加入强冷暖参考校正和原片黑边保护。保留“统一风格”和“智能分区”。全局调色可导出 CUBE，完整分区效果请导出成片。 |

原稿与整合版均从 `fdb8ef8` 出发。原稿为事后独立归档，查看两者差异请使用 `git diff dd26b34 640e53f`。界面文件在 [course_controls.js](experimental/adaptive-reference-20261113/course_controls.js) 和 [course_controls.css](experimental/adaptive-reference-20261113/course_controls.css)。校正方法、验证和回退见[调色交付版核验记录](docs/research/2026-12-16-grade-guard.md)。

## 早期版本与研究记录

**2026-11-18：当前优先整理已有软件供体验、演示和课程交付。** 先看[统一体验与汇报入口](00-从这里开始/0-体验与课程交付.md)：本机研究版用13号，稳定源码版用14号；后续跨场景画质升级仍未达标。

本地参考图调色原型：输入参考图和目标图片／视频，预览、调整强度并导出PNG、MP4或CUBE。不是剪映原生引擎，也没有完整复刻其算法。

2026-11-13 自适应研究进展、可运行版本与未通过候选统一见[研究版本与交接](docs/RESEARCH_PROGRESS.md)。独立工作台保留现有微调体验；局部研究版导出图片和视频，全局版保留CUBE。它们未替换下述1.3稳定版，完整内容感知目标仍在验证。

本机最新研究入口是`00-从这里开始/13-打开自适应调色新版.cmd`：新模型与视频平滑已接入独立工作台，[体验与限制](docs/research/2026-11-13-multiref-workbench.md)。Git不包含研究环境或权重，其他电脑先按源码指南启动稳定开发版。

最新可用改进是[第10阶段：整帧渲染加速](docs/research/2026-11-15-frame-transfer.md)：所测13号1080p纯渲染约42→27ms，导出文件与第9阶段一致；未训练新模型，不代表完整视频已达到30fps或已解决语义调色。

## 接手先看这里

| 你想做什么 | 从哪里开始 |
| --- | --- |
| 第一次接手，跑起来 | [源码启动指南](docs/GETTING_STARTED.md) |
| 当前版本、历史区别 | [版本索引](VERSIONS.md) |
| 到底用了什么算法、是否在训练 | [算法与模型说明](docs/ALGORITHM_STATUS.md) |
| 最近改了什么 | [改动记录](CHANGELOG.md) |
| 汇报每阶段做了什么 | [阶段成果与方法](docs/MILESTONES.md) |
| 找代码、分任务、提PR | [协作指南](CONTRIBUTING.md) |
| 功能边界与待办 | [当前状态](docs/PROJECT_STATUS.md) |
| 查算法证据与失败记录 | [技术资料索引](docs/README.md) |

## 当前该用哪个版本

稳定开发基线为 `feature/adjustment-history-20261107`（1.3）：在基础／HSL／曲线微调中增加撤销、重做与手势合并。[使用评估与边界](docs/research/2026-11-07-usability-review.md)

此前 1.2 `feature/interactive-preview-picker-20261107` 已解决大图全尺寸预览计算的主要耗时，新增曲线画面取色。[实测与边界](docs/research/2026-11-07-interactive-preview-picker.md)

此前体验修复为 `fix/smooth-preview-20261106`（1.1.1）：连续调节反馈、预览帧复用及失败保留画面。[验证记录](docs/research/2026-11-06-smooth-preview.md)

新开发从 main 开始。手动控件基础里程碑为 `feature/manual-controls-20261106`：在已有参考图匹配基础上，增加基础调色、HSL 和 RGB 曲线。[使用方法与界面](docs/MANUAL_COLOR_CONTROLS.md) · [验证记录](docs/research/2026-11-06-manual-controls/README.md)

先前匹配算法基线为 [feature/aligned-reference-20261105](https://github.com/GoalActionYes/YingSe/tree/feature/aligned-reference-20261105)，提交 cb79e4a。本批主要增加用户微调空间，不宣称参考风格匹配本身普遍改善。

| 版本 | 源码 | 建议 |
| --- | --- | --- |
| 主开发版 | [reference_color_app](reference_color_app) | 默认从这里改 |
| 肤色保护实验版 | [experimental/skin-protection-20261019](experimental/skin-protection-20261019) | 独立副本；保护默认关闭，本批手动控件未同步 |
| 算法研究 | [experimental/content-balance-20261105](experimental/content-balance-20261105) | 包含失败试验，不能整个当成已上线功能 |
| 八预设原型 | [prototype](prototype) | 历史比较，不是当前主程序 |

当前已实现：精确同图保持原样；确认画面对应且验证通过时学习全局颜色变换。不同场景参考仍可能受明暗和内容干扰，压缩、缩放也非全面支持。[查看边界](docs/PROJECT_STATUS.md)

## 源码与体验包不同

GitHub不包含EXE、便携Python、离线模型、个人测试媒体、个人项目数据或本机目录链接。源码内仅附[独立合成的功能示例](reference_color_app/demo/README.md)，可直接使用图片／视频示例按钮。目前没有在GitHub发布可下载的便携包；旧体验包需核对具体里程碑与完整性，源码按启动指南运行。

“打开映色.cmd”和“00-从这里开始”是负责人电脑的本机导航，克隆后不能据此启动EXE。源码开发不依赖这些路径，也不需要剪映。Python 3.12、NumPy、Pillow及FFmpeg的准备方法见启动指南。

本仓库自2026年11月5日补入阶段快照；早期日期不代表当时已有Git历史。研究成功、验证范围和正式接入分别记录，不能互相替代。
