import importlib.util
import importlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import numpy as np
from PIL import Image
from test_spatial_store import FakeEngine


class SpatialJobTests(unittest.TestCase):
    def test_enhanced_video_gets_an_independent_relative_cut_state(self):
        from spatial_jobs import SpatialJobs
        from spatial_store import SpatialStore
        with tempfile.TemporaryDirectory() as folder:
            store=SpatialStore(Path(folder),FakeEngine(),identity_tag='test')
            self.assertIsNone(SpatialJobs(store).temporal_state())
            manager=SpatialJobs(store,temporal=True);first=manager.temporal_state();second=manager.temporal_state()
            self.assertIsNot(first,second);self.assertTrue(first.relative_cut)
            self.assertEqual(first.settings()['relative_threshold'],.85)

    def test_zero_png_export_and_cube_rejection(self):
        self.assertIsNotNone(importlib.util.find_spec('spatial_jobs'))
        api=importlib.import_module('spatial_jobs');from spatial_store import SpatialStore
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);path=root/'source.png';pixels=np.random.default_rng(7).integers(0,256,(31,47,3),dtype=np.uint8);Image.fromarray(pixels).save(path)
            store=SpatialStore(root/'data',FakeEngine(),identity_tag='test');media=store.add_media(path);mapping=store.analyze(media['id'],media['id'])
            manager=api.SpatialJobs(store)
            with self.assertRaises(ValueError):manager.start_export(mapping['id'],media['id'],1,'cube')
            job=manager.start_export(mapping['id'],media['id'],0,'png');deadline=time.monotonic()+8
            while manager.get_job(job)['status'] in ['queued','running'] and time.monotonic()<deadline:time.sleep(.02)
            self.assertEqual(manager.get_job(job)['status'],'done')
            with Image.open(manager.result_file(job)) as image:np.testing.assert_array_equal(np.array(image),pixels)

    def test_manual_cuts_follow_the_selected_export_and_round_trip(self):
        from aligned_spatial import PreparedAligned
        from reference_color_app.media import ffmpeg_path
        from spatial_render import PreparedSpatial
        from spatial_workbench import make_spatial_workbench
        from temporal_grid import TemporalGrid

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            video = root / 'target.mp4'
            subprocess.run(
                [str(ffmpeg_path()), '-v', 'error', '-f', 'lavfi', '-i',
                 'color=c=indianred:s=48x32:r=30', '-frames:v', '12',
                 '-c:v', 'libx264', video],
                check=True, timeout=15,
            )
            guide = root / 'ref.png'
            Image.new('RGB', (48, 32), (20, 30, 40)).save(guide)
            server = make_spatial_workbench(root / 'data', engine=FakeEngine(), enhanced=True)
            target, reference = (server.store.add_media(path)['id'] for path in (video, guide))
            mapping = server.store.analyze(target, reference)['id']
            url = f'http://127.0.0.1:{server.server_port}'
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()

            def api(path, payload=None):
                kwargs = {} if payload is None else {
                    'data': json.dumps(payload).encode(), 'headers': {'Content-Type': 'application/json'},
                }
                with urlopen(Request(url + '/api/' + path, **kwargs), timeout=8) as response:
                    return json.load(response)

            def wait(identifier):
                until = time.monotonic() + 15
                while time.monotonic() < until:
                    job = api('jobs/' + identifier)
                    if job['status'] not in ('queued', 'running'):
                        return job
                    time.sleep(.02)
                self.fail('Video did not finish')

            try:
                base = dict(mapping_id=mapping, media_id=target, strength=.8, kind='mp4')
                project = {key: base[key] for key in ('mapping_id', 'strength')}
                api('projects', dict(project, output_settings={'kind': 'mp4'}))
                self.assertNotIn('video_cut_frames', api('projects/latest')['output_settings'])
                api('projects', dict(project, output_settings={'kind': 'mp4', 'video_cut_frames': [7, 4, 4]}))
                self.assertEqual(api('projects/latest')['output_settings']['video_cut_frames'], [4, 7])

                for invalid in ([True], [1.5], [0], [-1], '4'):
                    with self.subTest(invalid=invalid), self.assertRaises(HTTPError) as error:
                        api('export', dict(base, video_cut_frames=invalid))
                    with error.exception as response:
                        self.assertEqual(response.code, 400)

                resets = []
                original = TemporalGrid.smooth

                def inspect(state, prepared, rgb):
                    result = original(state, prepared, rgb)
                    resets.append(result.diagnostics['temporal_reset_reason'])
                    return result

                with patch.object(TemporalGrid, 'smooth', inspect), patch.object(PreparedSpatial, 'apply', side_effect=lambda rgb, _: rgb):
                    job = wait(api('export', dict(base, video_cut_frames=[7, 4, 4]))['id'])
                self.assertEqual(job['status'], 'done', job.get('error'))
                self.assertEqual(job['settings']['video_cut_frames_applied'], [4, 7])
                self.assertEqual([i for i, reason in enumerate(resets) if reason is not None], [0, 4, 7])

                zero = wait(api('export', dict(base, strength=0, video_cut_frames=[4]))['id'])
                self.assertEqual(zero['settings']['video_cut_frames_applied'], [])

                fixed = PreparedAligned(server.store.engine, None, {}, server.store.get_mapping(mapping))
                with patch.object(server.store, 'get_prepared', return_value=fixed):
                    fixed_job = wait(api('export', dict(base, video_cut_frames=[4]))['id'])
                self.assertEqual(fixed_job['status'], 'done', fixed_job.get('error'))
                self.assertIsNone(fixed_job['settings']['temporal'])
                self.assertEqual(fixed_job['settings']['video_cut_frames_applied'], [])

                with patch.object(PreparedSpatial, 'apply', side_effect=lambda rgb, _: rgb):
                    preview = wait(api('video-strength-preview', {
                        'mapping_id': mapping, 'media_id': target, 'video_cut_frames': [4],
                    })['id'])
                self.assertEqual(preview['status'], 'done', preview.get('error'))
                self.assertEqual(preview['settings']['output_metadata']['width'], 96)
                self.assertEqual(preview['settings']['preview_panel_width'], 48)
                self.assertEqual(preview['settings']['frames'], 12)
                self.assertEqual(preview['settings']['video_cut_frames_applied'], [4])

                with patch.object(PreparedSpatial, 'apply', side_effect=lambda rgb, _: rgb):
                    invalid_job = wait(api('export', dict(base, video_cut_frames=[12]))['id'])
                self.assertEqual(invalid_job['status'], 'error')
                self.assertIsNone(invalid_job.get('result_url'))
            finally:
                server.shutdown()
                server.server_close()
                worker.join(timeout=3)


if __name__=='__main__':unittest.main()
