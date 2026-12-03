# 文件谱系未能把十张参考 JPEG 连回其已知早期版本

两版同一照片的编辑差可以给调色提供有用信息。现有结构匹配在本机小图库中找对过原片，但遇到重拍和重新编码时仍需排除误触发。此次从普通参考 JPEG 读标准 XMP 文件谱系，检验导出后是否有足够的资源编号连接早期版本。十张参考在给定基准小库里均无匹配。结束在这些发布来源上用文件谱系自动选原片的做法。 [事前协议](../../experimental/adaptive-reference-20261113/reference-document-lineage-protocol.md) · [此前结构匹配的实图结果](2026-12-03-reference-original-library.md)

## 实际文件核对

引用关系采用 Adobe XMP 媒体管理定义，查看主描述的原始资源 ID 及 `DerivedFrom` 里直接声明的来源资源。字段可缺失，匹配时不用文件名、作者、日期、拍摄信息或颜色字段。每张参考的十个对比候选都来自同一冻结清单。分组用于复核覆盖范围。 [Adobe 媒体管理命名空间](https://developer.adobe.com/xmp/docs/xmp-namespaces/xmp-mm/) · [Adobe ResourceRef](https://developer.adobe.com/xmp/docs/xmp-namespaces/xmp-data-types/resource-ref/)

| 样例 | 已知同片版本对 | 较晚 JPEG 含标准 XMP | 正确匹配 | 错配 |
| --- | ---: | ---: | ---: | ---: |
| REPID 正 25 | 4 | 4 | 0 | 0 |
| Commons 作者历史 | 3 | 0 | 0 | 0 |
| 作者暖版对照 | 2 | 2 | 0 | 0 |
| 作者雪景编辑 | 1 | 1 | 0 | 0 |

四个含资源编号的较晚文件均来自 REPID。四张都没有和各自早期版共享可用的原始资源 ID，也没有含可连接到基准版的直接来源 ID。三个作者 JPEG 有 XMP，但仍缺本轮可用的连接字段。全部较早版均有标准包。十个同片版本及九十个错配均重算。没有命中时的零错配不提供准确率证据。 [文件与结果摘要](2026-12-03-reference-document-lineage-evidence.json)

合成控制证实主资源 ID、来源文档 ID、缺失和不相关资源都能按预设读出。仅重新编码并保留原资源编号仍可命中，说明有同源信息时还需要验证像素变化及对应关系后再考虑重放。当前没有进入出片、训练或软件接入。这次只覆盖 JPEG 的标准内嵌包及固定样例，来源旁车和图库并未纳入产品输入。所有 JPEG 与字段原值保留本机。

## 复现

两遍执行用时 0.25 和 0.23 秒，报告逐字节一致。从 Pillow 的解码包配合独立 XML 读取器复核 20 张 JPEG 和 100 个候选关系。结果 SHA-256 为 `fd9cb3961934d200d438d8d12580e53817d759c01028e04c5fd87bbfd72c14b9`。只需既有 Python 和 Pillow。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$script='experimental/adaptive-reference-20261113/probe_reference_document_lineage.py'
$manifest='experimental/adaptive-reference-20261113/reference-document-lineage-inputs.json'
& ./.tools/adaptive-env/Scripts/python.exe $script $base $manifest "$base/reference-document-lineage-new-a.json"
& ./.tools/adaptive-env/Scripts/python.exe $script $base $manifest "$base/reference-document-lineage-new-b.json"
~~~

文件位置及版本来自 [REPID 新目标](2026-12-03-repid-held-targets.md)、[Commons 作者成片](2026-12-02-commons-authored-portrait-replay.md)、[两组暖版选择](2026-12-02-warmer-author-choice.md)和[作者雪景](2026-11-30-playraw-snow-authored-warmth.md)。遵循原资料的本机研究使用范围。候选画质与产品验收继续按既定要求。
