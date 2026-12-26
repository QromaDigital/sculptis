"""hot.py SCRIPT...: writes tools/hot.txt, the functions in the order in which order.py places them:
#BOOT, what --version uses; #HOT, what any of bench/parts uses; and each #PART, functions that the same kinds of runs use."""
import collections, os, pathlib, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
exe = os.path.abspath('build/ir/plain.exe'); tmp = tempfile.mkdtemp(); at = collections.defaultdict(list)
for m in re.finditer(r'^ 0001:[0-9a-f]{8} +(\S+) +([0-9a-f]{16})', open('build/ir/map.txt', errors='replace').read(), re.M): at[int(m[2], 16) - 0x140000000].append(m[1])
subprocess.run(['clang', '-O1', '-w', 'tools/used.c', '-o', tmp + '/used.exe'], check=True)
open(tmp + '/funcs', 'w').write('\n'.join('%x' % a for a in sorted(at)))
def run(job):
    n, args, cwd, stdin_b = job
    r = subprocess.run([tmp + '/used.exe', tmp + '/funcs', exe, *[a.replace('OUT', f'{tmp}/{n}') for a in args]],
                       cwd=cwd, input=stdin_b, capture_output=True)
    err = r.stderr.decode('utf-8', errors='replace')
    return {int(l.strip()[1:], 16) for l in err.splitlines() if re.fullmatch('@[0-9a-f]+', l.strip())}

ver_used = run((0, ['--version'], None, None))
ver_names = sorted({n for a in ver_used for n in at[a]})
jobs = {i: (i, ['eval', '--out', 'OUT.glb', s], None, None) for i, s in enumerate(sys.argv[1:], 1)}
small = [i for i, s in enumerate(sys.argv[1:], 1) if 'parts' in s]
inp = pathlib.Path('benchmarks/inputs').resolve()
def bench(n, args, script=None, cwd=tmp, stdin=None): jobs[n] = (n, args + ([str(inp / script)] if script else []), cwd, stdin)
for n, s in enumerate(('01_geodesic_emboss', '02_sketch2d_grille', '04_kinematic_clearance', '05_unwrap_islands', '06_decimate_lod', '08_shell_and_smooth')): bench(200 + n, ['eval', '--json'], s + '.pipe')
bench(210, ['eval', '--json'], '03_load_scene250.pipe', str(inp))
bench(211, ['mcp', '--local'], stdin=(inp / '07_mcp_session.jsonl').read_bytes())
bench(212, ['eval', '-q'] + [x for k in ('step', '3mf', 'gltf', 'ply', 'obj') for x in ('--out', 'part.' + k)], '09_export_part.pipe')
bench(213, ['lint'], '10a_lint_assembly.pipe')
bench(214, ['draw', '--out', 'plate.svg'], '10b_draw_plate.pipe')
bench(215, ['eval', '-q', '--draft', '--render', 'draft.png', '--size', '128'], '10c_render_scene.pipe')
bench(216, ['render', '--out', 'pt.png', '--size', '64', '--spp', '16'], '10c_render_scene.pipe')
users = collections.defaultdict(set)  # of each function: the runs that use it
def note(items):
    for n, used in items:
        for a in used: users[a].add(n)
with ThreadPoolExecutor(6) as pool:
    # Three times: what threads do when they wait for each other differs from run to run.
    for _ in range(3): note(zip(jobs, pool.map(run, jobs.values())))
bench(217, ['eval', '--json', '-'], stdin=b'units("mm")\ng = load("part.gltf")\nm = load("part.3mf")\np = load("part.ply")\no = load("part.obj")\n')
note([(217, run(jobs[217]))])
places = sorted(at); size = {a: b - a for a, b in zip(places, places[1:] + places[-1:])}
# Everything that any small model uses: in groups of their own, what few of them use made runs slower and saved 1% of the memory.
hot = {a for a in users if users[a] & set(small)}
# The others start as one group for each set of runs. Two groups are joined where that costs the least: a run waits for all of
# each group that it uses any of, some 7 ns a byte, and 100 us for each group.
groups = collections.defaultdict(set)
for a in users:
    if a not in hot and a not in ver_used: groups[frozenset(users[a])].add(a)
groups = [(set(k), v, sum(size[a] for a in v)) for k, v in groups.items()]
cost = lambda runs, n: len(runs) * (n * 7 + 100000)
while True:
    best = min(((cost(a[0] | b[0], a[2] + b[2]) - cost(a[0], a[2]) - cost(b[0], b[2]), i, j) for i, a in enumerate(groups) for j, b in enumerate(groups[:i])), default=(1,))
    if best[0] > 0 and min(g[2] for g in groups) >= 12000: break
    if best[0] > 0:  # too small to have pages of its own
        i = min(range(len(groups)), key=lambda i: groups[i][2])
        best = min((cost(groups[i][0] | b[0], groups[i][2] + b[2]) - cost(groups[i][0], groups[i][2]) - cost(b[0], b[2]), max(i, j), min(i, j)) for j, b in enumerate(groups) if j != i)
    a, b = groups.pop(best[1]), groups.pop(best[2]); groups.append((a[0] | b[0], a[1] | b[1], a[2] + b[2]))
def module(n):
    m = re.search(r'(sculptis\.\w+|\$std\.\w+)', n)
    return (m.group(1) if m else 'zzz', n)
def names(addresses): return sorted((n for a in addresses for n in at[a]), key=module)
groups.sort(key=lambda g: (-len(g[0]), -g[2]))
hot_names = sorted((n for a in hot - ver_used for n in at[a]), key=lambda n: module(n))
lines = ['#BOOT'] + ver_names + ['#HOT'] + hot_names
for runs, group, _ in groups: lines += ['#PART'] + names(group)
open('tools/hot.txt', 'w', newline='\n').write(''.join(n + '\n' for n in lines))
print(len(jobs), 'runs,', len(ver_used), 'boot +', len(hot), 'hot functions,', sum(size[a] for a in hot) // 1024, 'KB; parts of', [f'{g[2] // 1024} KB for {len(g[0])}' for g in groups])
