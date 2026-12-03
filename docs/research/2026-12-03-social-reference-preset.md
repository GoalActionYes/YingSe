# 已分享图片再施加同款预设时，13 号的迁移结果保持稳定

2026-12-03。使用一张公开参考的发布前版本和三个社交平台版本。作者在各版本上分别应用相同的 Lightroom 暖金与电影预设。把对应文件用于两张室内人像时，13 号导出的六个平台与目标组合通过事前稳定性检查。纯缩放的最大成片差仅 0.107 RGB8。现有结果无需优先修改参考缩放流程。[事前协议](../../experimental/adaptive-reference-20261113/social-reference-preset-protocol.md) · [作者数据处理顺序](https://arxiv.org/html/2610.38639v1#S5)

## 参考输入与比较方式

作者先对原图做平台分享，再对下载版本应用 Lightroom 预设。此顺序与先做后期再发布不同。这里检查同款滤镜作用在不同质量原图上时，出片能否保持稳定。公开目录内这批参考是同一幅车厢小狗图，缺少逐文件实拍／生成标签。只按同一开发来源计数。目标为 REPID 的聚餐和室内双人照，研究中已消费，不进入独立验收。[作者公开补充目录](https://github.com/stfbk/WIFS2026_C2PA/tree/1b8fd5fef32969a7ba4d5b593afb6a1e78d0d10e/paper_supplementary/visual_examples) · [目标原图与测区](2026-12-03-repid-held-targets.md)

固定 PRE、Facebook、Telegram、X 各三张，分别为原图、Warm Gold、Cinematic CN01。共 12 个 JPEG，26,790,084 字节。逐件核对 Git blob、长度和 SHA-256。竖幅解码尺寸依次为 3024 × 4032、720 × 960、600 × 800、900 × 1200。全部含 ICC。长边统一至 768 查看位置时，九个同状态平台变体均通过结构准入。灰度梯度余弦最小 0.992，估计轴偏移最大约 0.51 像素。照片和成片均留本机，研究使用范围沿用发布仓库 CC BY-NC-SA 4.0。[固定清单](../../experimental/adaptive-reference-20261113/social-reference-preset-inputs.json) · [样例许可](https://github.com/stfbk/WIFS2026_C2PA/blob/1b8fd5fef32969a7ba4d5b593afb6a1e78d0d10e/LICENSE)

13 号正常工作台逐个接收原始 JPEG 字节和一张目标原图。所有成片使用 80% 强度和默认手动参数。另上传一份将 PRE 解码后缩到相应平台尺寸的无损 PNG，用来单独查看这套缩放处理的影响。工作台推理不接收预设标签、平台标签或目标标准效果。标签用来整理离线配对。

## 实际成片

| 平台 | 聚餐照最坏区域差 | 双人照最坏区域差 | 两图预设响应范围 |
| --- | ---: | ---: | ---: |
| Facebook | 0.972 | 0.806 | 97.4%–108.0% |
| Telegram | 2.209 | 1.785 | 97.2%–113.8% |
| X | 0.418 | 0.258 | 97.8%–104.6% |

差值为平台成片对同状态 PRE 成片的 RGB8 平均绝对差。各平台选三种状态和整图、脸、浅色区中的最大值。预设响应先减去同平台未编辑参考的输出，再与 PRE 的同款变化比较，36 项均在 75%–125% 内。两份同图检查逐像素保持。PRE 预设在目标三区产生的平均 RGB 改动为 5.19–20.59，全部达到本轮的有效响应条件。

最坏结果来自 Telegram 的暖金参考对聚餐浅色区。真实平台臂相对 PRE 差 2.209，纯缩放臂相对 PRE 差 0.045，两臂相差 2.254。现有对照仅排除这项 Lanczos 缩放足以复现差异的解释。JPEG、平台处理和 Lightroom 对处理后原图的响应未单独隔离。当前范围也未验证同款风格是否合乎目标人像的自然观感，没有作为独立画质、真人偏好或视频结论。[参考输入图](../../outputs/adaptive-reference-20261113/social-reference-preset-a/reference-inputs.png) · [双人照成片](../../outputs/adaptive-reference-20261113/social-reference-preset-a/target-4639-compare.png) · [聚餐照成片](../../outputs/adaptive-reference-20261113/social-reference-preset-a/target-4383-compare.png)

这组材料可加入开发回归，用同款参考来源一致性排查未来新方案。当前不因这批结果新增 JPEG 环节。跨场景肤色和白墙仍需获取能区分实际换灯与有意调色的证据，再由目标成片验证。

## 复现

两遍正常运行及评分用时 103.28 和 101.31 秒。反向改变目标及参考上传顺序，56 个 PNG 逐件同哈希。JSON 回执按执行顺序写入，字节哈希不同，解析后的内容和全部评分一致。独立脚本核验 42 个正常出片和两份同图，复算 162 个误差与 36 个响应投影。这里只为单张图片工作台耗时。[证据与回执哈希](2026-12-03-social-reference-preset-evidence.json)

将固定发布的四组 JPEG 按清单放入各平台子目录，再于仓库根运行，结果目录需未占用。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$scripts = 'experimental/adaptive-reference-20261113'
$source = "$base/social-reference-preset-source"
$env:PYTHONPATH = ".;$scripts;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;.tools/vision-advisor-env/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
$py = './.tools/adaptive-env/Scripts/python.exe'
$first = "$base/social-reference-preset-new-a"
$repeat = "$base/social-reference-preset-new-b"
& $py "$scripts/probe_social_reference_preset.py" $base $source $first
& $py "$scripts/probe_social_reference_preset.py" $base $source $repeat --reverse
& $py "$scripts/verify_social_reference_preset.py" "$base/repid-held-targets-a" $first $repeat
~~~
