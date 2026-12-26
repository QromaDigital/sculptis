"""hot.py SCRIPT...: writes tools/hot.txt with exact symbol names in three sections:
#BOOT (--version), #HOT (bench/parts + bench/large), and #WARM (general CAD/import/export/lint/draw/mcp)."""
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
ver_set = set(ver_names)
jobs = [(i, ['eval', '--out', 'OUT.glb', s], None, None) for i, s in enumerate(sys.argv[1:], 1)]
count = collections.Counter()
with ThreadPoolExecutor(6) as pool:
    for used in pool.map(run, jobs): count.update(used)
rest = {}
for a, c in count.items():
    for n in at[a]:
        if n not in ver_set:
            rest[n] = max(rest.get(n, 0), c)
hot_set = ver_set | set(rest)

warm_count = collections.Counter()
inp = pathlib.Path('benchmarks/inputs').resolve()
if inp.exists():
    warm_jobs = [
        (201, ['eval', '--json', str(inp / '01_geodesic_emboss.pipe')], tmp, None),
        (202, ['eval', '--json', str(inp / '02_sketch2d_grille.pipe')], tmp, None),
        (203, ['eval', '--json', str(inp / '03_load_scene250.pipe')], str(inp), None),
        (204, ['eval', '--json', str(inp / '04_kinematic_clearance.pipe')], tmp, None),
        (205, ['eval', '--json', str(inp / '05_unwrap_islands.pipe')], tmp, None),
        (206, ['eval', '--json', str(inp / '06_decimate_lod.pipe')], tmp, None),
        (207, ['mcp', '--local'], tmp, (inp / '07_mcp_session.jsonl').read_bytes()),
        (208, ['eval', '--json', str(inp / '08_shell_and_smooth.pipe')], tmp, None),
        (209, ['eval', '-q', '--out', 'part.step', '--out', 'part.3mf', '--out', 'part.gltf', '--out', 'part.ply', '--out', 'part.obj', str(inp / '09_export_part.pipe')], tmp, None),
        (210, ['lint', str(inp / '10a_lint_assembly.pipe')], tmp, None),
        (211, ['draw', '--out', 'plate.svg', str(inp / '10b_draw_plate.pipe')], tmp, None),
        (213, ['eval', '-q', '--draft', '--render', 'draft.png', '--size', '128', str(inp / '10c_render_scene.pipe')], tmp, None),
        (214, ['render', '--out', 'pt.png', '--size', '64', '--spp', '16', str(inp / '10c_render_scene.pipe')], tmp, None),
    ]
    for j in warm_jobs * 3:  # what threads do when they wait for each other differs from run to run
        warm_count.update(run(j))
    warm_count.update(run((212, ['eval', '--json', '-'], tmp, b'units("mm")\ng = load("part.gltf")\nm = load("part.3mf")\np = load("part.ply")\no = load("part.obj")\n')))
warm = {}
for a, c in warm_count.items():
    for n in at[a]:
        if n not in hot_set:
            warm[n] = max(warm.get(n, 0), c)

def warm_key(n):
    m = re.search(r'(sculptis\.\w+|\$std\.\w+)', n)
    return (m.group(1) if m else 'zzz', -warm[n], n)
ordered = ['#BOOT'] + ver_names + ['#HOT'] + sorted(rest, key=lambda n: (-rest[n], n)) + ['#WARM'] + sorted(warm, key=warm_key)
open('tools/hot.txt', 'w', newline='\n').write(''.join(n + '\n' for n in ordered))
print(len(jobs), 'runs,', len(ver_names), 'boot +', len(rest), 'hot +', len(warm), 'warm functions')
