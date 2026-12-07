# 线性 cICP PNG 导入修复进入独立课程候选

同一张参考图只更换线性颜色声明时，旧课程版的人像与白球服成片平均相差 23.38／20.03 RGB8。候选把 `cICP` 标记的全范围线性 BT.709 像素转换到 sRGB，原片旁路导出、正常预览和调色成片均与等色 sRGB 逐像素相同。 [本机前后对照](../../outputs/adaptive-reference-20261113/course-linear-cicp-20261207-a/comparison.png) · [独立候选与回退说明](https://github.com/GoalActionYes/YingSe/blob/2611e836146a83fc4bdce176fd617cd1f92ce9c2/docs/COURSE_LINEAR_CICP.md)

## 决策

PNG 允许用 `cICP` 表示原色、传递函数、矩阵和范围。现有解码已支持 sRGB／Display P3 的 `cICP` 和由 `gAMA` 表示的线性 sRGB。本轮只补 `01 08 00 01`，沿用现有线性到 sRGB 的 8 位查表。识别后以该明确标记为准，透明度、缓存指纹和原有位深限制继续用现有路径。先在未修改的 `b3c93d1` 通过正常 HTTP 上传、分析和导出复现，再增加针对显式声明优先级及透明度的测试。 [W3C cICP 规范](https://www.w3.org/TR/png/#cICP-chunk) · [ITU-T H.273 线性传递函数](https://www.itu.int/rec/dologin_pub.asp?id=T-REC-H.273-202407-I%21%21PDF-E&lang=e&type=items#page=15)

## 证据

- 两组照片在旧版的普通 sRGB 与传统线性 `gAMA` 已经逐像素相同。新候选的两种旧入口仍逐像素相同。新支持的 `cICP` 输入在成片、预览和强度 0% 的目标导出同样逐像素匹配。两轮结果以及提交后的再次复跑一致。
- 以同一参考的三种编码导出有声 MP4，每次完整解码 90 帧，RGB 和 PCM 哈希一致。透明参考固定分析通过认证，下载的三份 sRGB CUBE 逐字节一致。
- 通过 33 项课程测试及 92 项基础测试。此前视频模式增加了 `build_tag` 的显式参数，旧版一条 mock 断言仍使用旧入参，本候选同步了预期。历史证据用 FFmpeg 包在新工作树缺席，复用已核对哈希的本机包后完整基础测试通过，未改基础测试断言。
- 两套实际 Edge 回归检查了预览、播放时调强度、切点、撤销重做、项目恢复及导出。两批共 11 份比对文件与上一候选逐字节相同。分别调用旧版和新版的真实 16 号启动入口，均核对服务为视频颜色一致模式。启动脚本保持原实现。

上述验证覆盖两张开发照片的编码等价和现有工程回归。课程分支可独立启动和回退。普通跨场景自动迁移的画质、真实自然评价和运动视频仍待满足原门槛。

## 复现

复用[已有线性 PNG 环境](2026-12-07-course-linear-png.md#复现)和已登记的照片、透明参考与有声测试片。从研究工作树运行。单遍测试使用一个空目录，`--baseline` 可以跑旧版工程。样片、权重及导出文件保留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$course = 'C:/Users/HP/.codex/worktrees/course-linear-cicp/创新联合大作业'
$py = '.tools/adaptive-env/Scripts/python.exe'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 "$r/probe_course_linear_cicp.py" $b $course "$b/course-linear-cicp-$stamp"
~~~

[量化结果和验证文件身份](2026-12-07-course-linear-cicp-evidence.json)
