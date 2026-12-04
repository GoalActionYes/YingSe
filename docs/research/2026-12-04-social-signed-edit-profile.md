
# 真实 Lightroom 导出含可识别的动作，官方信任清单未验证这批签发者

2026-12-04。12 张公开 JPEG 均包含与当前文件绑定的嵌入记录。一套旧临时信任配置可验证全部签发者。按两张发布前样片建立动作签名后，六张平台预设版本均识别正确，四张原图无误触。但固定版本的 C2PA 官方清单下，12 张均返回签发者未受信。按事前门槛，这批材料只用于开发对照，不进入自动调色或成片拟合。 [事前协议](../../experimental/adaptive-reference-20261113/social-signed-edit-profile-protocol.md) · [数值和文件摘要](2026-12-04-social-signed-edit-profile-evidence.json)

## 软件能从文件读出什么

前一轮测过的四组作者或编辑档案中，10 张早期、10 张后期 JPEG 都没有嵌入清单。本轮换用作者专门公开的 C2PA 样片，同一画面有发布前、Facebook、Telegram 和 X 四种来源，每种三张。作者先分享和下载，再对各平台版本应用 Lightroom 预设。六次命中检验的是同一画面经不同分享流程后再导出的动作是否一致。该结果无法估计日常素材中的覆盖率，也无法说明编辑后再上传还能保住记录。 [上一轮覆盖](2026-12-03-reference-signed-parent.md) · [公开样片和作者实验顺序](https://arxiv.org/html/2610.38639v1#S5)

| 验证配置 | 签名与 JPEG 摘要通过 | 软件确认签发者 | 可信预设命中 | 可信编辑前预览 |
| --- | ---: | ---: | ---: | ---: |
| 读取器默认信任配置 | 12／12 | 0／12 | 0／6 | 0／8 |
| 固定 C2PA 官方清单 | 12／12 | 0／12 | 0／6 | 0／8 |
| 固定旧临时根与用途配置 | 12／12 | 12／12 | 6／6 | 8／8 |

两种动作签名结果相同。一种保留 Lightroom 记录的操作名、数值和工具字段，另一种省略数值和工具字段。分别只在发布前的暖金、电影两张已知预设图上登记签名。原始文件的动作只声明打开文件，没有可用于上述分类的调色字段。通用逻辑对没有记录、签名冲突或陌生签名均不能触发。四份原图零误触仅限本组；即使一张文件只记录打开动作，也无法证明它此前从未被编辑。 [官方信任配置和旧临时配置](https://opensource.contentauthenticity.org/docs/c2patool/docs/usage/)

八张预设图都带有由打开动作明确引用的来源预览。预览为 192 × 256，在同尺寸下对同平台公开原图的平均误差为 1.59–1.70 RGB8，对编辑版为 19.98–28.38 RGB8，八张均满足来源一致性门槛。预览足以支持这个同源判断。后续仍需用不同场景核对真能迁移哪些颜色和明暗，尤其是局部肤色和亮中性色。所有读取均关闭远端清单和在线 OCSP 检查，未判断在线撤销状态，也未设置受信叶证书。

## 对成片和接续的影响

已有正常 13 号出片在两个室内人像目标上通过了这组素材的平台间一致性检查。该对照只测同款迁移是否随平台变化，尚无作者对这两张目标的人像标准成片，本轮也没有达到自动重放准入。保留既有成片供课堂演示平台一致性，并把签名样本用于验证读取行为。结束依赖这组旧签发样片的接入试验。只有取得由现行官方配置认可且跨不同拍摄场景的素材，才有依据另做普通双图成片对照；主要偏色问题、独立自然评价与视频验收仍待满足。 [既有真实成片和评价范围](2026-12-03-social-reference-preset.md)

## 验证与复跑

固定 12 个源文件的 Git blob 和长度，两次完整检查分别耗时 3.74 和 3.58 秒，正反序报告逐字节一致。独立用 Pillow 检查 12 个文件的 APP11 段，重编码移除签名的控制文件被拒绝。官方技术测试图的签名和文件绑定通过，改动文件图像摘要的控制被拒绝。另从单件回执复核 12 项预设匹配、8 项原图约束及 8 项来源预览。仅动作参数值变化时，完整签名跟随改变，部分签名保持；调整事件顺序和实例字段不影响两种签名。

继续使用既有隔离的 c2pa-python 0.39.0，原生 SDK 为 0.92.0。公开样片、签名、证书、预览和动作值原文均留本机。官方清单取 42,338 字节的固定文件，旧根和用途文件分别为 44,078 和 258 字节。对应 Git blob 为 7a21aec3f3f563c3da7dd673b5f844c84da3e5eb、5e59fcb65904ed40d7473e16ad25582b370ec315、f443f64dec7e9bb20a9a3c652f5dc22cbe56e498。来源和复跑时须查验 SHA-256。 [固定官方清单](https://github.com/c2pa-org/conformance-public/blob/dd91e6860a3328e400e9988bc6511915907ae43f/trust-list/C2PA-TRUST-LIST.pem) · [固定旧根](https://github.com/contentauth/verify-site/blob/a09c33de417c4ed8f6ab4c621f0f802168dc910f/static/trust/anchors.pem) · [证书用途](https://github.com/contentauth/verify-site/blob/a09c33de417c4ed8f6ab4c621f0f802168dc910f/static/trust/store.cfg)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$fixture = "$base/reference-signed-parent-source"
$env:PYTHONPATH = ".;$research;$fixture/site"
$python = '.tools/adaptive-env/Scripts/python.exe'
$source = "$base/social-reference-preset-source"
$trust = "$base/social-signed-profile-source-20261204"
$driver = "$research/probe_social_signed_edit_profile.py"
& $python $driver $source $trust $fixture "$base/social-signed-profile-recheck-a.json"
& $python $driver $source $trust $fixture "$base/social-signed-profile-recheck-b.json" --reverse
~~~

本机信任资料目录使用文件名 C2PA-TRUST-LIST.pem、interim-anchors.pem、interim-store.cfg。图片位置沿用平台稳定性试验的下载清单，官方正负样片沿用上一轮来源预览试验。无须额外训练或联网校验素材。
