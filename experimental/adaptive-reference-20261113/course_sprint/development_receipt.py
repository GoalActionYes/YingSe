"""Produce a non-image, no-path summary before opening the reserved photos."""
from fixtures import HERE, OLD, WORK, STUDY, save, read, hashfile


def main():
    cast = {}
    for name in ('cast-a','cast-b'):
        root = WORK/name
        checks = read(root/'checks.json')
        cast[name] = dict(summary=checks['summary'],readings=read(root/'first.json'),
                          checks=hashfile(root/'checks.json'))
    photo = {}
    for name in ('develop-b1','develop-b2'):
        root = WORK/name
        data = read(root/'measured.json')
        frozen = read(root/'frozen.json')
        rows = []
        for r in data['rows']:
            k = r['id']
            if hashfile(root/(k+'.png'))!=frozen['outputs'][k]['sha']:
                raise ValueError(k)
            rows.append(dict(id=k,ref=r['ref'],candidate=r['candidate']))
        photo[name] = dict(rows=rows,means=data['lut'],paired=data['paired'],frozen=data['frozen'])
    f = read(WORK/'develop-b2/frozen.json')
    repeat = read(WORK/'repeated-development/frozen.json')
    sha = {k:i['sha'] for k,i in f['outputs'].items()}
    if len(sha)!=35 or any(repeat['outputs'][k]['sha']!=v for k,v in sha.items()):
        raise ValueError('Repeat mismatch')
    model = read(WORK/'curve-b1/fit.json')
    prior = read(WORK/'sensitivity.json')
    ids = prior.pop('sources')
    study = read(STUDY/'design.json')
    return dict(protocol=hashfile(HERE/'protocol.md'),inputs=hashfile(OLD/'inputs.json'),
                repeated_outputs=sha,calibration=prior,cohort=[key for key,sha in ids],
                source_manifest=hashfile(WORK/'sensitivity.json'),model=model,
                photo=photo,cast=cast,reserved=dict(inputs=hashfile(STUDY/'inputs.json'),
                plan=hashfile(STUDY/'design.json'),excluded=study['excluded'],
                archive=study['checksum'],ids=[[r['target']['source'],r['donor']['source']]
                                              for r in study['rows'] if r['kind']=='scene']))


if __name__=='__main__':
    save(WORK/'development.json',main())
