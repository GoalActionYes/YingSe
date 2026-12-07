"""Research: certify spatial correspondence before fitting a color transform.

Own algorithm, not native reconstruction. Separate spatial tile holdout.
"""
import numpy as np
from PIL import Image
from reference_color_app.contracts import Mapping



LINEAR_VERSION = "aligned-linear-rgb-v1"
LINEAR_MAX_PIXELS = 2_100_000
LUMA = np.array([.2126, .7152, .0722])


def linear_to_srgb(linear):
    return np.where(linear <= .0031308, linear * 12.92, 1.055 * linear**(1/2.4) - .055)


def srgb_to_linear(srgb):
    srgb = np.clip(srgb, 0, 1)
    return np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055)**2.4)


def _flat_residual(rgb):
    h, w = rgb.shape[:2]
    luminance = rgb[:h - h % 4, :w - w % 4] @ LUMA
    cells = luminance.reshape(h // 4, 2, 2, w // 4, 2, 2).transpose(0, 3, 1, 4, 2, 5)
    averages = cells.mean(axis=(-1, -2)).reshape(h // 4, w // 4, 4)
    flat = (averages.min(axis=-1) >= 12) & (averages.max(axis=-1) <= 243) & (np.ptp(averages, axis=-1) <= 3)
    residual = cells[..., 0, 0] + cells[..., 1, 1] - cells[..., 0, 1] - cells[..., 1, 0]
    return flat, residual


def _fit_linear(source, reference, gradient):
    rejected = dict(accepted=False, reason="Ill-conditioned color samples", gradient_correlation=gradient)
    h, w = source.shape[:2]
    if source.shape != reference.shape or h * w > LINEAR_MAX_PIXELS:
        return rejected
    source_linear = srgb_to_linear(source.astype(np.float32) / 255)
    reference_linear = srgb_to_linear(reference.astype(np.float32) / 255)
    y, x = np.ogrid[:h, :w]
    train = (y // 8 + x // 8) % 2 == 0
    exposed = ((source > 7) & (source < 247) & (reference > 7) & (reference < 247)).all(axis=-1)
    samples = train & exposed
    a, b = source_linear[samples][::4], reference_linear[samples][::4]
    if len(a) < 128 or np.linalg.cond(a) > 200:
        return rejected
    matrix = np.linalg.lstsq(a, b, rcond=None)[0]
    diagonal = np.diag(matrix)
    if (diagonal < .67).any() or (diagonal > 1.5).any() or np.max(np.abs(matrix - np.diag(diagonal))) > .15:
        return rejected

    prediction = linear_to_srgb(np.clip(source_linear @ matrix, 0, 1)) * 255
    error = np.abs(prediction - reference)
    holdout = error[~train]
    mae, p95 = float(holdout.mean()), float(np.quantile(holdout, .95))
    local = error.mean(axis=-1)
    max_tile = max(float(local[row:row+32, col:col+32].mean())
                   for row in range(0, h, 32) for col in range(0, w, 32))
    if mae > 1.5 or p95 > 4 or max_tile > 6:
        return rejected

    a_flat, a_detail = _flat_residual(np.rint(prediction))
    b_flat, b_detail = _flat_residual(reference)
    flat = a_flat & b_flat
    count = int(flat.sum())
    if count < 64:
        return rejected
    a, b = a_detail[flat].ravel(), b_detail[flat].ravel()
    if min(a.std(), b.std()) < .25:
        return rejected
    detail = float(np.corrcoef(a, b)[0, 1])
    if detail < .85:
        return rejected
    return dict(accepted=True, version=LINEAR_VERSION, matrix=matrix.tolist(), native_policy=False,
                gradient_correlation=gradient, holdout_mae=mae, holdout_p95=p95,
                holdout_pixels=int((~train).sum()), max_tile_mae=max_tile,
                detail_correlation=detail, detail_blocks=count)

def fit_aligned(source,reference,*,reference_alpha=None):
 for a in (source,reference):
  if not isinstance(a,np.ndarray) or a.dtype!=np.uint8 or a.ndim!=3 or a.shape[2]!=3 or min(a.shape[:2])<16:
   return dict(accepted=False,reason='Unsupported image dimensions or precision')
 h,w=source.shape[:2];rh,rw=reference.shape[:2]
 if abs((w/h)/(rw/rh)-1)>.01:return dict(accepted=False,reason='Different aspect ratios')
 size=(max(16,round(w*min(1,256/max(h,w)))),max(16,round(h*min(1,256/max(h,w)))))
 a=np.asarray(Image.fromarray(source).resize(size,Image.Resampling.BILINEAR)).astype(float)/255
 image=Image.fromarray(reference)
 if reference_alpha is None:
  valid=np.ones(a.shape[:2],dtype=bool)
 else:
  if reference_alpha.shape != reference.shape[:2] or reference_alpha.dtype != np.uint8:
   return dict(accepted=False,reason='Invalid reference alpha')
  image.putalpha(Image.fromarray(reference_alpha))
 image=image.resize(size,Image.Resampling.BILINEAR)
 if reference_alpha is not None:
  valid=np.asarray(image.getchannel('A'))==255
  image=image.convert('RGB')
 b=np.asarray(image).astype(float)/255
 ya=a@np.array([.299,.587,.114]);yb=b@np.array([.299,.587,.114])
 vertical=valid[1:]&valid[:-1];horizontal=valid[:,1:]&valid[:,:-1]
 ga=np.concatenate([np.diff(ya,axis=0)[vertical],np.diff(ya,axis=1)[horizontal]])
 gb=np.concatenate([np.diff(yb,axis=0)[vertical],np.diff(yb,axis=1)[horizontal]])
 if ga.size<128 or min(ga.std(),gb.std())<.005:return dict(accepted=False,reason='Insufficient spatial structure')
 correlation=float(np.corrcoef(ga,gb)[0,1])
 if correlation<.95:return dict(accepted=False,reason='Spatial structure differs',gradient_correlation=correlation)
 yy,xx=np.indices(ya.shape);training_tile=(xx//8+yy//8)%2==0
 train=(training_tile&valid).ravel();test=(~training_tile&valid).ravel()
 x=np.column_stack([a.reshape(-1,3),np.ones(a.shape[0]*a.shape[1])]);y=b.reshape(-1,3)
 if min(train.sum(),test.sum())<128:return dict(accepted=False,reason='Insufficient visible training and holdout pixels')
 if np.linalg.cond(x[train])>200:
  if reference_alpha is None:
   return _fit_linear(source,reference,correlation)
  return dict(accepted=False,reason='Ill-conditioned color samples')
 coefficients=[]
 for c in range(3):
  usable=train&(y[:,c]>2/255)&(y[:,c]<253/255)
  if usable.sum()<128:return dict(accepted=False,reason='Insufficient unclipped training pixels')
  coefficients.append(np.linalg.lstsq(x[usable],y[usable,c],rcond=None)[0])
 matrix=np.stack(coefficients,axis=1)
 error=np.abs(np.clip(x[test]@matrix,0,1)-y[test])*255
 all_error=(np.abs(np.clip(x@matrix,0,1)-y)*255).mean(axis=1).reshape(ya.shape)
 tile_errors=[]
 for j in range(0,ya.shape[0],8):
  for i in range(0,ya.shape[1],8):
   region=np.s_[j:j+8,i:i+8]
   if valid[region].any():tile_errors.append(float(all_error[region][valid[region]].mean()))
 diagnostics=dict(accepted=False,gradient_correlation=correlation,holdout_mae=float(error.mean()),
  holdout_p95=float(np.quantile(error,.95)),holdout_pixels=int(test.sum()),max_tile_mae=max(tile_errors),native_policy=False)
 if np.max(np.abs(matrix[3]))>.3 or np.max(np.sum(np.abs(matrix[:3]),axis=0))>3:
  return dict(diagnostics,reason='Color transform exceeds supported bounds')
 if diagnostics['holdout_mae']>1.5 or diagnostics['holdout_p95']>4:
  return dict(diagnostics,reason='Independent spatial holdout failed')
 if diagnostics['max_tile_mae']>6:return dict(diagnostics,reason='Local content or color mismatch')
 return dict(diagnostics,accepted=True,matrix=matrix.tolist(),version='aligned-affine-trial-v1')

def make_mapping(fit):
 if not fit.get('accepted'):raise ValueError('Uncertified transform')
 axis=np.linspace(0,1,64,dtype=np.float32);rgb=np.stack(np.meshgrid(axis,axis,axis,indexing='ij'),axis=-1)
 matrix=np.asarray(fit['matrix'])
 if fit.get('version')==LINEAR_VERSION:
  transformed=linear_to_srgb(np.clip(srgb_to_linear(rgb)@matrix,0,1)).astype(np.float32)
 else:
  x=np.concatenate([rgb,np.ones((*rgb.shape[:3],1),np.float32)],axis=-1)
  transformed=np.clip(x@matrix,0,1).astype(np.float32)
 return Mapping(np.stack([.2*rgb+.8*transformed,transformed]),dict(aligned_reference=fit))
