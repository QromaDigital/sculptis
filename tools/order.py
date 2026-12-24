"""order.py DIR: writes DIR/order.txt, the functions of DIR/*.ll that ordinary runs use (tools/hot.txt), for the linker to put first."""
import glob, re, sys
short = lambda n: re.sub(r'([0-9a-f]{6})[0-9a-f]{14,}', r'\1', n)
bare = lambda n: re.sub(r'[_$][0-9a-f]{6,}.*', '', n)
names = {n for f in glob.glob(sys.argv[1] + '/*.ll') for n in re.findall(r'^define [^@\n]*@"?([^"(\s]+)', open(f, encoding='utf8').read(), re.M)}
hot = {n: i for i, n in enumerate(open('tools/hot.txt').read().split())}
now = {short(n) for n in names}
lost = {bare(n): i for n, i in hot.items() if n not in now}  # its hash has changed since: take all of that name
rank = {n: hot.get(short(n), lost.get(bare(n))) for n in names}
open(sys.argv[1] + '/order.txt', 'w').write('start\n' + '\n'.join(sorted((n for n in names if rank[n] is not None), key=lambda n: (rank[n], n))))
