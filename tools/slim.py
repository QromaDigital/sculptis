"""slim.py IN OUT: the compiler's output, made smaller. Code that runs once per script is built for size, and a failed
safety check ends the program with one line in place of a trace (the checks themselves stay)."""
import glob, os, re, sys
src, out = sys.argv[1:3]
os.makedirs(out, exist_ok=True)
# Code that only leads to the loops, and runs a few times.
LEADS = re.compile(r'sculptis\.(csg\.(union_tree|at_once|near_split|boolean_regions)|flat\.extrude|decimate\.decimate|gauge\.gap)\$')
HOT = re.compile(
    r'sculptis\.(math|spatial|decimate|flat|unwrap|gauge|blend|num|elementary)\.'
    r'|sculptis\.ops\.(voxel_sweep|separate_cells|surface_net|uniform_cell|only_on|shell|offset_raw|catmull_clark|subdiv|smooth|clip_convex|Side\.)'
    r'|sculptis\.shapes\.conform|sculptis\.extra\.lint_one'
    r'|sculptis\.mesh\.(make_icosphere|tri_mesh|even_mesh|even\b|Flats\.|weld|PGrid|is_watertight|is_clean_manifold|paired|clip_ears|Ears|bbox|tri_volume|scale|translate|merge|add_tri|normals|dup|shells|find|tri\b|quad\b|add_vert|face_normal|transformed|quad_split|splits|convexity)'
    r'|sculptis\.csg\.(local_polys|face_region|chain_region|triangulate_loops|ear_clip|bridge_pick|bridge_holes_fast|inside_cone_2d|seg_blocks_edge|loop_blocks|convex_merge|enters|may_cross|RayGrid|Grid|from_polys|try_quad_z_strip|inner_rect_z|all_apart|union_of|union_tree|mesh_sphere|spheres_overlap|cleanup|fix_tjunctions|thread_edges|split_nonmanifold|boxes_overlap|tri_box|tris_in|tris_near|cross2|poly_box|centroid|boolean_(?:regions|near|local|once|of|in|try|checked)|at_once|drop_unused|classify|sort_out|split_local|buckets|merge_fragments|open_dir|near_split|select_safe_keep|build_active_sub|stitch_safe|face_boxes_of|face_centroid_of)'
    r'|sculptis\.render\.(?!render[_$]|par_rows|set_pixel|meter|build_scene|frame_camera|prep_light)'
    r'|sculptis\.files\.(put_rounded|Fill\.(step_|seen|draw)|write_par)'
    r'|sculptis\.uv\.(inflate|byte|bit)'
    r'|sculptis\.read\.|sculptis\.text\.(word|find)|sculptis\.rt\.get_str|\$std\.(bytes\.|text\.find|find_|slice_eq)'
    r'|sculptis\.cli\.(load_mesh|line_point|line_face|parse_loaded_bytes)'
    r'|sculptis\.export\.(shade|weld|atan2_pos|deflate|png_|adler|crc|add\b|lit|BitWriter|push_points)'
    r'|\$std\.(pow_|rt\.(buf_grow|buf_regrow|buf_alloc|buf_free|vec_)|sort|Vec|math|simd|f64)'
    r'|retain|_alloc'
)
COLD_NOINLINE = re.compile(
    r'sculptis\.(cli|compact|mcp|web|draw|rig|anim|forms|sheet|paint|ledger|inset|uv)\.'
    r'|sculptis\.ops\.bevel'
    r'|sculptis\.export\.(glb|skeletons)'
    r'|__blood_(drop|dispose)_t_'
)
WHOLE = re.compile(r'sculptis\.(math|render|read|uv\.(inflate|byte|bit))')  # what the compiler may still build into its callers, however long
INTO = re.compile(r'sculptis\.math\.(lk|hashes)\b')  # so short that a call costs more than it does
TRAP = re.compile(r'^define .*@__blood_(trap_\w+|rt_trap)\(')
for f in glob.glob(src + '/*.ll'):
    raw_lines = open(f, encoding='utf8').readlines()
    lines = []
    i = 0
    n = len(raw_lines)
    while i < n:
        l = raw_lines[i]
        # tools/page.c has a faster fma for the web build and falls back on this one.
        if l.startswith('define ') and ' @fma(' in l:
            l = l.replace(' @fma(', ' @fma_slow(').replace('hidden ', '')
        if l.startswith('define '):
            l = l.replace(') cold ', ') ')  # the linker would put it apart from what order.py puts first
            if TRAP.match(l):
                lines += [l, '  call void @sculptis_stop()\n  unreachable\n}\n']
                i += 1
                while i < n and raw_lines[i] != '}\n': i += 1
                i += 1
                continue
            j = i + 1
            while j < n and raw_lines[j] != '}\n': j += 1
            body_lines = j - i
            sym = l.split('(')[0]
            is_hot = bool(HOT.search(sym)) and not LEADS.search(sym)
            if not is_hot:
                is_cold_ni = bool(COLD_NOINLINE.search(sym))
                if (is_cold_ni and body_lines > 15) or body_lines > 110:
                    l = l.replace(' alwaysinline', '')
                if 'alwaysinline' not in l:
                    l = l.replace(' align 64', '').replace(' inlinehint', '')
                    want_ni = ((is_cold_ni and body_lines > 15) or body_lines > 110) and ' noinline' not in l
                    attrs = (' noinline' if want_ni else '') + ' minsize optsize'
                    if ' #0' in l:
                        l = l.replace(' #0', attrs + ' #0', 1)
                    elif l.endswith(' {\n'):
                        l = l[:-3] + attrs + ' {\n'
            else:
                long = body_lines > 220 and not WHOLE.search(sym)
                if long:
                    l = l.replace(' alwaysinline', '').replace(' inlinehint', '')
                extra = ' noinline' if (long and ' noinline' not in l) else ''
                if INTO.search(sym) and 'alwaysinline' not in l: l = l.replace(' #0', ' alwaysinline #0', 1)
                l = l.replace(' align 64', ' align 16')
                if ' #0' in l:
                    l = l.replace(' #0', extra + ' "nooutline" #0', 1)
                elif l.endswith(' {\n'):
                    l = l[:-3] + extra + ' "nooutline" {\n'
        elif l.startswith('attributes #'):
            l = l.replace(' uwtable', '').replace('"frame-pointer"="non-leaf"', '"frame-pointer"="none"')
        lines.append(l)
        i += 1
    if any('@sculptis_stop' in l for l in lines):
        lines.append('\ndeclare void @sculptis_stop() cold noreturn\n')
    open(out + '/' + os.path.basename(f), 'w', encoding='utf8', newline='\n').writelines(lines)
