"""Owned asynchronous PNG/video export for the spatial academic workbench."""
import os
import subprocess
import numpy as np
from PIL import Image
from reference_color_app.jobs import JobManager
from reference_color_app import media
from reference_color_app.adjustments import is_neutral, normalize
from aligned_spatial import PreparedAligned, aligned_cube_text
from temporal_grid import TemporalGrid, normalize_video_cut_frames
from spatial_render import finish_spatial, monochrome_basis


def grade_video_frame(engine,rgb,reference,strength,adjustments,temporal=None,fixed_prepared=None,*,
                      original_reference=None,monochrome_reference=False):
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
    return finish_spatial(rgb,graded,strength,adjustments)


class SpatialJobs(JobManager):
    def __init__(self,store,temporal=False):super().__init__(store);self.encoders={};self.temporal_enabled=temporal

    def temporal_state(self):
        return TemporalGrid(relative_cut=True) if self.temporal_enabled else None

    def start_export(self,mapping_id,media_id,strength,kind,adjustments=None,*,video_cut_frames=(),strength_preview=False):
        if kind == 'cube':
            record = self.store.get_mapping_record(mapping_id)
            if not self.store.supports_fixed_cube(record):
                raise ValueError('当前参考需要随画面位置调色或启用了纯黑白处理，请选择图片或视频。')
            if strength == 0 and is_neutral(normalize(adjustments)):
                raise ValueError('当前画面使用原色，可直接用原片；应用调色或微调后再导出 CUBE。')
        cuts = normalize_video_cut_frames(video_cut_frames)
        if (cuts or strength_preview) and (kind != 'mp4' or not self.temporal_enabled):
            raise ValueError('切镜标记和播放预览仅用于支持视频平滑的 MP4 任务')
        self.store.get_prepared(mapping_id)
        options = {'video_cut_frames': cuts} if cuts else {}
        if strength_preview:
            options['strength_preview'] = True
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

    def _run(self,identifier,mapping,source):
        directory=self.store.root/'jobs'/identifier;decoder=encoder=None;log=None
        try:
            with self.lock:
                job=self.jobs[identifier]
                if job['status']=='cancelled':return
                job.update(status='running',duration_seconds=source['metadata'].get('duration_seconds'));self._persist(job)
            kind=job['kind'];partial=directory/('partial.'+kind)
            if kind=='png':
                rgb,meta=self.store.decode(source)
                output=self.store.render(job['mapping_id'],rgb,job['strength'],job['adjustments'])
                Image.fromarray(output).save(partial,format='PNG')
                settings=dict(width=rgb.shape[1],height=rgb.shape[0],format='RGB8 PNG',color='prepared sRGB',lossless=True)
            elif kind == 'cube':
                partial.write_text(aligned_cube_text(mapping, job['strength'], job['adjustments']),
                                   encoding='ascii', newline='\n')
                settings = dict(size=64, color_space='sRGB SDR', mapping_scope='certified_same_frame_fixed',
                                combined_final_strength=True, includes_manual_adjustments=True)
            else:
                selected=self.store.get_prepared(job['mapping_id'])
                fixed=selected if isinstance(selected,PreparedAligned) else None
                monochrome = self.store.monochrome_reference and selected.diagnostics['reference_monochrome']
                first,_=self.store.decode(source,0);height,width=first.shape[:2]
                strength_preview = job.get('strength_preview', False)
                if strength_preview:
                    scale = min(1., 480 / max(width, height))
                    width = max(2, int(width * scale) // 2 * 2)
                    height = max(2, int(height * scale) // 2 * 2)
                encoded_width = width * 2 if strength_preview else width
                reference=self.store.get_media(self.store.get_mapping_record(job['mapping_id'])['reference_id'])
                ref,original_ref,_=self.store.decode_reference(reference)
                duration=source['metadata'].get('duration_seconds',0)
                log=(directory/'ffmpeg.log').open('wb');flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
                decoder_args=[str(media.ffmpeg_path()),'-v','error','-nostdin','-i',source['path'],'-an','-vf',f'fps=30,scale={width}:{height}','-pix_fmt','rgb24','-f','rawvideo','pipe:1']
                encoder_args=[str(media.ffmpeg_path()),'-v','error','-nostdin','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{encoded_width}x{height}','-r','30','-i','pipe:0','-i',source['path'],'-map','0:v:0','-map','1:a:0?','-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2,scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p','-c:v','libx264','-crf','18','-c:a','aac','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv','-movflags','+faststart',str(partial)]
                with self.lock:
                    if job['status']=='cancelled':return
                    decoder=subprocess.Popen(decoder_args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=log,creationflags=flags)
                    self.processes[identifier]=decoder
                    encoder=subprocess.Popen(encoder_args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log,creationflags=flags)
                    self.encoders[identifier]=encoder
                count=0;frame_size=width*height*3;temporal=self.temporal_state() if fixed is None else None
                cuts = set(job.get('video_cut_frames', ()))
                applied_cuts = []
                while True:
                    with self.lock:
                        if job['status']=='cancelled':return
                    raw=bytearray()
                    while len(raw)<frame_size:
                        chunk=decoder.stdout.read(frame_size-len(raw))
                        if not chunk:break
                        raw.extend(chunk)
                    if not raw:break
                    if len(raw)!=frame_size:raise ValueError('视频解码帧不完整')
                    rgb=np.frombuffer(raw,np.uint8).reshape(height,width,3)
                    with self.store.render_lock:
                        if count in cuts and temporal is not None and job['strength'] > 0:
                            temporal.reset()
                            applied_cuts.append(count)
                        output=grade_video_frame(self.store.engine,rgb,ref,job['strength'],job['adjustments'],
                                                 temporal,fixed,original_reference=original_ref,
                                                 monochrome_reference=monochrome)
                    if strength_preview:
                        output = np.concatenate((rgb, output), axis=1)
                    encoder.stdin.write(output.tobytes());count+=1
                    with self.lock:
                        job['progress']=min(.99,count/max(1,duration*30))
                        if count%15==0:self._persist(job)
                encoder.stdin.close();encoder.stdin=None
                if decoder.wait(timeout=30) or encoder.wait(timeout=120):raise ValueError('视频编解码失败，请查看导出记录')
                if count==0:raise ValueError('视频未解码出任何帧')
                if cuts and max(cuts) >= count:
                    raise ValueError(f'切镜标记超出实际视频范围，最后一帧为 {count - 1}。请删除超出范围的标记后重试。')
                settings=dict(width=encoded_width,height=height,frames=count,fps=30,frame_rate_policy='Resampled to constant 30fps',
                    algorithm='Certified same-frame fixed affine LUT' if fixed is not None else 'Recompute spatial grid per frame from constant reference',audio='First optional source audio track, AAC',
                    temporal=temporal.settings() if temporal is not None else None,
                    encoding='Lossy H264 CRF18/YUV420p, SDR BT709 limited',output_metadata=media.probe_media(partial))
                if cuts:
                    settings.update(video_cut_frames=sorted(cuts),video_cut_frames_applied=applied_cuts)
                if strength_preview:
                    settings['preview_panel_width'] = width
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
            for name in ['partial.png','partial.mp4','partial.cube']:(directory/name).unlink(missing_ok=True)
