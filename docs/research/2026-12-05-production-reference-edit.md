# Lightroom 公开成片的编辑记录和作用范围

四份作者公开 JPEG 均可在本机核对内嵌签名和成片摘要，并通过打开动作找到前图预览。两组已知使用局部编辑的内容均包含蒙版动作，阴影调整项都有数值，但单项动作没有指出它属于哪个选区。当前冻结的 C2PA 官方列表对这四份的签发信任结果均为 `signingCredential.untrusted`。四份均未达到自动重放的事前条件。 [事前条件](../../experimental/adaptive-reference-20261113/production-reference-edit-protocol.md) · [文件身份与完整数值](2026-12-05-production-reference-edit-evidence.json)

| 公开文件 | 声明关联的前图预览 | 记录的颜色动作 | 作用范围检查 |
| --- | --- | ---: | --- |
| `lane.jpg` | 1,024 × 771 | 3 | 曝光和阴影有数值，另有蒙版标记、绘制和裁切。作者确认阴影来自局部线性渐变。 |
| `TXT55648.jpg` | 256 × 171 | 7 | 有曝光、对比度、饱和度等数值及裁切记录。未见能够确认所有颜色动作都是全局的标记。 |
| `TXT55638.jpg` | 171 × 256 | 0 | 活动清单只记录打开。与下一行同属一个内容组。 |
| `TXT55638-good.jpg` | 171 × 256 | 3 | 去雾和阴影有数值，另有蒙版标记、绘制和裁切。作者确认用了天空和主体选区。 |

场景里同时存在多项操作。两份局部编辑中，即使程序能读到 `Shadows2012` 数值，单靠这个滑杆名称也无法确定应修改目标的什么位置。街巷前图预览比此前测试的湖景预览大，但留有裁切、局部编辑范围和信任缺口。建筑图两次发布的前图同样为 171 × 256，哈希不同，本轮未把它们认作同一个原件。现有证据只够说明文件携带了部分编辑信息，尚无画质收益证据。研究在重放前结束。 [作者的街巷渐变和裁切](https://www.tbray.org/ongoing/When/202x/2024/10/29/Lane-Provenance) · [海边长曝光](https://www.tbray.org/ongoing/When/202x/2025/06/17/More-C2PA) · [作者的建筑局部处理](https://www.tbray.org/ongoing/When/202x/2025/09/18/C2PA-Investigations)

前图关联检查同时覆盖旧版单数 `ingredient` 与后来的复数 `ingredients` 形式，仍要求打开动作唯一关联 `parentOf`。两次复验改变了读取顺序，结果字节一致。正常 Adobe 测试图通过；修改过图像数据的测试图报 `assertion.dataHash.mismatch`。工作台现有 4 项测试通过。SDK 报告版本为 0.92.0。课程软件沿用已有路径，无新增训练或视频验证。 [校验与原件脚本](../../experimental/adaptive-reference-20261113/probe_production_reference_edit.py) · [官方信任列表固定版本](https://github.com/c2pa-org/conformance-public/blob/dd91e6860a3328e400e9988bc6511915907ae43f/trust-list/C2PA-TRUST-LIST.pem)

## 本机复现

复用现有的 Python、Pillow、NumPy、C2PA SDK、官方信任列表和 Adobe 对照图。作者原件由脚本按长度和 SHA-256 校验。Tim Bray 的原件仅作本机非商业课程研究。仅第一次复现需要 `--fetch`，后续验证在本机完成。 [Tim Bray 的作品许可](https://www.tbray.org/ongoing/misc/Copyright)

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$source = "$b/production-reference-edit-20261205"
$fixtures = "$b/reference-signed-parent-source"
$trust = "$b/social-signed-profile-source-20261204/C2PA-TRUST-LIST.pem"
$env:PYTHONPATH = ".;$r;$fixtures/site;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_production_reference_edit.py" $source $trust $fixtures "$source/final-a.json" --fetch
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_production_reference_edit.py" $source $trust $fixtures "$source/final-b.json" --reverse
Get-FileHash -LiteralPath "$source/final-a.json", "$source/final-b.json"
~~~
