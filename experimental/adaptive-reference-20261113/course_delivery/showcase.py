"""Render the offline showcase from frozen exports. No model or user projects involved."""
from pathlib import Path
import argparse
import subprocess
from PIL import Image, ImageDraw, ImageFont, ImageOps
from verify_exports import PRORES

INK = "#171719"
TEXT = "#f6f2ed"
MUTED = "#bcbab9"
ACCENT = "#ffad78"
RATE = 24
SIZE = (1920, 1080)
MOVIE = "映色_实拍演示_32秒.mp4"


def face(size, bold=False):
    return ImageFont.truetype("msyhbd.ttc" if bold else "msyh.ttc", size)


def still(path):
    with Image.open(path) as im:
        return im.convert("RGB")


def fit(image, size):
    return ImageOps.pad(image, size, method=Image.Resampling.LANCZOS, color="#101012")


def frames(ff, path, graded=False):
    cmd = [ff, "-v", "error", "-nostdin", "-threads", "3", "-i", path, "-vf",
           PRORES if graded else "format=rgb24", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            while True:
                raw = proc.stdout.read(1280*534*3)
                if not raw:
                    break
                yield Image.frombytes("RGB", (1280,534), raw)
        finally:
            proc.stdout.close()
        if proc.wait():
            raise RuntimeError(path)


def sheet(index, heading, mode, caption, ref, credit):
    image = Image.new("RGB", SIZE, INK)
    draw = ImageDraw.Draw(image)
    draw.text((64,43), "映色   YINGSE", TEXT, font=face(33, True))
    draw.text((1852,47), f"0{index}   /   05", ACCENT, font=face(29, True), anchor="rt")
    draw.line((64,112,1856,112), "#434346", 2)
    draw.text((64,148), heading, TEXT, font=face(49, True))
    draw.text((64,251), "原片", MUTED, font=face(28))
    draw.text((977,251), mode, ACCENT, font=face(28, True))
    image.paste(fit(ref, (252,168)), (64,873))
    draw.text((350,883), "参考图", ACCENT, font=face(24))
    draw.text((350,928), caption, TEXT, font=face(31))
    draw.text((350,1003), credit, MUTED, font=face(21))
    return image


def build(root, ff, dest):
    dest.mkdir(exist_ok=True, parents=True)
    gallery = root/"04-全部对照/原尺寸"
    path = dest/MOVIE
    if path.exists():
        raise FileExistsError(path)
    work = path.with_suffix(".part.mp4")
    args = [ff, "-v","error","-nostdin","-n","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080",
            "-r","24","-i","-","-an","-vf","scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
            "-c:v","libx264","-threads","6","-preset","veryfast","-crf","16","-colorspace","bt709",
            "-color_primaries","bt709","-color_trc","iec61966-2-1","-movflags","+faststart",work]
    total = 0
    with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
        def send(page, count=1):
            nonlocal total
            raw = page.tobytes()
            for _ in range(count):
                encoder.stdin.write(raw)
            total += count

        photos = [
            ("T18","夜曲   /   冷暖迁移","冷蓝室内映入琴房，留意琴键与侧脸的变化。","FiveK   ·   电影风格参考   /   视觉示例，无标准答案",5),
            ("T25","潮汐   /   逆光层次","把街头逆光带到海面，观察浪花与剪影。","FiveK   ·   电影风格参考   /   视觉示例，无标准答案",5),
            ("T11","羽色   /   低饱和迁移","借用赛场的低饱和风格，观察红黄羽毛与绿叶。","Kodak   ·   开发样例 T11   /   智能分区与核验图的 RGB 平均绝对误差为 9.39",6)]
        for i,(key,title,caption,credit,seconds) in enumerate(photos,1):
            folder = gallery/key
            page = sheet(i,title,"映色   /   智能分区  100%",caption,still(folder/"reference.png"),credit)
            for x,name in [(64,"original"),(977,"tuned")]:
                page.paste(fit(still(folder/(name+".png")),(879,550)),(x,301))
            send(page, seconds*RATE)
            print(key, flush=True)
        for i,folder,grade,title,mode,caption,key,poster in [
            (4,"06-原比例切镜","参考曲线-剪辑.mov","暮色   /   跨镜头调色","统一风格","同一张晚霞参考贯穿切镜。比较人物、天空与城市暗部。","sunset",78),
            (5,"04-电影片段","剪辑成片.mov","桥上   /   自动找帧","同帧还原","找到原视频第 3.375 秒的画面，把参考帧的暖调应用到整段。","movie",102)]:
            src = root/"02-演示输入"/folder
            ref = still(next((src/"参考").glob("*.png")))
            page = sheet(i,title,"映色   /   "+mode,caption,ref,
                         "Tears of Steel   ·   Blender Foundation   ·   CC BY 3.0   /   原片与实际导出同步播放")
            raw = frames(ff,next((src/"原片").glob("*.mp4")))
            result = frames(ff,root/"03-成片与色表"/folder/grade,True)
            count = 0
            for j,(before,after) in enumerate(zip(raw,result,strict=True)):
                if j == poster:
                    before.resize((640,267),Image.Resampling.LANCZOS).save(dest/(key+".jpg"),quality=94)
                for x,im in [(64,before),(977,after)]:
                    page.paste(im.resize((879,367),Image.Resampling.LANCZOS),(x,390))
                send(page)
                count += 1
            assert count == RATE*8
            print(key,count,flush=True)
        encoder.stdin.close()
        if encoder.wait() or total != RATE*32:
            raise RuntimeError("Unexpected output length")
    portrait = root/"02-演示输入/02-人像找帧/原片/target.mp4"
    subprocess.run([ff,"-v","error","-nostdin","-n","-ss","1.4","-i",portrait,
                    "-frames:v","1","-q:v","2",dest/"person.jpg"],check=True)
    subprocess.run([ff,"-v","error","-xerror","-i",work,"-f","null","-"],check=True)
    work.replace(path)
    print(path,total,path.stat().st_size)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    for arg in ["root","ffmpeg","dest"]:
        parser.add_argument(arg,type=Path)
    a=parser.parse_args()
    build(a.root,a.ffmpeg,a.dest)
