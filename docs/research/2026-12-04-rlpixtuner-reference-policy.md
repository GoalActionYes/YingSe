# 逐步调参减轻一个房间的偏色，人像仍未达标

使用 RLPixTuner 的参考图风格策略作为外部研究对照。它根据目标当前画面和单张参考，逐步选择曝光、白平衡、饱和度和对比度。13 号沿用原空间模型，两者均以 80% 强度出片。比较目的为确认这条逐步调参路径能否保持现场光并迁移有意风格。 [事前协议](../../experimental/adaptive-reference-20261113/rlpixtuner-reference-policy-protocol.md) · [作者源码与许可](https://github.com/OpenImagingLab/RLPixTuner/tree/4085dddee8c6fe82e50c3221684550ff04e3753b)

## 成片结果

| 比较项 | 13 号 | RLPixTuner |
| --- | ---: | ---: |
| 完整通过的开发方向 | 0／8 | 0／8 |
| 通过的区域检查 | 19／187 | 14／187 |
| MIT 换目标灯残差最大值（RGB8） | 20.85 | 5.99 |
| MIT 换灯画面右墙关闭态偏差（RGB8） | 34.95 | 11.51 |
| Fuji 人像脸部关闭态偏差（RGB8） | 13.32 | 34.28 |
| 屏幕补光第 2 段右白幕关闭态偏差（RGB8） | 76.67 | 93.19 |
| 同一白幕的新增风格，占预期变化 | 49.2% | −1.2% |

候选通过三个原先失守的区域检查，同时失去八个原通过项。MIT 右墙原色更接近目标，目标换灯残差仍超过 3 RGB8。Fuji 樱花的浅色区关闭态偏差从 12.52 增到 48.91 RGB8，为本轮最大退化。13 号固定减半的对照仍为 0／8 个完整方向及 32／187 项区域通过，MIT 最大残差为 10.40。逐步调参比减半更好地保住该房间的灯档差异，同时又明显加重若干肤色与浅色区偏色。按协议结束该固定配置，保留所有成片和分项结果。 [房间成片](../../outputs/adaptive-reference-20261113/rlpixtuner-reference-policy-a/mit-target-relit.png) · [Fuji 人像](../../outputs/adaptive-reference-20261113/rlpixtuner-reference-policy-a/fuji-portrait.png) · [屏幕补光](../../outputs/adaptive-reference-20261113/rlpixtuner-reference-policy-a/screen-zoom_video2.png)

## 输入、参数和调色范围

固定作者提交 `4085ddd`。使用其验证入口的目标四分之一尺寸与参考同尺寸输入。按作者的评分选每条轨迹中风格分数最低的成片，并在目标原尺寸重放同一组参数。24 条轨迹均达到十步，所选为第 1 至第 9 步。每对重设同一固定的随机初始状态，保留原调参范围，便于验证反序一致。目标预期图和测区仅在第二个评分进程读取。七个同图由包装层保持；该检查不测裸策略的同图响应。候选是离线出片，13 号对照来自正常工作台。

作者的四个算子对画面中相同 RGB 使用同一组参数，它们无法独立表达同色人脸、衣服与背景的不同空间编辑。此次范围为原公开权重和当前固定开发组，不能推断逐步调参在其他监督或空间模型中必定无效。后续若训练新策略，应把保持实拍光照与迁移后期风格都落实到可追溯的跨场景监督，沿用固定开发反例和独立验收。当前稳定 1.3 和 13 号研究版继续用原模型。

## 核验和复现

源码 186 个文件、1,744,649 字节及两份权重 167,800,824 字节经 Git blob 验证。15 个新增 wheel 共 27,968,863 字节，核对 PyPI 所列 SHA-256，另复用本机三项依赖。全部放在隔离目录。首次试跑因作者通用数据加载依赖 YOLO 退出。改走作者已有的 `specified_dataset` 入口，提供本机已验证的两张照片，未修改作者源文件或安装进稳定环境。按张量安全加载策略，运行时禁止外部网络。

两遍从读取到原尺寸出片用时 22.82 和 22.75 秒，离线评分用时 29.82 和 29.70 秒。24 张普通成片、7 张同图、8 张图板逐文件一致，动作轨迹的评分一致。从落盘图独立复算 18 项代表读数。作者完整 MultiInputPolicy 与仅载入 actor 张量的适配器在 240 次决策及 24 张原尺寸出片上逐值一致。现有工作台和区域统计的 9 项测试通过。该耗时用于图片实验。 [数值与哈希](2026-12-04-rlpixtuner-reference-policy-evidence.json)

从研究仓库根目录沿用[实图回归环境](2026-12-04-real-reference-regression.md#怎么复现)。用本机已核验的来源目录和隔离依赖，派生新的结果目录。全尺寸参照图、第三方源码和权重留本机。

~~~powershell
$author = "$base/rlpixtuner-author-4085ddd"
$env:PYTHONPATH += ";$base/rlpixtuner-dependencies-v1/vendor;$base/synclight-real-pixel-input/decoder"
$script = 'experimental/adaptive-reference-20261113/probe_rlpixtuner_reference_policy.py'
$out = "$base/rlpixtuner-reference-policy-recheck"
& $py $script $base $author $out --phase render
& $py $script $base $author $out --phase score
~~~
