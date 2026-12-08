from fractions import Fraction
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from PIL import Image

from reference_color_app import media
from spatial_jobs import SpatialJobs
from spatial_store import SpatialStore
from test_spatial_store import FakeEngine


class EditingMovieTests(unittest.TestCase):
    def test_display_timing_and_cuts(self):
        from editing_movie import parse_timing, to_native_cuts
        header = '#tb 0: 1/24000\n#sar 0: 1/1\n'
        packets = '0,-2,0,1001,2,0x0\n0,-1,2002,1001,2,0x0\n0,0,1001,1001,2,0x0\n'
        timing = parse_timing(header + packets)
        self.assertEqual(timing.rate, Fraction(24000, 1001))
        self.assertEqual(timing.frames, 3)
        self.assertEqual(to_native_cuts([1, 5, 6, 30], Fraction(25)), [1, 5, 25])
        with self.assertRaisesRegex(ValueError, '恒定'):
            parse_timing(header + packets.replace(',2002,', ',2202,'))
        with self.assertRaisesRegex(ValueError, '起始'):
            parse_timing(header + packets.replace(',-2,0,', ',-2,1,'))
        with self.assertRaisesRegex(ValueError, '方形'):
            parse_timing(header.replace('1/1\n', '4/3\n') + packets)

    def test_real_mov_preserves_native_timing_and_audio(self):
        from editing_movie import parse_timing, timing_command
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ffmpeg = str(media.ffmpeg_path())
            video = root / 'input.mp4'
            subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=64x48:r=25:d=0.48',
                            '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:d=0.48',
                            '-c:v', 'libx264', '-c:a', 'aac', video], check=True, timeout=15)
            guide = root / 'guide.png'
            Image.new('RGB', (64, 48), (111, 132, 88)).save(guide)
            store = SpatialStore(root / 'data', FakeEngine())
            source = store.add_media(video)
            reference = store.add_media(guide)
            record = store.analyze(source['id'], reference['id'])
            manager = SpatialJobs(store, temporal=True)
            job = manager.start_export(record['id'], source['id'], 0, 'mov', video_cut_frames=[6])
            deadline = time.monotonic() + 25
            row = manager.get_job(job)
            while row['status'] in ('queued', 'running') and time.monotonic() < deadline:
                time.sleep(.04)
                row = manager.get_job(job)
            if row['status'] in ('queued', 'running'):
                manager.cancel_job(job)
            self.assertEqual(row['status'], 'done', row.get('error'))
            self.assertEqual(row['settings']['video_cut_frames'], [6])
            self.assertEqual(row['settings']['video_cut_frames_native'], [5])
            self.assertEqual(row['settings']['video_cut_frames_applied'], [])
            self.assertEqual(row['settings']['fps'], 25)
            self.assertEqual(row['settings']['frames'], 12)
            self.assertEqual(row['settings']['output_metadata']['precision_note'],
                             '以 8 位工作精度处理，保存为 10 位 ProRes 422 HQ。')
            result = manager.result_file(job)
            output = media.probe_media(result)
            self.assertEqual(output['pixel_format'], 'yuv422p10le')
            self.assertTrue(output['has_audio'])
            timing = parse_timing(subprocess.check_output(timing_command(ffmpeg, result), text=True, timeout=8))
            self.assertEqual(timing.rate, Fraction(25))
            self.assertEqual(timing.frames, 12)
            saved = store.save_project(record['id'], 0, {'kind': 'mov', 'video_cut_frames': [6]})
            self.assertEqual(saved['output_settings']['kind'], 'mov')
            self.assertEqual(SpatialJobs(store, temporal=True).get_job(job)['status'], 'done')

            variable = root / 'variable.mp4'
            subprocess.run([ffmpeg, '-v', 'error', '-i', video, '-vf', "select='not(eq(n,5))'",
                            '-fps_mode', 'vfr', '-c:v', 'libx264', '-c:a', 'copy', variable],
                           check=True, timeout=15)
            varied = store.add_media(variable)
            varied_record = store.analyze(varied['id'], reference['id'])
            bad = manager.start_export(varied_record['id'], varied['id'], 0, 'mov')
            until = time.monotonic() + 20
            row = manager.get_job(bad)
            while row['status'] in ('queued', 'running') and time.monotonic() < until:
                time.sleep(.04)
                row = manager.get_job(bad)
            self.assertEqual(row['status'], 'error')
            self.assertIn('恒定帧率', row['error'])
            with self.assertRaises(ValueError):
                manager.result_file(bad)
