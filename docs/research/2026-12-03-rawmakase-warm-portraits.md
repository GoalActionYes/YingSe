# 三张实拍人像的 Warm 前后图与两图出片

已用三张不同场景的原始 DNG 做出可逐像素比较的同款 Warm 开／关成片。用未调色的户外原图作为室内参考时，13 号已把浅墙调偏 **50.13 RGB8**。同一参考开启 Warm 后，13 号确实感知到暖色变化，浅墙的编辑响应约为预期的 **70.5%**，但最终浅墙误差仍为 **48.54 RGB8**。这套素材能同时检验参考中的原始受光误迁移和有效编辑的漏迁移。[事前协议](../../experimental/adaptive-reference-20261113/rawmakase-warm-portrait-protocol.md) · [本机实际成片](../../outputs/adaptive-reference-20261113/rawmakase-warm-portrait-workbench-a/compare.png)

## 原片和对照怎么做

MIT-Adobe FiveK 原始 DNG 共 16,532,426 字节。a0008 是浅墙前的近景，a0013 在户外遮阳篷旁，a0033 在室内餐桌。三张的机型、原文件和原始场景各异。选择前只看发布缩略图与内容，实际测区在完整关闭态上登记。a0013 最初在缩略图上被看成车门旁，读取完整原图后确认是遮阳篷。两份上游许可及原始身份与照片保存在本机。三张图从本轮起属于已消费开发素材。[原始目录](https://data.csail.mit.edu/graphics/fivek/) · [Adobe 研究许可](https://data.csail.mit.edu/graphics/fivek/legal/LicenseAdobe.txt) · [Adobe/MIT 研究许可](https://data.csail.mit.edu/graphics/fivek/legal/LicenseAdobeMIT.txt)

使用 RAWmakase v0.10.0 便携版与该版本原样发布的 Warm XMP。Warm 包含中间调、高光染色和自然饱和度。同一张 DNG 使用同一运行时和本地默认配置，渲染为最长边 1024、嵌入 sRGB 配置的 PNG。开启态只增加该 XMP。三组开关的梯度余弦均超过 0.9996，估计各轴位移小于 0.006 像素，满足原布局检查。拍摄场景是真实的，成片是本机显影器对固定作者配方的重放。RAWmakase 也注明其渲染以接近 Lightroom 为目标，输出无需与 Adobe 原生效果逐值相等。[Warm XMP](https://github.com/pch/rawmakase/blob/v0.10.0/assets/presets/Color/Warm.xmp) · [显影器发布和说明](https://github.com/pch/rawmakase/releases/tag/v0.10.0) · [开关输入、数值和哈希](2026-12-03-rawmakase-warm-portrait-evidence.json)

从另两张原片轮流作参考。1.3 与 13 号分别从正常接口导出 **12 张**，包含六个未调参考的误迁移负例和六个已调参考的风格正例。按 80% 强度与默认微调出片，再从 13 号导出生成固定减半对照。两个工作台的六张同图输出全部逐像素保持。完成正常输出后，用 80% Warm 合成目标期望；参考关闭时用目标原图作为期望。另计算「参考开态输出减去参考关态输出」，与目标应有变化比较，能分开看既有场景偏差和预设响应。[区域登记](../../experimental/adaptive-reference-20261113/rawmakase-warm-portrait-regions.json) · [开关响应数据](2026-12-03-rawmakase-warm-portrait-response.json)

## 基线结果

| 比较案例和测区 | 1.3 | 13 号 | 13 号减半 |
| --- | ---: | ---: | ---: |
| a0008 浅墙，户外参考关闭 | 17.32 | 50.13 | 25.14 |
| a0008 浅墙，户外参考开启 | 15.40 | 48.54 | 23.82 |
| a0013 肤色，室内近景参考关闭 | 31.15 | 29.82 | 14.84 |
| a0033 肤色，室内近景参考开启 | 11.17 | 7.17 | 3.88 |

单位为相对该参考开关条件对应目标期望的 RGB8 平均绝对误差。上表保留实际严重失效，三个方法的完整通过数都是 0／12。a0008 的原始墙面已受暖光，原图没有满足自动浅色代理的像素，登记的可辨墙面包含 16,109 像素，可直接报告该区域。门槛未因自动浅色缺测而调整。三张图都保留了分别从原图登记的脸部及浅色材料。表中的墙、篷布和杯体均未测过物理反射白点。

用 a0013 作参考时，a0008 的墙面预期改色幅度为 3.58 RGB8。13 号的开关差误差为 1.59，方向投影为 70.5%，但最终成片仍受未经后期的跨场景颜色变化支配。改用餐桌参考，13 号在同一墙面只获得约 45.1% 的预期响应。在 a0013 的人脸上，两张参考带来的响应分别为 34.4% 和 31.2%。减半后的误差下降并未使任何案例完成原门槛。这些结果给下一版研发补齐了可复跑的基线。候选需要先减少参考关闭时已出现的染色，同时在开启时保留对应区域的真实预设变化。最终独立评估依然需要不同的照片与实际人评、视频验证和候选回退证据。

两次显影六张 PNG 和回执逐字节一致。工作台正、反序分别用时 94.80、96.84 秒，核对 24 张正常成片、6 张同图和 16 张对照产物，两遍全部哈希一致。另复算 112 项有测量支持的区域误差，以及 6 个跨场景开关差。首次直接网络连接超时，在同一文件上经本机代理按范围续传，三张 DNG 核对了原网站声明的长度并计算本机 SHA-256，便携 ZIP 的 SHA-256 与 GitHub 发布记录一致。没有更换素材或调整评价门槛。

## 复现

从原发布链接准备已核验的便携执行文件、Warm XMP 和三张 DNG。按数值记录的 `inputs.exports.*.input` 在素材目录写入 `dng-sources.json` 数组。从仓库根目录运行现有研究环境。下面使用一个新的显影目录和一个新的工作台对照目录。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$driver='experimental/adaptive-reference-20261113/probe_rawmakase_warm_portraits.py'
$areas='experimental/adaptive-reference-20261113/rawmakase-warm-portrait-regions.json'
$renderer=Get-ChildItem -LiteralPath "$base/rawmakase-0.10.0-research-runtime/portable" -Recurse -File -Filter rawmakase.exe | Select-Object -First 1 -ExpandProperty FullName
& $python $driver prepare "$base/rawmakase-warm-portrait-source-a" $renderer "$base/rawmakase-warm-portrait-develop-new"
& $python $driver run "$base/rawmakase-warm-portrait-develop-new" $areas "$base/rawmakase-warm-portrait-workbench-new"
~~~
