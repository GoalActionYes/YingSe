# 人像与室内保留素材的来源预检

已在本机封存 **21 个人像来源代理组和 9 个室内来源代理组** 的名单。该名单保留 Commons 页面、拍摄日期声明、版本 SHA-1、文件大小、署名和许可。可以用来准备新的受控调色对照。现有记录尚须核实原始拍摄归属、像素近重复、人物和白墙测区。21 和 9 是来源代理组数，正式独立测试配对尚未组成。 [预先协议](../../experimental/adaptive-reference-20261113/commons-portrait-reserve-protocol.md)

## 人像来源

从 2026 年女性和男性肖像两个直接文件分类取得四页元数据。165 条唯一记录中，54 条通过拍摄日期、尺寸、许可、署名及声明版本筛查。把同署名同月、相同归一标题或相同文件 SHA-1 相连后剩 21 组，涉及 15 位不同署名作者。代表文件共 66,201,251 字节。按署名和许可记录，17 个代表为 CC BY-SA 4.0，4 个为 CC BY 4.0。 [女性肖像分类](https://commons.wikimedia.org/wiki/Category:2026_portrait_photographs_of_women) · [男性肖像分类](https://commons.wikimedia.org/wiki/Category:2026_portrait_photographs_of_men)

## 室内与浅色区域来源

按原来的日期、尺寸和许可条件，从白色建筑室内和 2026 年店铺室内两个直接分类取得四页。149 条唯一记录中，39 条通过元数据筛选，合成 9 个来源代理组。代表文件共 37,721,708 字节。7 个代表为 CC BY 4.0，2 个为 CC BY-SA 2.0。建筑分类提供了找白墙和浅色物体的入口，能否作为白墙或无人负例仍需照片级准入。 [白色建筑室内分类](https://commons.wikimedia.org/wiki/Category:White_interiors_of_buildings) · [2026 年店铺室内分类](https://commons.wikimedia.org/wiki/Category:Shop_interiors_in_2026)

## 排重与保留范围

从冻结提交 `9da6b4f` 检索开发文档、源码及测试中的 SHA-1 和文件名。两组均未发现精确命中。对两份候选名单另核对页面 ID、SHA-1、同署名同月及归一标题，未发现跨名单代理冲突。同一场活动的其他日期、不同标题、不同作者及裁切等关系仍须单独核查。Commons 日期字段是条目提供的拍摄日期，最终应结合原件与来源说明核验。 [既有保留集复核](2026-11-30-sealed-image-provenance.md) · [许可使用说明](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia)

八页共 586,409 字节，只获取 API 文本，名单和快照留本机。正式图片、真实作者的调色前后对照、人类评价和视频门槛均按原要求执行。这批可加入未来的固定配方技术检查，其中 21 个是人像候选，9 个是室内候选。正式配对需固定参考及目标的不同来源，并另核是否具备足够的肤色或浅色测区。 [完整画质验收门槛](2026-11-13-adaptive-reference-start.md)

## 复现

快照分别为本机 `commons-portrait-reserve-20261203` 和 `commons-interior-reserve-20261203`。从 MediaWiki `action=query`、`generator=categorymembers`、`gcmtype=file`、`gcmlimit=50`、`prop=imageinfo` 取得直接文件。请求字段为 `sha1|timestamp|size|mime|url|extmetadata`。扩展字段限制为 `DateTimeOriginal|Artist|Credit|LicenseShortName|LicenseUrl|Restrictions|Categories`，语言为 `en`。按 `gcmcontinue` 续页，将原始响应作 `page-*.json` 保存，新抓取结果可能随发布修订变化。具体页哈希见数值摘要。 [MediaWiki Imageinfo 文档](https://www.mediawiki.org/wiki/API:Imageinfo) · [冻结数值摘要](2026-12-03-commons-reserve-intake-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$script='experimental/adaptive-reference-20261113/audit_commons_portrait_reserve.py'
$revision='9da6b4f2a5afbfd1445fad38b3bdf20ea001081f'
& ./.tools/adaptive-env/Scripts/python.exe $script "$base/commons-portrait-reserve-20261203" $revision "$base/commons-portrait-reserve-check"
& ./.tools/adaptive-env/Scripts/python.exe $script "$base/commons-interior-reserve-20261203" $revision "$base/commons-interior-reserve-check"
~~~

两套分别重复生成列表及摘要，逐文件一致。独立从快照复核 314 条文件身份、93 条候选、30 个代理组代表和各组文件大小，并重算两表的重叠。照片取件数和推理次数均为零。发布摘要 SHA-256 为 `0b57ce8f789021b2d623e097430903d2bd1f627fa597a1637a941a87e7adce13`。
