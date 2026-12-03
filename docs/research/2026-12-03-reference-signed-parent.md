# C2PA 来源预览可用于重放已知编辑，项目参考未发现覆盖

2026-12-03。C2PA 记录可以同时绑定当前 JPEG、编辑动作和来源预览。公开的亮度与对比度技术文件从同一 JPEG 中提供了可核验的编辑前预览。把预览替代完整原图后，两张室内人像的出片差异小于 1 RGB8。项目的十张已调色参考均未带内嵌清单。现有覆盖不足以开发普通导入的自动触发条件。[事前协议](../../experimental/adaptive-reference-20261113/reference-signed-parent-protocol.md) · [C2PA 规范](https://spec.c2pa.org/specifications/specifications/2.5/specs/C2PA_Specification.html)

## 实际文件的覆盖

沿用旧文件谱系核查登记的十张早期 JPEG 和十张较晚 JPEG。REPID 四对、Commons 作者修订三对、暖版选择两对和作者雪景一对。20 张均没有内嵌活动清单，独立检查也没有找到 JPEG APP11 段。四个资料组在真实参考中的合格覆盖均为零。仅统计这一批 JPEG 的内嵌记录，未检查外置清单、平台恢复、其他格式或普通用户的总体使用比例。[素材身份和此前 XMP 结果](2026-12-03-reference-document-lineage.md)

## 公开技术文件的校验和实际出片

C2PA 官方 Adobe 例组的 CA 是公开验证测试。活动清单声明亮度与对比度调整，只有一个 `parentOf`。用官方读取器检查签名、图像和声明摘要。三份损坏测试依次失败于图像摘要、签名和声明引用摘要。另有无清单、创建和合成三个负例，都不会通过固定规则。CA 本身使用测试证书，信任检查会报告签发者不可信。只有文件 SHA 对应的官方对照可以单独按技术模式检查。实际参考始终核查信任状态，不以读取成功或显示 `Valid` 作为签发者可信的充分证据。读取器关闭远端清单和 OCSP 请求。[固定公开样本及说明](https://github.com/c2pa-org/public-testfiles/tree/22beccc075707475b038d8789d0136c009e43143/legacy/1.4/image) · [读取器配置](https://github.com/contentauth/c2pa-python/blob/main/docs/context-settings.md)

从 CA 内读到的 53,418 字节预览与官方另行发布的提取件逐字节一致。预览分辨率 1024 × 683，与完整早期 JPEG A 的平均差为 1.07 RGB8，与编辑后的 CA 为 28.92。两套前后配对均通过既有位置核对。两臂用同一编辑后参考、同一 16 × 16 棋盘块划分、同一目标原图和同样的 80% 强度。完整 A 臂和预览臂在参考留出块上的拟合误差分别为 0.91 和 0.70 RGB8。

| 目标 | 整图 | 脸部 | 浅色区 |
| --- | ---: | ---: | ---: |
| 4383 聚餐 | 0.685 | 0.715 | 0.671 |
| 4639 双人照 | 0.711 | 0.605 | 0.067 |

表为用预览拟合和用完整 A 拟合的两张成片之间的 RGB8 平均绝对差，两张都通过 1 的技术门槛。本机对照每行依次是目标原图、完整 A 拟合、来源预览拟合。这里使用的是一份公开亮度与对比度测试，目标的作者编辑图没有参与。这些分数证明预览能近似替代已知原图做这一项拟合，尚无真实跨场景肤色和白墙的质量证据。[本机对照图](../../outputs/adaptive-reference-20261113/reference-signed-parent-check-a/compare.png)

## 复现

两遍分别用时 20.96 和 20.93 秒，正反序的四张出片、一张图板和一份报告共六份文件逐一同哈希。复核另用发布方导出的预览文件检查字节身份，并用 Pillow 检查 20 张原 JPEG 的段标记，从成片逐像素重算六项区域误差。公开测试件及许可共 1,492,764 字节，CC BY-SA 4.0。读取器使用 PyPI 的 c2pa-python 0.39.0 Windows x64 wheel，9,053,247 字节，SHA-256 以数值摘要所列为准，解包到实验自己的 `site` 目录。复用现有 Pillow、NumPy 和颜色处理环境。[数值及哈希](2026-12-03-reference-signed-parent-evidence.json) · [样本许可](https://github.com/c2pa-org/public-testfiles/blob/22beccc075707475b038d8789d0136c009e43143/LICENSE) · [读取器发布](https://pypi.org/project/c2pa-python/0.39.0/)

按探针中的 `FIXTURES` 从上述固定版本取七份 JPEG，将它们和许可置于本机来源目录，再从仓库根运行。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$fixture = "$base/reference-signed-parent-source"
$env:PYTHONPATH = ".;$research;$fixture/site;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;.tools/vision-advisor-env/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = './.tools/adaptive-env/Scripts/python.exe'
& $py "$research/probe_reference_signed_parent.py" $base $fixture "$base/reference-signed-parent-new-a"
& $py "$research/probe_reference_signed_parent.py" $base $fixture "$base/reference-signed-parent-new-b" --reverse
~~~

技术路线上可将可信的来源预览作为可验证的附加输入。产品阶段仍须先取得真实参考覆盖，再验证实际暖调和换灯负例。普通参考中的缺失状态保留原样，画质目标依照原两图和视频条件。
