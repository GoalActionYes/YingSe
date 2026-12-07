import io
import json
import unittest
from contextlib import nullcontext, redirect_stdout
from tempfile import TemporaryDirectory
from unittest.mock import call, patch
from urllib.error import HTTPError
import launch_spatial_workbench as launcher
import hashlib
from pathlib import Path


class Response:
    def __init__(self,value):self.value=value
    def __enter__(self):return io.StringIO(json.dumps(self.value))
    def __exit__(self,*args):pass


class SpatialLauncherTests(unittest.TestCase):
    def test_only_matching_service_is_reused(self):
        record=dict(url='http://127.0.0.1:12345',pid=80,token='test')
        health=dict(app='spatial-reference-workbench',pid=80,instance=hashlib.sha256(str(launcher.DATA.resolve()).encode()).hexdigest(),build='test-build')
        with patch.object(launcher,'saved_session',return_value=record):
            with patch.object(launcher,'urlopen',return_value=Response(health)):self.assertEqual(launcher.probe()['build'],'test-build')
            for key,value in [('app','unrelated'),('pid',81),('instance','wrong-root')]:
                with patch.object(launcher,'urlopen',return_value=Response(dict(health,**{key:value}))):self.assertIsNone(launcher.probe())

    def test_active_export_stop_error_is_readable(self):
        error=HTTPError('http://127.0.0.1:12345/api/stop',409,'Conflict',{},io.BytesIO(json.dumps({'error':'仍有导出任务'}).encode()))
        with patch.object(launcher,'urlopen',side_effect=error):
            with self.assertRaisesRegex(RuntimeError,'仍有导出任务'):launcher.stop_owned(dict(url='http://127.0.0.1:12345',token='test'))

    def test_enhanced_reuse_requires_both_its_root_and_variant(self):
        root=Path('isolated-enhanced');record=dict(url='http://127.0.0.1:12345',pid=80,token='test')
        health=dict(app='spatial-reference-workbench',pid=80,variant='multiref-temporal-v1',instance=hashlib.sha256(str(root.resolve()).encode()).hexdigest(),build='new-build')
        with patch.object(launcher,'saved_session',return_value=record):
            with patch.object(launcher,'urlopen',return_value=Response(health)):self.assertEqual(launcher.probe(root,True)['build'],'new-build')
            with patch.object(launcher,'urlopen',return_value=Response(dict(health,variant='app8'))):self.assertIsNone(launcher.probe(root,True))


    def test_monochrome_launch_uses_its_own_directory_and_server_flag(self):
        record = {"url": "http://127.0.0.1:12345", "pid": 80, "token": "test"}
        with TemporaryDirectory() as temp:
            root = Path(temp) / "spatial-monochrome-reference"
            root.mkdir()
            with (
                patch.object(launcher, "MONOCHROME_DATA", root, create=True),
                patch.object(launcher.sys, "argv", ["launcher", "--monochrome-reference", "--check"]),
                patch.object(launcher, "probe", side_effect=[None, record]) as probe,
                patch.object(launcher, "saved_session", return_value=None),
                patch.object(launcher.subprocess, "Popen") as popen,
                patch.object(launcher.webbrowser, "open") as open_browser,
                redirect_stdout(io.StringIO()) as stdout,
            ):
                popen.return_value.pid = 80
                launcher.main()
            command = popen.call_args.args[0]
            self.assertEqual(command[2:], ["--data-dir", str(root), "--monochrome-reference"])
            self.assertEqual(probe.call_args_list, [call(root, True), call(root, True)])
            self.assertEqual(stdout.getvalue().strip(), record["url"])
            self.assertFalse((root / "starting.json").exists())
            open_browser.assert_not_called()

    def test_monochrome_reuses_only_its_build_and_opens_browser(self):
        root = Path("isolated-monochrome")
        record = {"url": "http://127.0.0.1:12345", "pid": 80, "token": "test", "build": "mono-build"}
        with (
            patch.object(launcher, "MONOCHROME_DATA", root, create=True),
            patch.object(launcher.sys, "argv", ["launcher", "--monochrome-reference"]),
            patch.object(launcher, "startup_lock", return_value=nullcontext()),
            patch.object(launcher, "probe", return_value=record) as probe,
            patch.object(launcher, "saved_session", return_value=record),
            patch.object(launcher, "build_tag", return_value="mono-build") as build,
            patch.object(launcher, "stop_owned") as stop,
            patch.object(launcher.subprocess, "Popen") as popen,
            patch.object(launcher.webbrowser, "open") as open_browser,
            redirect_stdout(io.StringIO()),
        ):
            launcher.main()
        probe.assert_called_once_with(root, True)
        build.assert_called_once_with(True, monochrome_reference=True, consistent_video_colors=False)
        stop.assert_not_called()
        popen.assert_not_called()
        open_browser.assert_called_once_with(record["url"])


if __name__=='__main__':unittest.main()
