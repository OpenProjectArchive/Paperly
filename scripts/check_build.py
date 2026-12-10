"""Validate both generated language editions and the exact JavaScript shipped to browsers."""
import re, subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1]
for locale,path,base in [('en',root/'dist/index.html','./'),('ko',root/'dist/ko/index.html','../')]:
    page=path.read_text(encoding='utf-8')
    assert f'<html lang="{locale}">' in page
    assert f'<base href="{base}">' in page
    assert not re.search(r'__[A-Z_]+__',page), 'Unresolved build placeholder'
    for script in re.findall(r'<script>(.*?)</script>',page,re.S):
        subprocess.run(['node','--check','-'],input=script,text=True,encoding='utf-8',check=True)
print('PASS: English/Korean routes, base URLs, complete localization and shipped JavaScript syntax')
