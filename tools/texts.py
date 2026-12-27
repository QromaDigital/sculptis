"""texts.py: the texts in src/packed.blood: scripts, file templates and what `sculptis spec` prints.

  python tools/texts.py K > FILE    text K: 0 to 4 are scripts, 5 the hardware macros, 6 the spec, 7 and on file templates
  python tools/texts.py K FILE      puts FILE in place of text K"""
import os, re, sys, zlib
from deflate import deflate
src = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../src/packed.blood')
s = open(src, encoding='utf-8').read(); k = int(sys.argv[1])
of = lambda name: re.search(name + r': \[u\d+; \d+\] = \[([^\]]*)\]', s)
starts = [int(x) for x in of('STARTS')[1].split(',')]
all_ = zlib.decompressobj(-15).decompress(bytes(int(x.strip()[:-2]) for x in of('DATA')[1].split(','))[2:])
texts = [all_[a:b] for a, b in zip(starts, starts[1:])]
if len(sys.argv) < 3: sys.stdout.buffer.write(texts[k]); sys.exit()
texts[k] = open(sys.argv[2], 'rb').read().replace(b'\r\n', b'\n'); starts = [sum(map(len, texts[:i])) for i in range(len(texts) + 1)]
assert starts[-1] < 65536, 'STARTS holds 16 bits'
data = bytes(2) + deflate(b''.join(texts), [starts[3], starts[4], starts[7]])
rows = ',\n'.join(','.join(f'{b}u8' for b in data[i:i + 32]) for i in range(0, len(data), 32))
s = s.replace(of('STARTS')[0], f'STARTS: [u16; {len(starts)}] = [{", ".join(map(str, starts))}]')
s = s.replace(of('DATA')[0], f'DATA: [u8; {len(data)}] = [\n{rows}\n]')
open(src, 'w', encoding='utf-8', newline='\n').write(s); print(f'{starts[-1]} bytes, {len(data)} packed')
