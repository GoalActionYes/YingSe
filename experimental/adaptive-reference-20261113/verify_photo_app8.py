"""Add the film App8 control, and verify historical App8 by direct inference."""
from pathlib import Path
import sys
from PIL import Image
import numpy as np
import torch
from five_way_photos import (BANK, SpatialEngine, checked, finish_spatial, read, rgb,
                             square_prediction)


def main(folder):
    torch.set_num_threads(4)
    engine = SpatialEngine("app8")
    for case in read(BANK/'predictions.json')['cases']:
        key, old = str(case['index']), case['outputs']['before']
        a,b = [rgb(folder/key/(s+'.png')) for s in ('original','reference')]
        if not np.array_equal(square_prediction(engine,a,b),rgb(checked(BANK/old['path'],old['sha256']))):
            raise ValueError('App8 mismatch '+key)
    p = folder/'film'
    a,b = [rgb(p/(s+'.png')) for s in ('original','reference')]
    result = finish_spatial(a,engine.prepare(a,b).apply(a),1.)
    f = p/'app8.png'
    if f.exists():
        if not np.array_equal(rgb(f),result):
            raise ValueError('Film mismatch')
    else:
        Image.fromarray(result).save(f)
    print('App8 controls verified',folder.name)


if __name__=='__main__':
    main(Path(sys.argv[1]))
