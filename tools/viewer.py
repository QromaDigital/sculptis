"""viewer.py: packs tools/viewer.html, the page that --out f.html writes, into src/viewer.blood. Run it after a change to the page.
The page may load nothing: its policy allows only the script and the style that are in it, by their hashes."""
import base64, hashlib, os, re, zlib
from deflate import deflate
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
page = open('tools/viewer.html', encoding='utf-8').read().replace('\r\n', '\n')
page = '\n'.join(line for line in (re.sub(r'^\s+', '', x) for x in page.split('\n')) if line and not line.startswith('// '))
page = re.sub(r'\s+// .*', '', page)
# Spaces around signs in the script, but not in its strings, shaders and patterns.
tight = lambda code: re.sub(r' ?([=*<>?:,;{}()&|]) ?', r'\1', code)
page = re.sub('(?<=<script>).*?(?=</script>)', lambda s: ''.join(part if k % 2 else tight(part) for k, part in enumerate(
    re.split(r"('(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`|(?<=\()/(?:\\.|[^/\\\n])+/)", s[0]))), page, flags=re.S)
allow = lambda tag: "'sha256-%s'" % base64.b64encode(hashlib.sha256(re.search(f'<{tag}>(.*?)</{tag}>', page, re.S)[1].encode()).digest()).decode()
policy = f"default-src 'none'; script-src {allow('script')}; style-src {allow('style')}; img-src data:; base-uri 'none'; form-action 'none'"
for old, new in (('<meta charset="utf-8">', f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{policy}">'),
                 ('<script>', '<script type="application/json" id="saved">@@SAVED@@</script>\n<script>')):
    assert page.count(old) == 1, old
    page = page.replace(old, new)
raw = page.encode(); packed = b'x\xda' + deflate(raw) + zlib.adler32(raw).to_bytes(4, 'big')
rows = [','.join(f'{b}u8' for b in packed[i:i + 32]) for i in range(0, len(packed), 32)]
with open('src/viewer.blood', 'w', encoding='utf-8', newline='\n') as f:
    f.write(f'''namespace sculptis.viewer

// Made by tools/viewer.py from tools/viewer.html: change that one.

pub const SIZE: u64 = {len(raw)}

pub const DATA: [u8; {len(packed)}] = [
''' + ',\n'.join(rows) + '\n]\n')
print(f'{len(raw)} bytes, {len(packed)} packed')
