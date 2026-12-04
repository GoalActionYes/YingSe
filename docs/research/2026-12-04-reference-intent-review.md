# 映色参考调色看图复核

[打开本机看图复核](../../outputs/adaptive-reference-20261113/reference-intent-review-ready/看图复核.html)。页面会按顺序显示照片，点图可放大。可以只做一组，也可以导出已保存的部分。页面关闭后不会保留未导出的回答。当前没有真实评价结果。

用两组照片做一次约 5–10 分钟的现场复核。请看图者指出目标图哪处该变、哪处该保留，再看补充信息会不会改变判断。照片和成片从项目本机打开。每组做完第一步再打开第二步，同一人的两次原话都保留。

## 第一步　只看目标原图和参考成片

每组只问两句。「如果用这张参考给目标调色，你最想借哪个变化？目标哪一处应该尽量保持？」请指出位置和方向。可以回答「说不准」或「只看这两张图无法判断」。主持人先听回答，暂不提示颜色、区域或预期答案。

- 第一组。 [目标原图](../../outputs/adaptive-reference-20261113/pixls-creator-gold200-prepared-a/a/home-off.png) · [参考成片](../../outputs/adaptive-reference-20261113/pixls-creator-gold200-prepared-a/a/statue-on.png)
- 第二组。 [目标原图](../../outputs/adaptive-reference-20261113/repid-replay-c/inputs/1831-original.png) · [参考成片](../../outputs/adaptive-reference-20261113/repid-replay-c/inputs/0804-plus25.png)

## 第二步　再看同一参考调色前的照片

问「看了参考原片之后，你想改变刚才的哪一项决定？是哪一个位置或哪种变化让你改主意？」继续记录原话。第一组和第二组各用各自的参考原片。

- 第一组。 [参考原片](../../outputs/adaptive-reference-20261113/pixls-creator-gold200-prepared-a/a/statue-off.png)
- 第二组。 [参考原片](../../outputs/adaptive-reference-20261113/repid-replay-c/inputs/0804-original.png)

## 第三步　检查软件做出来的效果

按需打开两张结果。分别问「刚才想保留的地方有没有被改坏？想借的变化有没有传过去？」此处比较的是**映色 13 号普通双图输出**与**已知参考原片和成片后的离线重放**，两者沿用同一目标和 80% 强度。先按「结果一、结果二」收集观察，再揭示身份。第一组先放 13 号，第二组先放离线重放。离线重放多用了参考原片，可用来判断效果有没有被正确执行。

- 第一组。 [结果一](../../outputs/adaptive-reference-20261113/canon-authored-cross-scene-20261204-a/gold-home-authored-13.png) · [结果二](../../outputs/adaptive-reference-20261113/canon-authored-cross-scene-20261204-a/gold-home-authored-known-pair.png)
- 第二组。 [结果一](../../outputs/adaptive-reference-20261113/canon-authored-cross-scene-20261204-a/repid-1831-authored-known-pair.png) · [结果二](../../outputs/adaptive-reference-20261113/canon-authored-cross-scene-20261204-a/repid-1831-authored-13.png)

## 记录与后续判断

每组记一行即可。记录看图者编号、组别、第一次想借和想保留的区域、补看原片后是否改变以及依据、两张成片的具体问题。保留平局、无法判断和第一次就明确无须调色的回答。只记与画面有关的信息。

- 如果补看原片后才判断出某处应保留或该迁移，优先查普通照片里有没有支持这条判断的线索。出现明确分歧时，记录各自的使用意图，再考虑可选提示是否有帮助。
- 如果前后判断一致，而且两张结果中只有离线重放做到了，优先查自动分析为什么没识别出这项变化。
- 如果前后判断一致，但两张结果都没按这个意图出片，先核对评审者意图与离线对照的设定。如果一致，再检查渲染阶段。一个人的审美偏好用于定位具体案例。

第一组用 Gold 200，原图和成片为 683 × 1024。第二组用 REPID，原图和成片为 768 × 512。两个方向均来自已用开发素材，不计入独立验收。当前无真人答复，正式候选仍须满足画质、真人与视频要求。 [相同素材的技术对照与复现](2026-12-04-canon-authored-cross-scene.md)

## 本机复现与核验

从项目根目录运行生成器。需要已有的 Gold 200、REPID 以及两组 80% 成片。页面打包了现有照片，完整 HTML、源照片、对照身份及实际反馈都留在本机。浏览器核验覆盖两组、分步显示、查看大图、窄屏并排、部分与完整导出、空白重开，未发出网络请求。两遍生成的文件逐字节一致，另从页面复算十份图片哈希。测试文字只存在隔离的浏览器会话和测试截图内。 [事前协议](../../experimental/adaptive-reference-20261113/reference-intent-review-page-protocol.md) · [验收回执](2026-12-04-reference-intent-review-page-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
& .tools/adaptive-env/Scripts/python.exe "$research/build_reference_intent_review.py" $base "$base/reference-intent-review-replay"
~~~

需要复验浏览器时，运行同目录的 verify_reference_intent_review.cjs，依次传入本次生成的目录、Edge 可执行文件、已有 Playwright 模块入口及新的核验目录。
