# 两种实拍人像补齐暗部与高光的对照

同一套暗部及高光参数，在逆光合照里将暗处的脸和白礼服提亮，并压低背景浅墙亮度。用室外人像作参考，映色 13 号让合照的脸向错误方向变暗。1.3、13 号及 13 号固定减半各有 0／4 个开关状态完整通过。额外给出参考编辑前后图的三次映射也有 0／2 个编辑方向通过。 [事前协议](../../experimental/adaptive-reference-20261113/playraw-shadows-highlights-pair-protocol.md) · [两版出片与预期对照](../../outputs/adaptive-reference-20261113/playraw-shadows-highlights-workbench-20261204-a/compare.png)

## 素材和对照

Paolo Benvenuto 的逆光婚礼 RAW 为 23,113,662 字节，Jacal 的近景 RAW 为 21,853,026 字节。两个原始文件的 SHA-1 与发布存储路径中的身份一致。摄影原帖采用 CC BY-SA。逆光合照的 Sunhillow 侧车含多个操作，本轮只提取 `[Shadows & Highlights]` 的参数，在两张图中使用同一套 20 档暗部、20 档高光及 40 半径和相同输出规则。保留两个开关和显影参数，源及侧车留本机。这是对原发布设置的局部重放，两张预期图由项目在本机生成。 [婚礼原帖与侧车](https://discuss.pixls.us/t/wedding-group-with-a-light-background/43789) · [近景原帖](https://discuss.pixls.us/t/playraw-hillbilly-portrait/5518)

最长边 1024 的开关对都通过几何准入，亮度梯度余弦至少 0.9975。先从关闭的原图登记肤色、浅墙、衣料或灰发测区。稳定版和 13 号只接收当前参考及目标原图，在正常工作台以 80% 和默认微调导出。离线重放额外读取参考前图。目标预期成片和区域只用于评分，素材归开发对照。

## 实际出片

| 目标和固定测区 | 预期亮度变化 | 13 号亮度变化 | 13 号 RGB8 误差 | 已知参考前后重放的 RGB8 误差 |
| --- | ---: | ---: | ---: | ---: |
| 婚礼合照，脸部 | +2.00 | −2.29 | 6.51 | 2.46 |
| 婚礼合照，浅墙 | −8.00 | −26.74 | 21.70 | 5.63 |
| 婚礼合照，白礼服 | +6.00 | +0.28 | 9.34 | 1.29 |
| 室外人像，脸部 | +1.00 | +20.66 | 25.90 | 2.68 |

亮度变化取编码域 BT.709 亮度差的中位数。误差按实际成片和相应预期逐通道求 RGB8 平均绝对误差。婚礼合照浅墙在参考尚未编辑时已偏离原图 33.13 RGB8。室外人像以婚礼原图作参考时，人脸已偏离原色 27.68。离线三次拟合的参考留出误差只有 1.17 和 1.51，目标脸部变化的投影却达预期的 178% 和 183%。因此有前后图时明显减轻了误差，仍未完整复现期望的区域幅度。应保留这两张与暖调反例独立的明暗开发输入，再判断渲染是否需要利用目标的局部明暗关系。只有此处的三次映射被排除，尚未断定所有全局映射都无法表达这两个方向。

## 复验

逆光 RAW 的长请求超时后改用分段读取。近景取件有一次分段 TLS 握手失败，补取缺段后按发布 SHA-1 复核两份原始文件。两遍按相反顺序运行。原生落盘 PNG 的 EXIF 元数据不同，解码像素完全一致。4 张统一 sRGB 输入、21 张固定出片与图板、输入与数值回执分别逐字节一致。另从保存的成片复算五处登记区域的亮度及 RGB8 误差，四张正常入口的同图输出逐像素保持。原生照片、显影环境、完整成片与工作台会话都留本机。 [数值和文件哈希](2026-12-04-playraw-shadows-highlights-pair-evidence.json)

沿用[普通双图的既有研究环境](2026-12-03-rawmakase-warm-portraits.md#复现)。在素材目录按脚本登记保存两份 RAW 和 `sunhillow.pp3`。显影器为本机已校验的 5.13。以下输出目录应尚未存在。

```powershell
$base='outputs/adaptive-reference-20261113'
$root='experimental/adaptive-reference-20261113'
$driver="$root/probe_playraw_shadows_highlights_pair.py"
$cli=Get-ChildItem "$base/rawtherapee-sky-pair-v1/runtime" -Filter rawtherapee-cli.exe -Recurse | Select-Object -First 1 -ExpandProperty FullName
$py='.tools/adaptive-env/Scripts/python.exe'
& $py $driver prepare "$base/playraw-wedding-profile-20261204-a" $cli "$base/playraw-sh-recheck-input"
& $py $driver run "$base/playraw-sh-recheck-input" "$root/playraw-shadows-highlights-pair-regions.json" "$base/playraw-sh-recheck-outputs"
```
