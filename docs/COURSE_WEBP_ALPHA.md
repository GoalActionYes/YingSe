# 映色课程候选修复透明 WebP 参考偏色

旧课程版会将 WebP 参考透明区存储的 RGB 纳入取色。两份参考的可见颜色和透明度逐像素相同，只改变全透明区域的隐藏 RGB，旧版就能把人脸和背景染成不同颜色。候选在处理 WebP 参考时使用已验证的透明度取样。 [前后成片对照](<E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113/course-webp-alpha-verified-20261207-a/webp-alpha-comparison.png>) · [WebP 格式规范](https://www.rfc-editor.org/rfc/rfc9649.html)

| 实际预览和 PNG 对照 | 旧课程版成片差 | 修复后成片差 | 改变可见色后的成片差 |
| --- | ---: | ---: | ---: |
| 室外人像 | 42.30 | 0.00 | 12.62 |
| 浅背景人像 | 42.33 | 0.00 | 17.06 |

单位为 RGB8 平均绝对差。使用 80% 调色强度和默认微调。两份 WebP 由现有 PNG 参考无损编码，重读证明可见和半透明像素均一致，只有全透明像素内的 RGB 实际不同。修复后的成片及分析网格与对应 PNG 参考逐字节一致。WebP 作为目标时沿用原有解码。已有 ICC、cICP 和透明 PNG 回归继续适用。 [测试协议](../experimental/adaptive-reference-20261113/webp-reference-alpha-protocol.md) · [逐项数值与 SHA-256](research/2026-12-07-course-webp-alpha-evidence.json)

## 回归和导出

- 同组两份 WebP 参考导出的有声 MP4 逐字节一致，完整解码的 90 帧和 PCM 音频也一致。同画面带透明孔洞时，固定 CUBE 通过可见区认证，且与同内容 PNG 导出的 CUBE 一致。
- 两次候选 WebP 复跑的 21 份素材与导出、以及数值回执逐字节一致。同一环境重跑上一个课程版和本候选时，另有 21 份 PNG 路径文件逐字节一致。更早的归档中，一份不透明 PNG 的成片平均差为 0.031 RGB8。同条件重跑时无法复现这份差异。
- 浏览器中的预览、调整、撤销重做和恢复项目通过实测。七份下载与上一课程版逐字节一致，包含 PNG、有声 MP4、ProRes MOV，以及图片和视频两种编码的 CUBE。
- 基础回归 92 项、空间与导出回归 33 项通过。新工作树首次运行缺少本机基准素材，接入后重跑。一次基础回归遇到 Windows 测试连接中止，单独复跑通过。
- 候选启动和停止已实际验证。视频和 CUBE 对照检验透明参考支持，跨场景整体画质仍待独立评估。

普通 CUBE 只保存一套全局颜色映射。空间调色使用渲染后 PNG、MP4 或 ProRes 交接。 [固定 CUBE 和剪辑交接说明](OLD13_COURSE_CUBE_HANDOFF.md)

## 启动与回退

打开[课程候选启动器](../00-从这里开始/15-打开映色课程版.cmd)。新工作树沿用本机已有 Python、FFmpeg 和同一课程权重，独立保存服务数据。需要回退时，关闭此候选，从[上一版启动入口](<C:/Users/HP/.codex/worktrees/course-png-cicp/创新联合大作业/00-从这里开始/15-打开映色课程版.cmd>)打开即可。

## 复验

在候选工作树中使用既有课程环境，并复用先前 PNG 回归的本机素材。反序复跑使用新目录并加 `--reverse`。原始照片、完整对照图及视频留在本机。

~~~powershell
$b = 'E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/verify_irregular_alpha.py" $b "$b/webp-alpha-repro" --reference-format webp --extra-exports
& $py -X utf8 -m unittest -q test_reference_alpha test_png_cicp test_spatial_store test_spatial_jobs test_spatial_restore test_spatial_video_finish test_aligned_spatial
~~~
