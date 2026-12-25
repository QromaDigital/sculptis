"""slim.py IN OUT: the compiler's output, made smaller. Code that runs once per script is built for size, and a failed
safety check ends the program with one line in place of a trace (the checks themselves stay)."""
import glob, os, re, sys
src, out = sys.argv[1:3]
os.makedirs(out, exist_ok=True)
HOT = re.compile(
    r'sculptis\.(math|spatial|decimate|flat|unwrap|gauge|blend|num|elementary)\.'
    r'|sculptis\.shapes\.conform'
    r'|sculptis\.ops\.(bevel|voxel_sweep|separate_cells|surface_net|uniform_cell|only_on|shell|offset_raw|catmull_clark|subdiv|smooth)'
    r'|sculptis\.extra\.lint'
    r'|sculptis\.mesh\.(make_icosphere|tri_mesh|weld|PGrid|is_watertight|is_clean_manifold|paired|clip_ears|Ears|bbox|tri_volume|scale|translate|merge|add_tri|normals|dup|shells|find|tri\b|quad\b|add_vert|face_normal|transformed)'
    r'|sculptis\.csg\.(local_polys|face_region|chain_region|triangulate_loops|ear_clip|bridge_pick|loop_blocks|convex_merge|enters|may_cross|RayGrid|Grid|from_polys|try_quad_z_strip|inner_rect_z|all_apart|union_of|cleanup|fix_tjunctions|split_nonmanifold|boxes_overlap|tri_box|cross2|poly_box|centroid|boolean_|at_once|drop_unused|classify|sort_out|split_local|buckets)'
    r'|sculptis\.render\.(?!render[_$]|par_rows|set_pixel|meter|build_scene)'
    r'|sculptis\.files\.(put_rounded|Fill\.(step_|seen|draw)|write_par)'
    r'|sculptis\.uv\.inflate'
    r'|sculptis\.read\.(base64|mf3|glb|gltf|obj|ply|stl)'
    r'|sculptis\.cli\.(load_mesh|line_point|line_face|parse_loaded_bytes)'
    r'|sculptis\.export\.(deflate|png_|adler|crc|add\b|lit|BitWriter)'
    r'|\$std\.(rt\.(buf|block|vec|cell|slice|mem)|sort|Vec|math|simd|f64)'
    r'|retain|_alloc'
)
TRAP = re.compile(r'^define .*@__blood_(trap_\w+|rt_trap)\(')
for f in glob.glob(src + '/*.ll'):
    skip = False
    lines = []
    for l in open(f, encoding='utf8'):
        if skip:
            skip = l != '}\n'
            continue
        # tools/page.c has a faster fma for the web build and falls back on this one.
        if l.startswith('define ') and ' @fma(' in l:
            l = l.replace(' @fma(', ' @fma_slow(').replace('hidden ', '')
        if l.startswith('define '):
            l = l.replace(') cold ', ') ')  # the linker would put it apart from what order.py puts first
            if TRAP.match(l):
                lines += [l, '  call void @sculptis_stop()\n  unreachable\n}\n']
                skip = True
                continue
            if not HOT.search(l.split('(')[0]) and 'alwaysinline' not in l:
                l = l.replace(' align 64', '').replace(' inlinehint', '').replace(' #0', ' minsize optsize #0', 1)
            else:
                l = l.replace(' align 64', ' align 16').replace(' #0', ' "nooutline" #0', 1)
        elif l.startswith('attributes #'):
            l = l.replace(' uwtable', '')
        lines.append(l)
    if any('@sculptis_stop' in l for l in lines):
        lines.append('\ndeclare void @sculptis_stop() cold noreturn\n')
    open(out + '/' + os.path.basename(f), 'w', encoding='utf8', newline='\n').writelines(lines)
