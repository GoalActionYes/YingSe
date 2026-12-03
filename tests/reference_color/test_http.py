"""HTTP contracts, actual upload→mapping→preview→export, and publication failures."""
import base64
import http.client
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote

import numpy as np
from PIL import Image, ImageCms
from reference_color_app import jobs, media
from reference_color_app.server import make_server, MAX_UPLOAD


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.server = make_server(cls.root / 'data', token='test-token')
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        y, x = np.mgrid[:24, :32]
        cls.rgb = np.stack([x*7, y*10, (x+y)*4], axis=-1).astype(np.uint8)
        cls.image = cls.encode(cls.rgb)
        cls.reference_image = cls.encode(np.clip(cls.rgb.astype(int)+[12, 0, -10], 0, 255).astype(np.uint8))
        cls.target = cls.upload(cls.image, '长名字与空格 测试图.png')
        cls.reference = cls.upload(cls.reference_image, '参考图.png')
        code, _, raw = cls.request('POST', '/api/analyze', dict(target_id=cls.target['id'], reference_id=cls.reference['id'], time_seconds=0))
        if code != 200: raise AssertionError(raw)
        cls.mapping = json.loads(raw)['mapping_id']

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(); cls.temp.cleanup()

    @staticmethod
    def encode(rgb):
        stream = io.BytesIO(); Image.fromarray(rgb).save(stream, format='PNG'); return stream.getvalue()

    @classmethod
    def request(cls, method, path, body=None, headers=None, port=None):
        connection = http.client.HTTPConnection('127.0.0.1', port or cls.server.server_port, timeout=60)
        values = dict(headers or {})
        if isinstance(body, dict): body = json.dumps(body).encode(); values.setdefault('Content-Type', 'application/json')
        connection.request(method, path, body=body, headers=values)
        response = connection.getresponse(); result = (response.status, dict(response.getheaders()), response.read()); connection.close(); return result

    @classmethod
    def upload(cls, raw, name):
        code, _, result = cls.request('POST', '/api/media', raw, {'Content-Type':'application/octet-stream','X-Filename':quote(name)})
        if code != 201: raise AssertionError(result)
        return json.loads(result)

    def test_ten_bit_sdr_upload_is_explicit_compatibility_conversion(self):
        p=self.root/'upload-sdr10.mkv'
        subprocess.run([str(media.ffmpeg_path()),'-hide_banner','-nostdin','-y',
            '-f','lavfi','-i','color=red:size=16x16:rate=4:duration=1',
            '-c:v','ffv1','-pix_fmt','yuv444p10le','-colorspace','bt709',str(p)],
            check=True,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        code,_,raw=self.request('POST','/api/media',p.read_bytes(),
            {'Content-Type':'application/octet-stream','X-Filename':'sdr10.mkv'})
        self.assertEqual(code,201,raw)
        record=json.loads(raw)
        self.assertEqual(record['metadata']['component_bit_depths'],[10,10,10])
        self.assertEqual(record['metadata']['working_precision_bits'],8)
        self.assertTrue(record['metadata']['precision_conversion'])
        result=self.post('/api/frame',dict(media_id=record['id'],time_seconds=0))
        rgb=np.array(Image.open(io.BytesIO(base64.b64decode(result['image'].split(',')[1]))))
        self.assertEqual(rgb.dtype,np.uint8)
        self.assertGreater(float(rgb[...,0].mean()),240)

    def test_twelve_bit_sdr_upload_stays_rejected(self):
        p=self.root/'upload-sdr12.mkv'
        subprocess.run([str(media.ffmpeg_path()),'-hide_banner','-nostdin','-y',
            '-f','lavfi','-i','color=red:size=16x16:rate=4:duration=1',
            '-c:v','ffv1','-pix_fmt','yuv444p12le','-colorspace','bt709',str(p)],
            check=True,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        code,_,raw=self.request('POST','/api/media',p.read_bytes(),
            {'Content-Type':'application/octet-stream','X-Filename':'sdr12.mkv'})
        self.assertEqual(code,400,raw)
        self.assertIn('暂不支持此视频位深',json.loads(raw)['error'])

    def post(self, path, body, expected=200):
        code, _, raw = self.request('POST', path, body); self.assertEqual(code, expected, raw); return json.loads(raw)

    def wait(self, identifier):
        deadline = time.monotonic()+30
        while time.monotonic()<deadline:
            code, _, raw = self.request('GET', '/api/jobs/'+identifier); self.assertEqual(code, 200, raw)
            result = json.loads(raw)
            if result['status'] in ('done', 'error', 'cancelled'): return result
            time.sleep(.02)
        self.fail('Export timed out')

    def test_actual_image_workflow_preserves_preview_export_and_zero(self):
        self.assertNotIn('path', self.target)
        before = self.post('/api/frame', {'media_id':self.target['id']})
        np.testing.assert_array_equal(np.array(Image.open(io.BytesIO(base64.b64decode(before['image'].split(',')[1])))), self.rgb)
        for strength in (0, .63):
            preview = self.post('/api/preview', dict(mapping_id=self.mapping, strength=strength))
            job = self.post('/api/export', dict(mapping_id=self.mapping, media_id=self.target['id'], strength=strength, kind='png'), 202)
            completed = self.wait(job['id']); self.assertEqual(completed['status'], 'done', completed)
            code, headers, raw = self.request('GET', completed['result_url']); self.assertEqual(code, 200)
            result = np.array(Image.open(io.BytesIO(raw)))
            rendered = np.array(Image.open(io.BytesIO(base64.b64decode(preview['after'].split(',')[1]))))
            np.testing.assert_array_equal(result, rendered); self.assertEqual(result.shape, self.rgb.shape)
            if strength == 0: np.testing.assert_array_equal(result, self.rgb)
            self.assertIn("filename*=UTF-8''", headers['Content-Disposition'])
            self.assertNotIn('\r', headers['Content-Disposition'])
            self.assertEqual(self.request('GET', completed['report_url'])[0], 200)
        code, _, raw = self.request('GET', '/api/diagnostics/'+self.mapping)
        self.assertEqual(code, 200); self.assertIn('algorithm_fingerprint', json.loads(raw))

    def test_display_p3_uses_the_same_working_pixels_for_upload_analysis_and_export(self):
        # Compact ICC Profiles, DisplayP3-v4, CC0, blob 4ee40fb5eeb6dfde851c989ecc7c3ebd496ba9fc.
        profile = base64.b64decode(
            'AAAB4GxjbXMEIAAAbW50clJHQiBYWVogB+IAAwAUAAkADgAdYWNzcE1TRlQAAAAAc2F3c2N0cmwA'
            'AAAAAAAAAAAAAAAAAPbWAAEAAAAA0y1oYW5kwzc6zlf4VsuhS9h6V6sQYQAAAAAAAAAAAAAAAAAA'
            'AAAAAAAAAAAAAAAAAAAAAAAKZGVzYwAAAPwAAAAiY3BydAAAASAAAAAid3RwdAAAAUQAAAAUY2hhZAAA'
            'AVgAAAAsclhZWgAAAYQAAAAUZ1hZWgAAAZgAAAAUYlhZWgAAAawAAAAUclRSQwAAAcAAAAAgZ1RSQwAA'
            'AcAAAAAgYlRSQwAAAcAAAAAgbWx1YwAAAAAAAAABAAAADGVuVVMAAAAGAAAAHABzAFAAMwAAbWx1YwAA'
            'AAAAAAABAAAADGVuVVMAAAAGAAAAHABDAEMAMAAAWFlaIAAAAAAAAPbWAAEAAAAA0y1zZjMyAAAAAAAB'
            'DEIAAAXe///zJQAAB5MAAP2Q///7of///aIAAAPcAADAblhZWiAAAAAAAACD3wAAPb////+7WFlaIAAA'
            'AAAAAEq/AACxNwAACrlYWVogAAAAAAAAKDgAABEKAADIuXBhcmEAAAAAAAMAAAACZmkAAPKnAAANWQAA'
            'E9AAAApb')
        self.assertEqual(len(profile), 480)
        wide = ImageCms.ImageCmsProfile(io.BytesIO(profile))
        srgb = ImageCms.createProfile('sRGB')

        def upload_versions(p3_values, name):
            image = Image.fromarray(p3_values)
            expected = np.asarray(ImageCms.profileToProfile(image, wide, srgb,
                                  renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC, outputMode='RGB'))
            self.assertGreater(np.abs(p3_values.astype(int) - expected).mean(), 2)
            stream = io.BytesIO()
            image.save(stream, format='PNG', icc_profile=profile)
            p3_record = self.upload(stream.getvalue(), name + '-p3.png')
            srgb_record = self.upload(self.encode(expected), name + '-srgb.png')
            return p3_record, srgb_record, expected

        def read_preview(data):
            return np.array(Image.open(io.BytesIO(base64.b64decode(data.split(',')[1]))))

        targets = upload_versions(self.rgb, 'target')
        references = upload_versions(np.roll(self.rgb, 1, axis=-1), 'reference')
        exported = []
        for target, reference in zip(targets[:2], references[:2], strict=True):
            original = self.post('/api/frame', dict(media_id=target['id']))
            np.testing.assert_array_equal(read_preview(original['image']), targets[2])
            visible_reference = self.post('/api/frame', dict(media_id=reference['id']))
            np.testing.assert_array_equal(read_preview(visible_reference['image']), references[2])
            mapping = self.post('/api/analyze', dict(target_id=target['id'], reference_id=reference['id']))
            preview = self.post('/api/preview', dict(mapping_id=mapping['mapping_id'], strength=.8))
            job = self.post('/api/export', dict(mapping_id=mapping['mapping_id'], media_id=target['id'],
                                               strength=.8, kind='png'), 202)
            done = self.wait(job['id'])
            self.assertEqual(done['status'], 'done', done)
            code, _, raw = self.request('GET', done['result_url'])
            self.assertEqual(code, 200)
            result = np.array(Image.open(io.BytesIO(raw)))
            np.testing.assert_array_equal(result, read_preview(preview['after']))
            exported.append(result)
        np.testing.assert_array_equal(exported[0], exported[1])

    def test_gray_icc_matches_colorimetric_srgb_in_preview_and_export(self):
        # CC0 Compact ICC Profiles, sGrey-v2-nano, blob 0e9edfd403182dd3ca815935cc85f33ec5dbd746.
        # Use a linear gray curve so treating the codes as already sRGB fails clearly.
        profile = bytearray(base64.b64decode(
            'AAABImxjbXMCEAAAbW50ckdSQVlYWVogB+IAAwAUAAkADgAdYWNzcE1TRlQA'
            'AAAAc2F3c2N0cmwAAAAAAAAAAAAAAAAAAPbWAAEAAAAA0y1oYW5kDpwPgWaR'
            'lx9g1IajPUb7XAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEZGVz'
            'YwAAALQAAABfd3RwdAAAANAAAAAUa1RSQwAAAOQAAAA0Y3BydAAAARgAAAAK'
            'ZGVzYwAAAAAAAAAFbkdyeQAAAAAAAAAAAAAAAFhZWiAAAAAAAADzVAABAAAA'
            'ARbJY3VydgAAAAAAAAAUAAABBwK1BWsJNg5QFLEcgCXIMKE9GUtAWyds24Br'
            'leOtUMbC4jH//3RleHQAAAAAMAA='))
        tag = 132 + 2 * 12
        signature, offset, _ = struct.unpack_from('>4sII', profile, tag)
        self.assertEqual(signature, b'kTRC')
        self.assertEqual(profile[offset:offset + 4], b'curv')
        struct.pack_into('>I', profile, tag + 8, 14)
        struct.pack_into('>IH', profile, offset + 8, 1, 256)
        profile[84:100] = bytes(16)
        profile = bytes(profile)

        gray = Image.fromarray(np.tile(np.arange(0, 256, 8, dtype=np.uint8), (24, 1)))
        expected = np.asarray(ImageCms.profileToProfile(
            gray, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile('sRGB'),
            renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC, outputMode='RGB',
        ))
        self.assertEqual(int(expected[0, 16, 0]), 188)
        neutral = self.upload(self.encode(expected), 'gray-transformed-srgb.png')
        with_alpha = gray.convert('LA')
        with_alpha.putalpha(Image.fromarray(np.flip(np.asarray(gray), axis=1).copy()))

        def pixels(data_url):
            return np.array(Image.open(io.BytesIO(base64.b64decode(data_url.split(',')[1]))))

        def render(target, reference):
            analysis = self.post('/api/analyze', dict(target_id=target['id'], reference_id=reference['id']))
            params = dict(mapping_id=analysis['mapping_id'], strength=.8)
            preview = self.post('/api/preview', params)
            job = self.post('/api/export', dict(params, media_id=target['id'], kind='png'), 202)
            done = self.wait(job['id'])
            self.assertEqual(done['status'], 'done', done)
            status, _, raw = self.request('GET', done['result_url'])
            self.assertEqual(status, 200)
            result = np.array(Image.open(io.BytesIO(raw)))
            np.testing.assert_array_equal(result, pixels(preview['after']))
            return result

        gray_target = render(neutral, self.reference)
        gray_reference = render(self.target, neutral)
        for image in (gray, with_alpha):
            with self.subTest(mode=image.mode):
                stream = io.BytesIO()
                image.save(stream, format='PNG', icc_profile=profile)
                tagged = self.upload(stream.getvalue(), f'linear-gray-{image.mode}.png')
                frame = self.post('/api/frame', dict(media_id=tagged['id']))
                np.testing.assert_array_equal(pixels(frame['image']), expected)
                np.testing.assert_array_equal(render(tagged, self.reference), gray_target)
                np.testing.assert_array_equal(render(self.target, tagged), gray_reference)

    def test_unusable_image_profile_retains_legacy_pixels(self):
        color = Image.fromarray(self.rgb)
        for image, incompatible in ((color, 'LAB'), (color.convert('L'), 'sRGB')):
            wrong = ImageCms.ImageCmsProfile(ImageCms.createProfile(incompatible)).tobytes()
            for profile in (None, b'invalid ICC bytes', wrong):
                with self.subTest(mode=image.mode, profile=profile is not None):
                    stream = io.BytesIO()
                    image.save(stream, format='PNG', icc_profile=profile)
                    record = self.upload(stream.getvalue(), 'unusable-profile.png')
                    original = self.post('/api/frame', dict(media_id=record['id']))
                    raw = base64.b64decode(original['image'].split(',')[1])
                    np.testing.assert_array_equal(np.array(Image.open(io.BytesIO(raw))), image.convert('RGB'))

    def test_project_restore_validates_owned_mapping_across_restart(self):
        # UI's serialized writer can finish an older snapshot before submitting
        # the latest; a new server must restore that final strength AND format.
        self.post('/api/projects', dict(mapping_id=self.mapping, strength=.2, output_settings={'kind':'png'}), 201)
        saved = self.post('/api/projects', dict(mapping_id=self.mapping, strength=.8, output_settings={'kind':'cube', 'clone_enabled':False}), 201)
        second = make_server(self.root/'data'); thread = threading.Thread(target=second.serve_forever, daemon=True); thread.start()
        try:
            code, _, raw = self.request('GET', '/api/projects/latest', port=second.server_port)
            self.assertEqual(code, 200, raw); restored=json.loads(raw)
            self.assertEqual(restored['id'], saved['project_id']); self.assertAlmostEqual(restored['strength'], .8, places=6)
            self.assertEqual(restored['output_settings'], {'kind':'cube', 'clone_enabled':False})
            self.assertEqual(restored['target']['id'], self.target['id']); self.assertNotIn('path', restored['target'])
        finally: second.shutdown(); second.server_close(); thread.join()

    def test_restore_intact_project_after_decoder_cache_changes(self):
        parameters = {'target_id': self.target['id'], 'reference_id': self.reference['id']}
        settings = {'kind': 'png', 'adjustments': {'basic': {'brightness': 12}}}
        with patch('reference_color_app.pipeline.algorithm_fingerprint', return_value='legacy-decoder'):
            legacy = self.post('/api/analyze', parameters)['mapping_id']
            saved = self.post('/api/projects', dict(mapping_id=legacy, strength=.37, output_settings=settings), 201)
        restored = self.post('/api/analyze', parameters)['mapping_id']
        self.assertNotEqual(restored, legacy)
        code, _, raw = self.request('GET', '/api/projects/'+saved['project_id'])
        self.assertEqual(code, 200, raw)
        project = json.loads(raw)
        self.assertTrue(project['needs_analysis'])
        self.assertEqual(project['target']['id'], parameters['target_id'])
        self.assertEqual(project['reference']['id'], parameters['reference_id'])
        self.assertAlmostEqual(project['strength'], .37, places=6)
        self.assertEqual(project['output_settings']['adjustments']['basic']['brightness'], 12)
        self.post('/api/preview', dict(mapping_id=legacy, strength=.37), 400)
        self.post('/api/preview', dict(mapping_id=restored, strength=.37))

    def test_clone_enable_setting_is_optional_and_strictly_boolean(self):
        for settings in ({'kind':'png'}, {'kind':'mp4', 'clone_enabled':True}):
            self.post('/api/projects', dict(mapping_id=self.mapping, strength=.8, output_settings=settings), 201)
            code, _, raw = self.request('GET', '/api/projects/latest')
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(raw)['output_settings'], settings)
        for invalid in (0, 1, None, 'false', [], {}):
            self.post('/api/projects', dict(mapping_id=self.mapping, strength=.8,
                output_settings={'kind':'png', 'clone_enabled':invalid}), 400)
        self.post('/api/projects', dict(mapping_id=self.mapping, strength=.8,
            output_settings={'kind':'png', 'unexpected':True}), 400)

    def test_ids_traversal_strict_json_and_origin(self):
        for path in ('/../storage.py', '/%2e%2e/storage.py', '/api/media/../../x', '/api/jobs/not-an-id/result', '/api/media/'+'0'*32):
            code, _, raw = self.request('GET', path); self.assertIn(code, (400,404), raw); self.assertIn('error', json.loads(raw))
        for body in (dict(mapping_id='../x',strength=.2),dict(mapping_id=self.mapping,strength=True),dict(mapping_id=self.mapping,strength=.5,path='C:/private')):
            self.post('/api/preview', body, 400)
        for headers in ({'Origin':'https://evil.example'}, {'Host':'evil.example'}, {'Sec-Fetch-Site':'cross-site'}):
            self.assertEqual(self.request('GET','/api/health',headers=headers)[0],403)
        self.assertEqual(self.request('OPTIONS','/api/media')[0],403)
        self.assertEqual(self.request('POST','/api/preview',b'{}',{'Content-Type':'text/plain'})[0],415)
        self.assertEqual(self.request('POST','/api/preview',b'{}',{'Content-Type':'application/json','Content-Length':'65537'})[0],413)
        self.assertEqual(self.request('POST','/api/preview',b'{"mapping_id":"x","strength":NaN}',{'Content-Type':'application/json'})[0],400)

    def test_upload_limits_and_true_decode(self):
        self.assertEqual(self.request('POST','/api/media',b'x',{'Content-Type':'application/octet-stream','Content-Length':str(MAX_UPLOAD+1)})[0],413)
        code, _, raw = self.request('POST','/api/media',b'not an image',{'Content-Type':'application/octet-stream','X-Filename':'fake.png'})
        self.assertEqual(code,400,raw); self.assertEqual(list((self.root/'data').glob('upload-*.tmp')),[])
        self.assertEqual(self.request('POST','/api/media',self.image,{'Content-Type':'image/png'})[0],415)
        self.post('/api/analyze',dict(target_id=self.target['id'],reference_id=self.reference['id'],time_seconds=-1),400)

    def test_stale_mapping_and_mismatched_target_are_rejected(self):
        record = self.server.store._record('mappings',self.mapping); original=record.read_bytes()
        try:
            data=json.loads(original);data['cache_key']='0'*64;record.write_text(json.dumps(data),encoding='utf-8')
            self.post('/api/preview',dict(mapping_id=self.mapping,strength=.5),400)
            self.post('/api/export',dict(mapping_id=self.mapping,media_id=self.target['id'],strength=.5,kind='png'),400)
        finally:record.write_bytes(original)
        self.post('/api/export',dict(mapping_id=self.mapping,media_id=self.reference['id'],strength=.5,kind='png'),400)
        self.post('/api/export',dict(mapping_id=self.mapping,media_id=self.target['id'],strength=.5,kind='mp4'),400)

    def test_video_raw_upload_frame_reference_validation_and_export(self):
        video_path=self.root/'source.mp4'
        subprocess.run([str(media.ffmpeg_path()),'-hide_banner','-loglevel','error','-y','-f','lavfi','-i','testsrc2=size=32x24:rate=3','-t','1','-c:v','libx264','-pix_fmt','yuv420p',str(video_path)],check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        video=self.upload(video_path.read_bytes(),'真实上传视频.mp4');self.assertEqual(video['kind'],'video')
        preview=self.post('/api/frame',{'media_id':video['id'],'time_seconds':.34})
        self.assertGreaterEqual(preview['metadata']['actual_frame_pts_seconds'],.34)
        self.post('/api/frame',{'media_id':video['id'],'time_seconds':2},400)
        self.post('/api/analyze',dict(target_id=self.target['id'],reference_id=video['id']),400)
        mapping=self.post('/api/analyze',dict(target_id=video['id'],reference_id=self.reference['id'],time_seconds=.34))['mapping_id']
        job=self.post('/api/export',dict(mapping_id=mapping,media_id=video['id'],strength=.5,kind='mp4'),202)
        completed=self.wait(job['id']);self.assertEqual(completed['status'],'done',completed)
        code,headers,raw=self.request('GET',completed['result_url']);self.assertEqual(code,200);self.assertEqual(headers['Content-Type'],'video/mp4')
        output=self.root/'download.mp4';output.write_bytes(raw);self.assertEqual(media.probe_media(output)['width'],32)

    def test_error_and_cancelled_jobs_never_publish_downloads(self):
        with patch.object(jobs, 'apply_mapping', side_effect=ValueError('controlled export failure')):
            job=self.post('/api/export',dict(mapping_id=self.mapping,media_id=self.target['id'],strength=.5,kind='png'),202)
            self.assertEqual(self.wait(job['id'])['status'],'error')
        for artifact in ('result','report'):
            self.assertEqual(self.request('GET',f"/api/jobs/{job['id']}/{artifact}")[0],400)
        entered=threading.Event(); release=threading.Event(); real=jobs.apply_mapping
        def blocking(*args): entered.set();release.wait(20);return real(*args)
        with patch.object(jobs,'apply_mapping',side_effect=blocking):
            job=self.post('/api/export',dict(mapping_id=self.mapping,media_id=self.target['id'],strength=.5,kind='png'),202)
            self.assertTrue(entered.wait(10))
            try:
                self.assertEqual(self.request('GET',f"/api/jobs/{job['id']}/result")[0],400)
                self.post('/api/stop',{'token':'test-token'},409)
                cancelled=self.post(f"/api/jobs/{job['id']}/cancel",{});self.assertEqual(cancelled['status'],'cancelled')
            finally:release.set()
        self.assertNotIn('result_url',self.wait(job['id']))
        self.assertEqual(self.request('GET',f"/api/jobs/{job['id']}/result")[0],400)
        self.post('/api/stop',{'token':'wrong'},403)

    def test_curve_sample_and_interactive_preview(self):
        body=dict(mapping_id=self.mapping,strength=0)
        code,_,raw=self.request('POST','/api/curve-sample',dict(body,x=0,y=0))
        self.assertEqual(code,200,raw);value=json.loads(raw)
        self.assertEqual(value['pixel'],[0,0])
        np.testing.assert_allclose(value['rgb'],self.rgb[0,0]/255,atol=1e-6)
        settings={'curves':{'rgb':[[0,0],[.5,.8],[1,1]]}}
        code,_,raw=self.request('POST','/api/curve-sample',dict(body,x=.5,y=.5,adjustments=settings))
        self.assertEqual(code,200,raw);value=json.loads(raw)
        np.testing.assert_allclose(value['channels'],np.interp(value['rgb'],[0,.5,1],[0,.8,1]),atol=1e-6)
        for coordinates in [dict(x=-.1,y=0),dict(x=0,y=2),dict(x=True,y=0)]:
            self.assertEqual(self.request('POST','/api/curve-sample',dict(body,**coordinates))[0],400)
        self.assertEqual(self.request('POST','/api/preview',dict(body,interactive='true'))[0],400)
        from reference_color_app.preview import PreviewFrames
        self.server.preview_frames=PreviewFrames()
        with patch('reference_color_app.server.frame',return_value=(np.zeros((2000,3000,3),np.uint8),{})):
            code,_,raw=self.request('POST','/api/preview',dict(body,interactive=True))
            self.assertEqual(code,200,raw)
            encoded=json.loads(raw)['after'].split(',')[1]
            with Image.open(io.BytesIO(base64.b64decode(encoded))) as rendered:
                self.assertEqual(rendered.size,(960,640))
        self.server.preview_frames=PreviewFrames()
        code,_,raw=self.request('POST','/api/preview',dict(body,interactive=True))
        self.assertEqual(code,200,raw)

    def test_preview_reuses_verified_frame(self):
        from reference_color_app.preview import PreviewFrames
        from reference_color_app.server import frame
        self.server.preview_frames=PreviewFrames()
        with patch('reference_color_app.server.frame',wraps=frame) as decode:
            replies=[]
            for strength in (0,.5):
                code,_,raw=self.request('POST','/api/preview',dict(mapping_id=self.mapping,strength=strength))
                self.assertEqual(code,200,raw);replies.append(json.loads(raw))
            self.assertEqual(decode.call_count,1)
        self.assertEqual(replies[0]['before'],replies[1]['before'])
        with patch.object(self.server.store,'get_media',side_effect=ValueError('Owned media changed')):
            code,_,_=self.request('POST','/api/preview',dict(mapping_id=self.mapping,strength=.5))
            self.assertEqual(code,400)

    def test_manual_adjustments_preview_save_and_png(self):
        state={'basic':{'brightness':30,'temperature':20},'hsl':{'blue':[5,-10,0]},'curves':{'rgb':[[0,0],[.5,.6],[1,1]]}}
        code,_,raw=self.request('POST','/api/preview',dict(mapping_id=self.mapping,strength=0,adjustments=state))
        self.assertEqual(code,200,raw);preview=json.loads(raw)
        before=np.array(Image.open(io.BytesIO(base64.b64decode(preview['before'].split(',')[1]))))
        after=np.array(Image.open(io.BytesIO(base64.b64decode(preview['after'].split(',')[1]))))
        self.assertGreater(np.abs(after.astype(float)-before).mean(),5)
        code,_,raw=self.request('POST','/api/projects',dict(mapping_id=self.mapping,strength=0,output_settings={'kind':'png','clone_enabled':False,'adjustments':state}))
        self.assertEqual(code,201,raw)
        code,_,raw=self.request('GET','/api/projects/latest');self.assertEqual(code,200,raw)
        self.assertEqual(json.loads(raw)['output_settings']['adjustments']['basic']['brightness'],30)
        code,_,raw=self.request('POST','/api/export',dict(mapping_id=self.mapping,media_id=self.target['id'],strength=0,kind='png',adjustments=state))
        self.assertEqual(code,202,raw);identifier=json.loads(raw)['id']
        for _ in range(200):
            job=self.server.manager.get_job(identifier)
            if job['status'] not in ('queued','running'):break
            time.sleep(.05)
        self.assertEqual(job['status'],'done',job)
        actual=np.array(Image.open(self.server.manager.result_file(identifier)))
        np.testing.assert_array_equal(after,actual)
        self.assertEqual(job['adjustments']['basic']['brightness'],30)
        self.assertEqual(job['manual_algorithm_version'],1)
        self.assertEqual(len(job['effective_mapping_sha256']),64)
        self.assertEqual(job['diagnostics']['manual_algorithm_version'],1)
        code,_,raw=self.request('POST','/api/preview',dict(mapping_id=self.mapping,strength=.8,adjustments={'basic':{'brightness':True}}))
        self.assertEqual(code,400,raw)

    def test_cli_ready_file_health_and_token_stop(self):
        ready=self.root/'ready.json'
        # Windows venv python.exe is a redirector: Popen.pid can be its parent,
        # not the interpreter running the server. Announce the interpreter PID
        # and still exercise the module entry point and real CLI arguments.
        source_root=str(Path(__file__).resolve().parents[2])
        entry="import os,runpy,sys; sys.path.insert(0,"+repr(source_root)+"); print(os.getpid(),flush=True); runpy.run_module('reference_color_app.server',run_name='__main__')"
        process=subprocess.Popen([sys.executable,'-c',entry,'--port','0','--data-dir',str(self.root/'cli-data'),'--ready-file',str(ready)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            deadline=time.monotonic()+20
            while not ready.exists() and time.monotonic()<deadline:time.sleep(.05)
            self.assertTrue(ready.exists()); data=json.loads(ready.read_text(encoding='utf-8'))
            self.assertEqual(data['pid'],int(process.stdout.readline()));port=int(data['url'].rsplit(':',1)[1])
            self.assertEqual(json.loads(self.request('GET','/api/health',port=port)[2])['app'],'reference-color-app')
            self.assertEqual(self.request('POST','/api/stop',{'token':data['token']},port=port)[0],200)
            self.assertEqual(process.wait(timeout=10),0)
        finally:
            if process.poll() is None:process.terminate();process.wait(timeout=10)
            process.communicate()


if __name__ == '__main__': unittest.main()
