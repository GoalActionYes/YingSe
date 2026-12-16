"""Course renderer safeguards. No filenames, evaluation inputs or semantic masks."""
import numpy as np

LUMA = np.array([.2126, .7152, .0722], dtype=np.float32)


def palette(reference):
    """Only accept a near-monochromatic warm/cool palette spanning several tone bands.

    Estimate the neutral axis from robust conditional channel medians. This
    models a look, not the physical illuminant. Natural skies and objects that
    dominate just one band do not suffice. No matching against the target.
    """
    h, w = reference.shape[:2]
    if min(h, w) < 48:
        return None
    step = max(1, int(np.ceil(np.sqrt(h*w/100000))))
    x = reference[::step, ::step].reshape(-1, 3).astype(np.float32)
    y = x @ LUMA
    valid = (y >= 15) & (y <= 240)
    if valid.sum() < max(500, len(x)*.45):
        return None
    x, y = x[valid], y[valid]
    diff = x[:, 0] - x[:, 2]
    direction = 1 if np.median(diff) > 0 else -1
    span = direction * diff
    # Evidence must occur in shadows, midtones and highlights, in the same
    # direction. Keep the green component inside the red/blue envelope.
    ordered = (x[:, 0]-x[:, 1])*direction >= -5
    ordered &= (x[:, 1]-x[:, 2])*direction >= -5
    if np.mean((span >= 25) & ordered) < .85:
        return None
    if np.percentile(y, 95) - np.percentile(y, 5) < 85:
        return None
    floors = []
    for a,b in ((15,85),(85,160),(160,241)):
        band = (y >= a) & (y < b)
        if band.sum() < max(48, len(y)*.035):
            return None
        floors.append(float(np.percentile(span[band], 25)))
    if min(floors) < 25 or floors[1] < 70:
        return None
    # Curve endpoints stay neutral. Do not extrapolate a bright cast into
    # absolute black. Pool neighbouring bins before interpolation.
    levels = [0.]
    values = [np.zeros(3)]
    for center in range(16, 241, 16):
        take = np.abs(y-center) <= 10
        if take.sum() < 32:
            continue
        at = float(np.median(y[take]))
        if at > levels[-1]+1:
            levels.append(at)
            values.append(np.median(x[take], axis=0))
    levels.append(255.)
    values.append(np.full(3, 255.))
    table = np.maximum.accumulate(np.array(values), axis=0)
    gray = np.linspace(0., 255., 17)
    axis = np.stack([np.interp(gray, levels, channel) for channel in table.T], axis=1)
    # Retain some source chroma, including for strongly complementary footage.
    return np.column_stack((axis / 255., np.full(17, .32))).astype(np.float32)


def reconcile(key, reference):
    if key['method'] != 'curve':
        return key
    axis = palette(reference)
    if axis is None:
        return key
    knots = np.asarray(key['knots'], np.float32)
    if knots.shape != axis.shape:
        return key
    return dict(key, knots=(.88 * axis + .12 * knots).tolist(), shared_palette=True)


def spatial_grade(rgb, graded, key):
    """Keep half the local response on highly coherent references only."""
    if not key:
        return graded
    from .tone_response import apply_curve
    curve = np.asarray(key['knots'], np.float32)
    result = np.empty_like(graded)
    for i in range(0, len(rgb), 192):
        rows = slice(i, i+192)
        global_rgb = apply_curve(rgb[rows], curve)
        result[rows] = (global_rgb.astype(np.uint16)+graded[rows]+1)//2
    return result


def _pair(rgb):
    # Never classify a single dark side, an all-black shot or a smooth
    # vignette as a pair of letterbox bars.
    n,w = rgb.shape[:2]
    if min(n,w) < 32:
        return (0,0)
    limit = n//5
    edges = []
    for face in (rgb, rgb[::-1]):
        if face[0].max() > 16:
            return (0,0)
        # Permit only isolated near-black compression noise in the bars.
        strip = face[:limit+1]
        # Test in small strips so a 4K frame with thin bars need not scan
        # the entire dark region of the shot on every playback frame.
        rows = []
        for i in range(0, len(strip), 32):
            part = strip[i:i+32]
            hits = np.flatnonzero((part.max(axis=(1,2))>16) |
                                  (np.count_nonzero((part>6).any(axis=2),axis=1) > .002*w))
            if len(hits):
                rows.append(i+int(hits[0]))
                break
        if not len(rows) or rows[0] < max(3, n*.012):
            return (0,0)
        size = int(rows[0])
        if np.mean(face[size:size+3].max(axis=2)>15) < .16:
            return (0,0)
        edges.append(size)
    return tuple(edges) if abs(edges[0]-edges[1]) <= 1 else (0,0)


def bars(rgb):
    return (*_pair(rgb), *_pair(rgb.swapaxes(0,1)))


def protect(rgb, result, edges=None):
    top, bottom, left, right = bars(rgb) if edges is None else edges
    if not any((top,bottom,left,right)):
        return result
    if not result.flags.writeable or np.shares_memory(result,rgb):
        result = result.copy()
    if top:
        result[:top] = rgb[:top]
    if bottom:
        result[-bottom:] = rgb[-bottom:]
    if left:
        result[:,:left] = rgb[:,:left]
    if right:
        result[:,-right:] = rgb[:,-right:]
    return result
