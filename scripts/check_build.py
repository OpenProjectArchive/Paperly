"""Validate both generated language editions and the exact JavaScript shipped to browsers."""
import re, subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1]
for locale,path,base in [('en',root/'dist/index.html','./'),('ko',root/'dist/ko/index.html','../')]:
    page=path.read_text(encoding='utf-8')
    assert f'<html lang="{locale}" translate="no">' in page
    assert f'<base href="{base}">' in page
    assert not re.search(r'__[A-Z_]+__',page), 'Unresolved build placeholder'
    assert 'assets/katex/katex.min.css' in page and 'assets/katex/katex.min.js' in page
    if locale=='en':
        interface=re.sub(r'<script>window.PAPERLY_INITIAL=.*?</script>','',page,flags=re.S)
        assert not re.search(r'[가-힣]',interface), 'English interface contains Korean text'
    for script in re.findall(r'<script>(.*?)</script>',page,re.S):
        subprocess.run(['node','--check','-'],input=script,text=True,encoding='utf-8',check=True)
print('PASS: English/Korean routes, base URLs, complete localization and shipped JavaScript syntax')
