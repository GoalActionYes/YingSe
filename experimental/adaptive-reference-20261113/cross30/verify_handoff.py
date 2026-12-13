from hashlib import sha256
from pathlib import Path
import json,re,subprocess
import numpy as np
from PIL import Image

base=Path(__file__).resolve().parent
ff=base.parent.parent/'.deps/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe'
w,h=640,360

def run(*argv,payload=None):
    return subprocess.check_output([str(ff),'-hide_banner','-loglevel','error','-xerror','-threads','2',*map(str,argv)],
                                   input=payload,cwd=base,timeout=45)

def raw(fname,filt=None):
    args=['-i',fname,'-map','0:v:0','-an','-fps_mode','passthrough']
    if filt: args+=['-vf',filt]
    return np.frombuffer(run(*args,'-pix_fmt','rgb24','-f','rawvideo','pipe:1'),np.uint8).reshape(-1,h,w,3)

def audio(fname):
    return np.frombuffer(run('-i',fname,'-map','0:a:0','-c:a','pcm_s16le','-f','s16le','pipe:1'),'<i2')

def err(image,goal):
    d=np.abs(image.astype(np.int16)-goal.astype(np.int16))
    f=d.mean(axis=(1,2,3))
    return {'whole_mae':float(f.mean()),'max_frame_mae':float(f.max()),'max_frame_p99':float(np.max(np.quantile(d.reshape(len(d),-1),.99,axis=1)))}

def board_read(fname,ref):
    with Image.open(fname) as i: return float(np.abs(ref.astype(np.int16)-np.array(i.convert('RGB'),dtype=np.int16)).mean())

def cube(input_frames):
    rgb=np.ascontiguousarray(input_frames.transpose(0,3,1,2)[:,[1,2,0]],dtype='<f4')/np.float32(255)
    rgb=np.ascontiguousarray(rgb)
    raw=run('-f','rawvideo','-pix_fmt','gbrpf32le','-video_size','640x360','-framerate','25','-i','pipe:0',
          '-vf','lut3d=file=yingse.cube:interp=tetrahedral','-pix_fmt','gbrpf32le','-f','rawvideo','pipe:1',payload=rgb.tobytes())
    assert len(raw)==rgb.nbytes, len(raw)
    a=np.frombuffer(raw,'<f4').reshape(rgb.shape)
    return np.rint(np.clip(a[:,[2,0,1]].transpose(0,2,3,1),0,1)*255).astype(np.uint8)

original=raw('target.mp4')
mp4_default=raw('yingse.mp4')
mp4=raw('yingse.mp4','scale=in_color_matrix=bt709:in_range=tv:out_range=full,format=rgb24')
mov_default=raw('yingse.mov')
mov=raw('yingse.mov','zscale=matrixin=709:primariesin=709:transferin=709:rangein=limited:primaries=709:transfer=iec61966-2-1:range=full,format=gbrp16le,format=rgb24')
ref=np.array(Image.open(base/'reference.png').convert('RGB'))
line=(base/'yingse.cube').read_text(encoding='ascii')
assert 'LUT_3D_SIZE 64' in line and len(re.findall(r'(?m)^\d+\.\d+ \d+\.\d+ \d+\.\d+$',line))==64**3
cube_native=cube(original)
# MP4 resamples using a 30fps timeline. Explicitly replay the same cadence for pixel comparison.
rgb_30=raw('target.mp4','fps=30,scale=640:360')
cube_30=cube(rgb_30)
assert len(original)==len(mov)==75 and len(mp4)==len(rgb_30)==90
a,b=audio('target.mp4'),audio('yingse.mov')
aac=audio('yingse.mp4')
assert len(a)==len(b) and len(a)>132000 and len(aac)>132000
def job(kind):
    return json.loads((base/f'{kind}-report.json').read_text(encoding='utf8'))['settings']
data={'scope':'3 s, real moving MediaPipe demo person with composite background and synthetic tone track. Previously used fixture.',
      'files':{f:sha256((base/f).read_bytes()).hexdigest() for f in ('target.mp4','reference.png','yingse.mp4','yingse.mov','yingse.cube')},
      'source':{'frames':len(original),'fps':25,'size':[w,h],'pcm_samples':len(a)},
      'mov':{'frames':len(mov),'fps':job('mov')['fps'],'codec':job('mov')['encoding'],'pcm_samples':len(b),'max_decoded_pcm_delta':int(np.abs(a.astype(np.int32)-b.astype(np.int32)).max()),
             'vs_independent_CUBE_rgb8':err(mov,cube_native)},
      'mp4':{'frames':len(mp4),'fps':job('mp4')['fps'],'has_audio':job('mp4')['output_metadata']['has_audio'],'pcm_samples':len(aac),
             'vs_independent_CUBE_rgb8':err(mp4,cube_30)},
      'cube': {'entries':64**3,'encoding':job('cube')['color_space'],'strength':100,'method':'FFmpeg tetrahedral at float input; round to RGB8 once'},
      'comparison_without_color_normalization':{'mp4':err(mp4_default,cube_30),'mov':err(mov_default,cube_native)},
      'at_same_frame_1s':{k:float(np.abs(v.astype(int)-ref).mean()) for k,v in [
          ('original',original[25]),('CUBE',cube_native[25]),('MOV',mov[25]),('MP4',mp4[30])]},
      'thresholds':{'max_frame_mean_rgb8':1.5,'max_mov_audio_sample_delta_s16':1,'preserve_editing_frames_and_rate':True}}
data['frame_and_audio_gate_passed']=data['mov']['max_decoded_pcm_delta']<=1 and data['mov']['fps']==25
data['render_replay_gate_passed']=max(data[k]['vs_independent_CUBE_rgb8']['max_frame_mae'] for k in ('mov','mp4'))<=1.5
for title,values,indexes in [('target',original,(0,25,65)),('MOV',mov,(0,25,65)),('MP4',mp4,(0,30,78)),('LUT',cube_native,(0,25,65))]:
    for i,index in enumerate(indexes):
        Image.fromarray(values[index]).save(base/'.build'/f'{title}-{i}.png')
(base/'交接核验.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({k:data[k] for k in ('source','mov','mp4','at_same_frame_1s','frame_and_audio_gate_passed','render_replay_gate_passed')},indent=2))
