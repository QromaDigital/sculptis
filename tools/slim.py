"""slim.py IN OUT: the compiler's output, made smaller. Code that runs once per script is built for size, and a failed
safety check ends the program with one line in place of a trace (the checks themselves stay)."""
import glob, os, re, sys
src, out = sys.argv[1:3]
os.makedirs(out, exist_ok=True)
HOT = re.compile(r'sculptis\.(csg|mesh|math|decimate|elementary)\.|sculptis\.render\.(?!render[_$]|par_rows|bloom|set_pixel|meter)|sculptis\.export\.(deflate|png_|adler|crc|add\b|lit|BitWriter)|\$std\.(rt\.(buf|block|vec|cell|slice|mem)|sort|Vec|math|simd)|retain|_alloc')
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
