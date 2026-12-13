"""Export public teaching examples through the loopback service and retain actual receipts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic, sleep
import urllib.error
import urllib.parse
import urllib.request


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, info):
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(info, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temp.replace(path)


class Client:
    def __init__(self, work, entry):
        self.work = work
        self.url = json.loads(entry.read_text(encoding="utf-8"))["url"]
        parsed = urllib.parse.urlparse(self.url)
        if parsed.scheme != "http" or parsed.hostname != "127.0.0.1":
            raise ValueError("需要本机课程服务")
        self.build = self.api("/api/health")["build"]
        self.log = work / "05-实验与核验" / "实际导出.json"
        self.data = json.loads(self.log.read_text(encoding="utf-8")) if self.log.exists() else {}

    def api(self, path, data=None, *, download=False, file=None):
        headers = {"Origin": self.url}
        if file is not None:
            headers.update({"X-Filename":urllib.parse.quote(file.name), "Content-Type":"application/octet-stream"})
            payload = file.read_bytes()
        elif data is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(data).encode()
        else:
            payload = None
        req = urllib.request.Request(self.url+path, data=payload, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=180) as stream:
                return stream.read() if download else json.load(stream)
        except urllib.error.HTTPError as e:
            raise ValueError(e.code, e.read().decode("utf-8")[:300]) from e

    def inputs(self, name):
        folder = self.work/"02-演示输入"/name
        files = [next((folder/part).glob("*.*")) for part in ("原片","参考")]
        self.name = name
        self.output = self.work/"03-成片与色表"/name
        self.output.mkdir(exist_ok=True, parents=True)
        started = monotonic()
        self.target, self.ref = [self.api("/api/media", file=path) for path in files]
        self.input_log = dict(target=digest(files[0]), reference=digest(files[1]),
                              import_seconds=monotonic()-started)
        print(name, "loaded", round(self.input_log["import_seconds"], 3))

    def analyze(self, strategy, expected):
        started = monotonic()
        mapping = self.api("/api/analyze", dict(target_id=self.target["id"], reference_id=self.ref["id"],
                                                time_seconds=0., auto_frame=True, strategy=strategy))
        elapsed = monotonic() - started
        self.mapping = mapping["mapping_id"]
        self.route = mapping["course"]["route"]
        if self.route != expected or mapping["fixed_cube_supported"] != (expected in ("aligned","tone")):
            raise ValueError(mapping["course"])
        if expected == "aligned" and not mapping["course"]["location"]["matched"]:
            raise ValueError("missing automatic match")
        started = monotonic()
        preview = self.api("/api/preview", dict(mapping_id=self.mapping, strength=1., interactive=True,
                                                include_basis=True))
        if not all(preview[k].startswith("data:image/png;base64,") for k in ("before","after")):
            raise ValueError("invalid preview")
        self.analysis = dict(analysis_seconds=elapsed, preview_seconds=monotonic()-started,
                             course=mapping["course"], analysis_time=mapping["analysis_time"])
        print("analyze", self.route, round(elapsed, 3), mapping["analysis_time"])

    def export(self, filename, *, strength=1., **options):
        kind = filename.split(".")[-1]
        path = self.output/filename
        key = path.relative_to(self.work).as_posix()
        if path.exists():
            row = self.data.get(key, {})
            if (row.get("sha256")==digest(path) and row.get("route")==self.route and
                    row.get("options")==options and row.get("strength")==strength and
                    row["inputs"]["target"]==self.input_log["target"] and
                    row["inputs"]["reference"]==self.input_log["reference"]):
                print("retained", filename)
                return
            raise FileExistsError(path)
        body = dict(mapping_id=self.mapping, media_id=self.target["id"], kind=kind, strength=strength, **options)
        started = monotonic()
        job = self.api("/api/export", body)
        while job["status"] in ("queued", "running"):
            if monotonic()-started > 900:
                raise TimeoutError(filename)
            sleep(.1)
            job = self.api("/api/jobs/"+job["id"])
        if job["status"]!="done":
            raise ValueError(job["error"])
        elapsed = monotonic()-started
        payload = self.api(job["result_url"], download=True)
        path.write_bytes(payload)
        saved = monotonic()-started
        report = self.api(job["report_url"])
        settings = report["settings"]
        if "output_metadata" in settings:
            settings["output_metadata"].pop("metadata_text", None)
        if settings["route"] != self.route:
            raise ValueError("wrong method on receipt")
        self.data[key] = dict(build=self.build, route=self.route, inputs=self.input_log, analysis=self.analysis,
                              export_seconds=elapsed, export_and_copy_seconds=saved, kind=kind,
                              options=options, strength=strength, settings=settings, bytes=len(payload),
                              sha256=digest(path))
        save(self.log, self.data)
        print(filename, round(elapsed, 3), len(payload), "bytes")


def example(app, index):
    if index == 1:
        app.inputs("01-码头帆船")
        app.analyze("spatial", "spatial")
        app.export("码头帆船_Kodak_分区_B03_0001_13号_V1.png")
        app.analyze("tone", "tone")
        app.export("码头帆船_Kodak_暖调_B03_0002_参考曲线_V1.png")
        app.export("tone-srgb.cube")
        app.export("tone-709.cube", cube_encoding="rec709-gamma24")
        manual = dict(strength=.73, adjustments={"basic":{"brightness":8, "temperature":-6},
                      "hsl":{"blue":[5,7,-3]}, "curves":{"rgb":[[0,0],[.4,.43],[1,1]]}})
        app.export("码头帆船_Kodak_微调_B03_0003_曲线和HSL_V1.png", **manual)
        app.export("manual-srgb.cube", **manual)
        app.export("manual-709.cube", cube_encoding="rec709-gamma24", **manual)
    elif index == 2:
        app.inputs("02-人像找帧")
        app.analyze("spatial", "aligned")
        app.export("fixed-srgb.cube")
        app.export("fixed-709.cube", cube_encoding="rec709-gamma24")
        app.export("成片-高质量.mp4", mp4_quality="fine")
        app.export("成片-标准.mp4", mp4_quality="standard")
        app.export("剪辑成片.mov")
    elif index == 3:
        app.inputs("03-原色反例")
        app.analyze("spatial","spatial")
        app.export("原色反例_BSDS_分区_B03_0004_13号_V1.png")
        app.analyze("tone","tone")
        app.export("原色反例_BSDS_曲线_B03_0005_错误调色_V1.png")
    elif index == 4:
        app.inputs("04-电影片段")
        app.analyze("spatial", "aligned")
        app.export("fixed-srgb.cube")
        app.export("fixed-709.cube", cube_encoding="rec709-gamma24")
        app.export("成片-高质量.mp4", mp4_quality="fine")
        app.export("剪辑成片.mov")
    elif index == 7:
        app.inputs("07-海滩")
        app.analyze("spatial","spatial")
        app.export("海滩_Kodak_分区_B03_0006_13号_V1.png")
        app.analyze("tone","tone")
        app.export("海滩_Kodak_胶片_B03_0007_参考曲线_V1.png")
        app.export("tone-srgb.cube")
        app.export("tone-709.cube", cube_encoding="rec709-gamma24")
    elif index in (5,6):
        app.inputs("05-跨镜头切换" if index == 5 else "06-原比例切镜")
        app.analyze("tone", "tone")
        app.export("tone-srgb.cube")
        app.export("参考曲线-高质量.mp4", mp4_quality="fine")
        if index == 5:
            try:
                app.export("参考曲线-剪辑.mov")
            except ValueError as exc:
                if "方形像素" not in str(exc):
                    raise
                save(app.work/"05-实验与核验"/"非方形像素拒绝.json",
                     dict(case="05", size=[768,320], sample_aspect_ratio=[800,801],
                          kind="mov", status="error", error=str(exc)))
            else:
                raise AssertionError("Non-square sample passed the editing gate")
            return
        app.export("参考曲线-剪辑.mov")
        app.analyze("spatial", "spatial")
        app.export("分区-高质量.mp4", mp4_quality="fine")
        # Marks are supplied only for the separate manual-cut regression.
        app.export("分区-手标切镜.mov", video_cut_frames=[83, 138])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("examples", nargs="*", type=int, default=None)
    args = parser.parse_args()
    if args.examples and any(i not in range(1,8) for i in args.examples):
        parser.error("examples should be in 1..7")
    app = Client(args.folder, args.session)
    for index in (args.examples or range(1,8)):
        example(app,index)


if __name__ == "__main__":
    main()
