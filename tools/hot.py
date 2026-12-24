"""hot.py SCRIPT...: writes tools/hot.txt, the functions that ordinary runs use, which the packed program unpacks first.
Runs the program as it was before packing on every script, so build first. Run it again when much of the code has changed; an old list only costs time."""
import collections, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
exe = os.path.abspath('build/ir/plain.exe'); tmp = tempfile.mkdtemp(); at = collections.defaultdict(list)
for m in re.finditer(r'^ 0001:[0-9a-f]{8} +(\S+) +([0-9a-f]{16})', open('build/ir/map.txt', errors='replace').read(), re.M): at[int(m[2], 16) - 0x140000000].append(m[1])
subprocess.run(['clang', '-O1', '-w', 'tools/used.c', '-o', tmp + '/used.exe'], check=True)
open(tmp + '/funcs', 'w').write('\n'.join('%x' % a for a in at))
def run(job):
    n, args = job
    r = subprocess.run([tmp + '/used.exe', tmp + '/funcs', exe, *[a.replace('OUT', f'{tmp}/{n}') for a in args]], capture_output=True, text=True, errors='replace')
    return {int(l[1:], 16) for l in r.stderr.split('\n') if re.fullmatch('@[0-9a-f]+', l)}
jobs = [a for s in sys.argv[1:] for a in (['eval', s], ['eval', '-q', '--out', 'OUT.glb', s])]
jobs += [['eval', '--out', 'OUT.' + x, s] for s in sys.argv[1:4] for x in ('stl', '3mf', 'obj', 'step')] + [['eval', '--draft', '--render', 'OUT.png', s] for s in sys.argv[1:9]]
count = collections.Counter()
with ThreadPoolExecutor(6) as pool:
    for used in pool.map(run, enumerate(jobs)): count.update(used)
short = lambda n: re.sub(r'([0-9a-f]{6})[0-9a-f]{14,}', r'\1', n)
names = {short(n): c for a, c in count.items() if c >= 3 for n in at[a]}
open('tools/hot.txt', 'w', newline='\n').write(''.join(n + '\n' for n in sorted(names, key=lambda n: (-names[n], n))))
print(len(jobs), 'runs,', len(names), 'functions')
