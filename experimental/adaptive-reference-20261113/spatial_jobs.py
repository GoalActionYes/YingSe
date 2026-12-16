"""Owned asynchronous PNG/video export for the spatial academic workbench."""
import os
import time
import subprocess
import numpy as np
from PIL import Image
from reference_color_app.jobs import JobManager
from reference_color_app import media
from reference_color_app.adjustments import is_neutral, normalize
from aligned_spatial import CUBE_COLOR_SPACES, PreparedAligned, aligned_cube_text, cube_encoding_for
from editing_movie import encoding_options, parse_timing, timing_command, to_native_cuts
from temporal_grid import TemporalGrid, normalize_video_cut_frames
from spatial_render import finish_spatial, monochrome_basis


def grade_video_frame(engine,rgb,reference,strength,adjustments,temporal=None,fixed_prepared=None,*,
                      original_reference=None,monochrome_reference=False,finish=finish_spatial):
    if strength==0:
        graded=rgb
        if temporal is not None:temporal.reset()
    elif fixed_prepared is not None:
        graded=fixed_prepared.apply(rgb,1)
        if temporal is not None:temporal.reset()
    elif np.array_equal(rgb,reference) or (
        original_reference is not None and np.array_equal(rgb,original_reference)
    ):
        graded=rgb
        if temporal is not None:temporal.reset()
    else:
        prepared=engine.prepare(rgb,reference)
        if temporal is not None:prepared=temporal.smooth(prepared,rgb)
        graded=prepared.apply(rgb,1)
    if monochrome_reference and graded is not rgb:
        graded = monochrome_basis(graded)
    return finish(rgb,graded,strength,adjustments)


class _InferenceTimer:
    """Count only the neural prepare call. Per-frame CUDA work synchronizes there."""
    def __init__(self, engine):
        self.engine = engine
        self.seconds = 0.
        self.calls = 0

    def prepare(self, source, reference):
        start = time.perf_counter()
        prepared = self.engine.prepare(source, reference)
        self.seconds += time.perf_counter() - start
        self.calls += 1
        return prepared


def validate_mp4_quality(kind, quality):
    if quality is not None and (kind != "mp4" or quality not in ("standard", "fine")):
        raise ValueError("MP4 质量选项无效。")
    return quality


class SpatialJobs(JobManager):
    def __init__(self, store, temporal=False, *, mp4_srgb_transfer=False):
        self.temporal_enabled = temporal
        self.mp4_srgb_transfer = mp4_srgb_transfer
        self.encoders = {}
        if temporal:
            self.export_kinds = (*super().export_kinds, 'mov')
        super().__init__(store)

    def temporal_state(self):
        return TemporalGrid(relative_cut=True) if self.temporal_enabled else None

    def start_export(self,mapping_id,media_id,strength,kind,adjustments=None,*,video_cut_frames=(),strength_preview=False,
                     cube_encoding=None, mp4_quality=None):
        validate_mp4_quality(kind, mp4_quality)
        encoding = cube_encoding_for(kind, cube_encoding)
        if kind == 'cube':
            record = self.store.get_mapping_record(mapping_id)
            if not self.store.supports_fixed_cube(record):
                raise ValueError('当前参考需要随画面位置调色或启用了纯黑白处理，请选择图片或视频。')
            if strength == 0 and is_neutral(normalize(adjustments)):
                raise ValueError('当前画面使用原色，可直接用原片；应用调色或微调后再导出 CUBE。')
        cuts = normalize_video_cut_frames(video_cut_frames)
        if cuts and (kind not in ('mp4', 'mov') or not self.temporal_enabled):
            raise ValueError('切镜标记仅用于支持视频平滑的导出。')
        if strength_preview and (kind != 'mp4' or not self.temporal_enabled):
            raise ValueError('播放预览仅用于支持视频平滑的 MP4 任务。')
        self.store.get_prepared(mapping_id)
        options = {'video_cut_frames': cuts} if cuts else {}
        if mp4_quality is not None:
            options['mp4_quality'] = mp4_quality
        if strength_preview:
            options['strength_preview'] = True
        if kind == 'cube' and encoding != 'srgb':
            options['cube_encoding'] = encoding
        return self._start_export(mapping_id,media_id,strength,kind,adjustments,options)

    def get_job(self,job_id):
        # Progress is maintained by the Python frame loop, not FFmpeg out_time.
        with self.lock:
            import copy
            return copy.deepcopy(self.jobs[job_id])

    def cancel_job(self,job_id):
        result=super().cancel_job(job_id)
        with self.lock:
            process=self.encoders.get(job_id)
            if process is not None and process.poll() is None:process.terminate()
        return result

    def _editing_timing(self, identifier, source, log, flags):
        with self.lock:
            if self.jobs[identifier]['status'] == 'cancelled':
                return None
            process = subprocess.Popen(timing_command(media.ffmpeg_path(), source),
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=log,
                                       creationflags=flags)
            self.processes[identifier] = process
        try:
            raw, _ = process.communicate(timeout=60)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.communicate()
            raise ValueError('源时间戳读取超时，请使用 MP4 导出。') from exc
        finally:
            with self.lock:
                self.processes.pop(identifier, None)
        with self.lock:
            if self.jobs[identifier]['status'] == 'cancelled':
                return None
        if process.returncode:
            raise ValueError('无法读取视频时间戳，请使用 MP4 导出。')
        return parse_timing(raw.decode('ascii'))

    def _run(self,identifier,mapping,source):
        started = time.perf_counter()
        directory=self.store.root/'jobs'/identifier;decoder=encoder=None;log=None
        try:
            with self.lock:
                job=self.jobs[identifier]
                if job['status']=='cancelled':return
                job.update(status='running',duration_seconds=source['metadata'].get('duration_seconds'));self._persist(job)
            course = job.get('diagnostics', {}).get('course', {})
            is_tone = course.get('route') == 'tone'
            manual = course.get('route') == 'manual'
            kind=job['kind'];partial=directory/('partial.'+kind)
            if kind=='png':
                rgb,meta=self.store.decode(source)
                output=self.store.render(job['mapping_id'],rgb,job['strength'],job['adjustments'])
                Image.fromarray(output).save(partial,format='PNG')
                settings=dict(width=rgb.shape[1],height=rgb.shape[0],format='RGB8 PNG',color='prepared sRGB',lossless=True)
            elif kind == 'cube':
                encoding = job.get('cube_encoding', 'srgb')
                partial.write_text(aligned_cube_text(mapping, job['strength'], job['adjustments'], encoding=encoding),
                                   encoding='ascii', newline='\n')
                settings = dict(size=64, color_space=CUBE_COLOR_SPACES[encoding], mapping_scope=('manual_adjustments' if manual else 'estimated_reference_curve' if is_tone else 'certified_same_frame_fixed'),
                                combined_final_strength=True, includes_manual_adjustments=True)
            else:
                selected=self.store.get_prepared(job['mapping_id'])
                fixed=selected if isinstance(selected,PreparedAligned) else None
                monochrome = self.store.monochrome_reference and selected.diagnostics['reference_monochrome']
                first, source_metadata = self.store.decode(source, 0)
                height, width = first.shape[:2]
                prepare_filter = getattr(self.store, 'video_color_filter', None)
                color_filter = prepare_filter(source_metadata) if prepare_filter else None
                strength_preview = job.get('strength_preview', False)
                if strength_preview:
                    scale = min(1., 480 / max(width, height))
                    width = max(2, int(width * scale) // 2 * 2)
                    height = max(2, int(height * scale) // 2 * 2)
                encoded_width = width * 2 if strength_preview else width
                ref = original_ref = None
                if not manual:
                    reference=self.store.get_media(self.store.get_mapping_record(job['mapping_id'])['reference_id'])
                    ref,original_ref,_=self.store.decode_reference(reference)
                duration=source['metadata'].get('duration_seconds',0)
                log=(directory/'ffmpeg.log').open('wb');flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
                timing = None
                if kind == 'mov':
                    if width % 2 or height % 2:
                        raise ValueError('剪辑用 MOV 目前要求偶数画面尺寸，请使用 MP4 导出。')
                    timing = self._editing_timing(identifier, source['path'], log, flags)
                    if timing is None:
                        return
                rate = timing.rate if timing else 30
                lookup = getattr(self.store, 'video_lookup', None)
                if not manual and lookup is not None and fixed is not None and job['strength'] > 0:
                    frames_expected = timing.frames if timing else round(duration * 30)
                    fixed = lookup.get(fixed, frames_expected * width * height)
                decoder = None
                decoder_args = [str(media.ffmpeg_path()), '-v', 'error', '-nostdin', '-i', source['path'], '-an']
                filters = [] if timing else ['fps=30']
                if timing:
                    decoder_args += ['-map', '0:v:0', '-fps_mode', 'passthrough']
                if color_filter:
                    filters.append(color_filter)
                filters.append(f'scale={width}:{height}')
                decoder_args += ['-vf', ','.join(filters)]
                decoder_args += ['-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1']
                tag_srgb = self.mp4_srgb_transfer and kind == 'mp4'
                mp4_filter = ('pad=ceil(iw/2)*2:ceil(ih/2)*2,'
                              'scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p')
                if tag_srgb:
                    mp4_filter += ',setparams=color_primaries=bt709:color_trc=iec61966-2-1'
                crf = '7' if job.get('mp4_quality') == 'fine' and not strength_preview else '18'
                codec_options = encoding_options() if timing else [
                    '-vf', mp4_filter,
                    '-c:v', 'libx264', '-crf', crf, '-c:a', 'aac',
                ]
                encoder_args = [str(media.ffmpeg_path()), '-v', 'error', '-nostdin', '-y', '-f', 'rawvideo',
                                '-pix_fmt', 'rgb24', '-s', f'{encoded_width}x{height}', '-r', str(rate),
                                '-i', 'pipe:0', '-i', source['path'], '-map', '0:v:0', '-map', '1:a:0?',
                                *codec_options, '-colorspace', 'bt709', '-color_primaries', 'bt709',
                                '-color_trc', 'iec61966-2-1' if tag_srgb else 'bt709', '-color_range', 'tv',
                                '-movflags', '+faststart+write_colr' if tag_srgb else '+faststart', str(partial)]
                with self.lock:
                    if job['status']=='cancelled':return
                    decoder=subprocess.Popen(decoder_args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=log,creationflags=flags)
                    self.processes[identifier]=decoder
                    encoder=subprocess.Popen(encoder_args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log,creationflags=flags)
                    self.encoders[identifier]=encoder
                count=0;frame_size=width*height*3;temporal=self.temporal_state() if fixed is None else None
                requested_cuts = job.get('video_cut_frames', ())
                cuts = set(to_native_cuts(requested_cuts, rate) if timing else requested_cuts)
                timer = _InferenceTimer(self.store.engine)
                read_time = grade_time = write_time = 0.
                finish = finish_spatial
                frame_samples = []
                matte_changes = []
                if course:
                    from course_lookup import finish_neutral_video
                    from course_tone.guard import bars, protect, spatial_grade
                    palette_key = job['diagnostics'].get('palette_key')

                    def finish(source_pixels, graded, mix, edits):
                        if palette_key and mix:
                            graded = spatial_grade(source_pixels, graded, palette_key)
                        return finish_neutral_video(source_pixels, graded, mix, edits)
                setup_time = time.perf_counter() - started
                applied_cuts = []
                while True:
                    with self.lock:
                        if job['status']=='cancelled':return
                    begin = frame_start = time.perf_counter()
                    prior_inference = timer.seconds
                    raw=bytearray()
                    while len(raw)<frame_size:
                        chunk=decoder.stdout.read(frame_size-len(raw))
                        if not chunk:break
                        raw.extend(chunk)
                    frame_read = time.perf_counter() - begin
                    read_time += frame_read
                    if not raw:break
                    if len(raw)!=frame_size:raise ValueError('视频解码帧不完整')
                    rgb=np.frombuffer(raw,np.uint8).reshape(height,width,3)
                    with self.store.render_lock:
                        begin = time.perf_counter()
                        if count in cuts and temporal is not None and job['strength'] > 0:
                            temporal.reset()
                            applied_cuts.append(count)
                        output=grade_video_frame(timer,rgb,ref,0 if manual else job['strength'],job['adjustments'],
                                                 temporal,fixed,original_reference=original_ref,
                                                 monochrome_reference=monochrome,finish=finish)
                        if course:
                            edges = bars(rgb)
                            output = protect(rgb, output, edges)
                            if strength_preview and edges != (matte_changes[-1][1] if matte_changes else (0,0,0,0)):
                                matte_changes.append((count, edges))
                        frame_grade = time.perf_counter() - begin
                        grade_time += frame_grade
                    begin = time.perf_counter()
                    if strength_preview:
                        output = np.concatenate((rgb, output), axis=1)
                    encoder.stdin.write(output.tobytes());count+=1
                    end = time.perf_counter()
                    write_time += end - begin
                    if course and len(frame_samples) < 3600:
                        inference = timer.seconds - prior_inference
                        frame_samples.append((frame_read, inference, frame_grade-inference,
                                              end-begin, end-frame_start))
                    with self.lock:
                        job['progress']=min(.99,count/max(1,timing.frames if timing else duration*30))
                        if count%15==0:self._persist(job)
                begin = time.perf_counter()
                encoder.stdin.close();encoder.stdin=None
                if decoder.wait(timeout=30) or encoder.wait(timeout=120):raise ValueError('视频编解码失败，请查看导出记录')
                flush_time = time.perf_counter() - begin
                if count==0:raise ValueError('视频未解码出任何帧')
                if cuts and max(cuts) >= count:
                    raise ValueError(f'切镜标记超出实际视频范围，最后一帧为 {count - 1}。请删除超出范围的标记后重试。')
                metadata = media.probe_media(partial)
                if timing:
                    output_timing = self._editing_timing(identifier, partial, log, flags)
                    if output_timing is None:
                        return
                    if count != timing.frames or output_timing != timing or (
                        metadata['width'], metadata['height'], metadata['pixel_format'], metadata['has_audio']
                    ) != (width, height, 'yuv422p10le', source['metadata']['has_audio']):
                        raise ValueError('导出成片的帧序、尺寸、位深或音轨与预期不符。')
                    metadata['precision_note'] = '以 8 位工作精度处理，保存为 10 位 ProRes 422 HQ。'
                settings=dict(width=encoded_width,height=height,frames=count,fps=float(rate) if timing else rate,
                    frame_rate_policy='Preserved constant source frame rate' if timing else 'Resampled to constant 30fps',
                    algorithm=('Global manual adjustments' if manual else 'Estimated global reference curve, fixed over clip' if is_tone else
                               'Certified same-frame fixed affine LUT' if fixed is not None else
                               'Recompute spatial grid per frame from constant reference'),
                    audio='First optional source audio track, PCM 24-bit' if timing else 'First optional source audio track, AAC',
                    temporal=temporal.settings() if temporal is not None else None,
                    encoding='ProRes 422 HQ, 10-bit SDR BT.709 limited' if timing else f'Lossy H264 CRF{crf}/YUV420p, SDR BT709 limited',
                    output_metadata=metadata)
                if timing:
                    settings.update(fps_rational=str(rate), working_precision_bits=8)
                if tag_srgb:
                    settings['encoding'] = f'Lossy H264 CRF{crf}/YUV420p, BT.709 primaries and matrix, sRGB transfer, limited range'
                if course:
                    if hasattr(fixed, 'lookup_mode'):
                        settings['lookup_mode'] = fixed.lookup_mode
                        settings['lookup_device'] = getattr(fixed, 'lookup_device', 'cpu')
                    settings['timing_seconds'] = dict(
                        scope='Job worker only, excludes upload, analysis and HTTP download. Pipes overlap. '
                              'Read/write are blocked I/O, not exclusive codec execution times.',
                        setup=setup_time, read_pipe=read_time, grid_inference=timer.seconds,
                        grid_calls=timer.calls, rendering=grade_time-timer.seconds,
                        write_pipe=write_time, final_flush=flush_time, worker=time.perf_counter()-started)
                    columns = ('read_pipe', 'grid_inference', 'rendering', 'write_pipe', 'read_through_write')
                    percentiles = np.percentile(np.array(frame_samples)*1000., [50, 95], axis=0)
                    settings['frame_timings_ms'] = dict(
                        scope='First frames, elapsed read through write. Includes render-lock wait. '
                              'Excludes setup, final flush, HTTP and progress persistence. Codecs overlap.',
                        frames=len(frame_samples), p50=dict(zip(columns, percentiles[0].tolist())),
                        p95=dict(zip(columns, percentiles[1].tolist())))
                if requested_cuts:
                    settings.update(video_cut_frames=sorted(requested_cuts),video_cut_frames_applied=applied_cuts)
                    if timing:
                        settings['video_cut_frames_native'] = sorted(cuts)
                if strength_preview:
                    settings['preview_panel_width'] = width
                    if matte_changes:
                        settings['matte_changes'] = matte_changes
            if course:
                settings['route'] = course['route']
            with self.lock:
                if job['status']=='cancelled':return
                os.replace(partial,directory/('result.'+kind));job.update(status='done',settings=settings,progress=1.);self._persist(job)
        except Exception as exc:
            with self.lock:
                if self.jobs[identifier]['status']!='cancelled':self.jobs[identifier].update(status='error',error=str(exc));self._persist(self.jobs[identifier])
        finally:
            for process in [decoder,encoder]:
                if process is not None:
                    if process.poll() is None:
                        process.terminate()
                        try:process.wait(timeout=5)
                        except subprocess.TimeoutExpired:process.kill();process.wait()
                    for stream in [process.stdin,process.stdout]:
                        if stream is not None:
                            try:stream.close()
                            except OSError:pass
            if log is not None:log.close()
            with self.lock:self.processes.pop(identifier,None);self.encoders.pop(identifier,None)
            for name in ['partial.png','partial.mp4','partial.cube','partial.mov']:(directory/name).unlink(missing_ok=True)
