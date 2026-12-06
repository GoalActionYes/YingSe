from pathlib import Path
import json
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

from reference_color_app.media import ffmpeg_path
from spatial_workbench import make_spatial_workbench
from test_spatial_store import FakeEngine


class SpatialCubeExportTests(unittest.TestCase):
    def test_fixed_only_cube_job_and_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            engine = FakeEngine()
            engine.profile = 'multiref-v1'
            server = make_spatial_workbench(root / 'app', engine=engine, enhanced=True, monochrome_reference=True)
            rng = np.random.default_rng(4)
            source_pixels = rng.integers(30, 210, (64, 64, 3), dtype=np.uint8)
            sources = (
                source_pixels,
                (source_pixels.astype(np.int16) + [10, 2, -9]).astype(np.uint8),
                np.roll(source_pixels, 3, axis=1),
                np.repeat(np.rint(source_pixels @ np.array([.299, .587, .114])).astype(np.uint8)[..., None], 3, axis=-1),
            )
            ids = []
            for index, pixels in enumerate(sources):
                path = root / f'{index}.png'
                Image.fromarray(pixels).save(path)
                ids.append(server.store.add_media(path)['id'])
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            address = f'http://127.0.0.1:{server.server_port}/api/'

            def api(path, data=None):
                request = Request(address + path, data=None if data is None else json.dumps(data).encode(),
                                  headers={'Content-Type': 'application/json'})
                with urlopen(request, timeout=15) as response:
                    body = response.read()
                    return json.loads(body) if 'application/json' in response.headers['Content-Type'] else body

            def analyze(reference):
                return api('analyze', {'target_id': ids[0], 'reference_id': reference})

            def rejected(path, data):
                with self.assertRaises(HTTPError) as error:
                    api(path, data)
                self.assertEqual(error.exception.code, 400)
                error.exception.close()

            try:
                aligned = analyze(ids[1])
                unrelated = analyze(ids[2])
                self.assertTrue(aligned['fixed_cube_supported'])
                self.assertFalse(unrelated['fixed_cube_supported'])
                monochrome = analyze(ids[3])
                self.assertFalse(monochrome['fixed_cube_supported'])
                record = server.store.get_mapping_record(monochrome['mapping_id'])
                self.assertTrue(record['diagnostics']['certified_aligned']['accepted'])
                settings = {'basic': {'brightness': 15}, 'curves': {'rgb': [[0, 0], [.4, .46], [1, 1]]}}
                form = {'kind': 'cube', 'mapping_id': aligned['mapping_id'], 'media_id': ids[0],
                        'strength': .5, 'adjustments': settings}
                rejected('export', dict(form, mapping_id=unrelated['mapping_id']))
                rejected('export', dict(form, media_id=ids[1]))
                rejected('export', dict(form, mapping_id=monochrome['mapping_id']))
                rejected('export', dict(form, strength=0, adjustments={}))
                rejected('projects', {'mapping_id': unrelated['mapping_id'], 'strength': .5,
                                     'output_settings': {'kind': 'cube'}})
                project = {'mapping_id': aligned['mapping_id'], 'strength': .5,
                           'output_settings': {'kind': 'cube', 'adjustments': settings}}
                api('projects', project)
                restored = api('projects/latest')
                self.assertTrue(restored['fixed_cube_supported'])
                self.assertEqual(restored['output_settings']['kind'], 'cube')
                job_id = api('export', form)['id']
                job = api('jobs/' + job_id)
                deadline = time.monotonic() + 15
                while job['status'] in ('queued', 'running') and time.monotonic() < deadline:
                    time.sleep(.04)
                    job = api('jobs/' + job_id)
                self.assertEqual(job['status'], 'done', job.get('error'))
                self.assertEqual(job['settings']['color_space'], 'sRGB SDR')
                cube = api(job['result_url'].removeprefix('/api/'))
                self.assertIn(b'LUT_3D_SIZE 64', cube)
                (root / 'grade.cube').write_bytes(cube)
                output = subprocess.check_output([
                    str(ffmpeg_path()), '-v', 'error', '-filter_threads', '1', '-i', '0.png',
                    '-vf', 'lut3d=file=grade.cube:interp=trilinear', '-pix_fmt', 'rgb24',
                    '-f', 'rawvideo', 'pipe:1',
                ], cwd=root, timeout=20)
                table_rgb = np.frombuffer(output, dtype=np.uint8).reshape(source_pixels.shape)
                direct = server.store.render(aligned['mapping_id'], source_pixels, .5, settings)
                error = np.abs(direct.astype(np.int16) - table_rgb)
                self.assertLessEqual(error.mean(), .5)
                self.assertLessEqual(np.quantile(error, .99), 2)
                self.assertLessEqual(error.max(), 4)
                encoding = 'rec709-gamma24'
                rejected('export', dict(form, cube_encoding='log'))
                rejected('export', dict(form, kind='png', cube_encoding=encoding))
                rejected('export', dict(form, mapping_id=unrelated['mapping_id'], cube_encoding=encoding))
                rejected('export', dict(form, strength=0, adjustments={}, cube_encoding=encoding))
                rejected('projects', dict(project, output_settings=dict(kind='png', cube_encoding=encoding)))
                api('projects', dict(project, output_settings=dict(project['output_settings'], cube_encoding=encoding)))
                restored = api('projects/latest')
                self.assertEqual(restored['output_settings']['cube_encoding'], encoding)
                gamma_id = api('export', dict(form, cube_encoding=encoding))['id']
                deadline = time.monotonic() + 15
                while (gamma := api('jobs/' + gamma_id))['status'] in ('queued', 'running') and time.monotonic() < deadline:
                    time.sleep(.04)
                self.assertEqual(gamma['status'], 'done', gamma.get('error'))
                self.assertEqual(gamma['settings']['color_space'], 'Rec.709 Gamma 2.4 SDR')
                with urlopen(address + gamma['result_url'].removeprefix('/api/'), timeout=15) as response:
                    self.assertIn('rec709-gamma24.cube', response.headers['Content-Disposition'])
                    display_cube = response.read()
                self.assertNotEqual(display_cube, cube)
                self.assertIn(b'Rec.709 Gamma 2.4', display_cube)
                (root / 'gamma.cube').write_bytes(display_cube)
                rgb = source_pixels / 255.
                linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055)**2.4)
                planar = np.ascontiguousarray((linear**(1/2.4)).transpose(2, 0, 1)[[1, 2, 0]], dtype='<f4')
                output = subprocess.check_output([
                    str(ffmpeg_path()), '-v', 'error', '-filter_threads', '1', '-f', 'rawvideo',
                    '-pixel_format', 'gbrpf32le', '-video_size', '64x64', '-i', 'pipe:0',
                    '-vf', 'lut3d=file=gamma.cube:interp=tetrahedral', '-pix_fmt', 'gbrpf32le',
                    '-f', 'rawvideo', 'pipe:1',
                ], cwd=root, input=planar.tobytes(), timeout=20)
                linear = np.frombuffer(output, dtype='<f4').reshape(3, 64, 64)[[2, 0, 1]].transpose(1, 2, 0)**2.4
                srgb = np.where(linear <= .0031308, linear * 12.92, 1.055 * linear**(1/2.4) - .055)
                error = np.abs(np.rint(srgb * 255).astype(np.int16) - direct)
                self.assertLessEqual(error.mean(), .5)
                self.assertLessEqual(np.quantile(error, .99), 2)
                self.assertLessEqual(error.max(), 4)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
