# 补充独立评估的 Flickr 照片来源

2026-12-04。当前保留了 37 张 Commons 原片，已有 18 个待核配对。原目标至少需要 30 个正式独立配对，仍缺自然拍摄来源、目标测区与风格证据。此次核验 Openverse 引用的 Flickr 照片。Openverse 只用于发现，原页对同一照片的许可和作者身份用于准入。第一批预检发现索引的 CC0 有时对应原页的 Public Domain Mark，且部分页面无可确认的开放许可。此类素材不进入取件。

## 固定筛选与保护

- 复用四个探索查询 `natural light portrait`、`outdoor portrait headshot`、`white wall living room`、`white wall office` 的已存响应及失败回执。补充单页查询 `window light portrait`、`studio portrait headshot`、`portrait outdoors daylight`、`white wall kitchen interior`、`white hallway interior`、`white gallery interior`。每个查询最多 20 项，限 Flickr、照片、JPEG、非敏感标记。API 明确限流即暂停该服务，不替换访问身份。
- 短边至少 600，长边不超过 2048。按查询排名和角色轮流检查，最多 60 个不同文件原页。同一作者最多两张进入原页核查，最终最多保留一张。原页 JSON-LD 中的直接媒体地址应与索引对应同一照片，限定 Flickr 公共图源。许可接受可核对的 CC BY、CC BY-SA 或 CC0。许可类型与索引不一致时退出该文件。已知开发精确照片号排除。已封存 Commons 同署名和已有近相似图片进一步排除。照片 ID、网页快照和逐图归属记录只保存在本机。
- 每张 JPEG 上限 2 MiB，最多检查 60 个，实际图片取件预算上限 64 MiB。建立获准清单后才请求照片。若源未给出 Content-Length，使用受限流读取，严格控制单文件与总字节。所有下载仅用于封存。1024 长边版本登记为上游发布 JPEG，保留拍摄源关联，不记为相机原片。
- 审核仅作技术解码、哈希、来源及排重。跨角色和跨来源对照使用与现有 Commons 分开的唯一照片，不加载调色模型、不看成片、不作选型。核对两遍清单，并用开发和封存指纹检查近重复。新增配对先记为待核，正式场景语义、测区和可用风格仍需验证。任一原页或资产请求若遇限流则保留已有进度、记录失败及 Retry-After。预算 15 至 25 分钟。
