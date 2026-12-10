"""Restore the pinned, integrity-checked KaTeX distribution for self-hosted assets."""
import base64,hashlib,io,tarfile
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parents[1]
def ensure_renderer(destination=None):
    source=ROOT/'site/vendor/katex'
    target=Path(destination) if destination else source
    metadata=(source/'VERSION').read_text(encoding='utf-8').splitlines()
    url=next(x.removeprefix('Source: ') for x in metadata if x.startswith('Source: '))
    integrity=next(x.removeprefix('Integrity: ') for x in metadata if x.startswith('Integrity: '))
    if target.joinpath('katex.min.js').exists() and target.joinpath('fonts/KaTeX_Main-Regular.woff2').exists():return target
    if not url.startswith('https://registry.npmjs.org/katex/-/'):raise ValueError('Unexpected math dependency source')
    response=requests.get(url,timeout=(10,90));response.raise_for_status()
    actual='sha512-'+base64.b64encode(hashlib.sha512(response.content).digest()).decode()
    if actual!=integrity:raise ValueError('Math dependency integrity mismatch')
    target.mkdir(parents=True,exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(response.content),mode='r:gz') as archive:
        for member in archive.getmembers():
            name=member.name
            if name in ['package/dist/katex.min.js','package/dist/katex.min.css'] or (name.startswith('package/dist/fonts/') and name.endswith(('.woff2','.woff','.ttf'))):
                relative=name.removeprefix('package/dist/')
                path=(target/relative).resolve()
                if not path.is_relative_to(target.resolve()):raise ValueError('Invalid asset path')
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(archive.extractfile(member).read())
    return target
if __name__=='__main__':
    ensure_renderer();print('Pinned KaTeX assets ready')
