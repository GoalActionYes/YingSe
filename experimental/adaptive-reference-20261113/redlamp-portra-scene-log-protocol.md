# Redlamp 同款原生表在默认 JPEG 上的重放

2026-12-04。上轮三张实拍照片的六个普通双图方向全部未过线。本轮检验一个渲染问题。已知真实配方时，把作者默认显影 JPEG 先恢复到近似场景域，是否比直接把显示 RGB 当作该表的坐标更贴近公开成片。该配方的输入为场景对数 Rec.2020，替代默认高光曲线。与先前以显示像素拟合三次模型不同，本轮只改变作者表的输入坐标，不用数据拟合参数。 [原图库对照](../../docs/research/2026-12-04-redlamp-portra-gallery.md) · [图库发布时的显影器](https://github.com/pdcgomes/redlamp/blob/a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f/packages/RedlampKernels/Sources/Shaders/Develop.metal)

- 使用最后提交这张公开图板的上游 `a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f` 中的 Portra 400 第 2 版资产。原资产是 `stock-portra-400@2.json`，Git blob `b03aad1bbb259007ab420dce65fb716c69c34ade`，287,938 字节。只下载这一份中间表，无 Mac 运行环境、摄像机原片、训练或费用。公开 Git 记录仅留来源、校验与自主实现代码。 [作者资产](https://github.com/pdcgomes/redlamp/blob/a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f/packages/RedlampRecipes/Resources/BaseLooks/stock-portra-400%402.json) · [原仓库许可](https://github.com/pdcgomes/redlamp/blob/a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f/LICENSE)
- 按上轮冻结的三张默认裁片进入两个臂。两臂先从 sRGB 解码并换到 Rec.2020。显示臂把 Rec.2020 的 sRGB 传递函数编码直接当作表的归一化坐标。反曲线臂按作者的端点保色相逆曲线和场景对数编码求坐标。两个臂共用同一 33³ 表、四面体采样、输出映射、RGB8 量化、目标原尺寸及 80% 强度。按上游默认只重放基本颜色表。两臂都没有 RAW 头间、颗粒/光晕、输出锐化，也不从目标答案取任何参数。
- 合成检查覆盖默认曲线在非截断连续 RGB 的往返、已知线性表的多个插值顺序及 sRGB 色域往返。同图及关态按已知编辑器开关保持原图。先保存两臂的成片和哈希，再读取作者套配方裁片作为离线答案。上轮 13 号原状、减半及六项普通参考对照继续可以从原归档复查，只用于说明与此已知配方诊断的条件差异。
- 沿用整图和亮近中性色的全套门槛，关态和开态偏差、增量误差皆不超过 3 RGB8，目标实际编辑变化超过 1 时方向幅度 75%–125%。夜景亮近中性色覆盖不足时如实缺测，不替换区域。支持继续考虑该渲染路径，至少需要可测地区全部通过，并保留逐图反例。两遍 CPU，每遍预算 180 秒。若仍失败，停止这项无拟合的 JPEG 基本表重放，记录是否差在显示曲线、空间处理或其他无法分开的环节；不据此判定模型普遍不能迁移。若局部改善，报告可核实范围及其对后续自动风格识别的含义。
