"""server.py PROGRAM: starts the HTTP server on a free port, asks it right and wrong things, and stops it."""
import base64, http.client, json, os, socket, subprocess, sys, threading, time
exe = os.path.abspath(sys.argv[1]); bad = 0
s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
srv = subprocess.Popen([exe, 'serve', '--bind', f'127.0.0.1:{port}', '--workers', '3'], stderr=subprocess.DEVNULL)
def ask(method, path, body=None, headers={}):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=40)
    c.request(method, path, json.dumps(body) if isinstance(body, dict) else body, headers); r = c.getresponse(); return r.status, dict(r.getheaders()), r.read()
def raw(b, wait=5):
    c = socket.create_connection(('127.0.0.1', port), wait); c.sendall(b); out = b''
    try:
        while True:
            d = c.recv(65536)
            if not d: break
            out += d
    except OSError: pass
    return out.split(b'\r\n')[0]
def check(name, got, want):
    global bad
    if got != want: bad += 1; print(f'WRONG: {name}: want {want!r}, got {got!r}'[:400])
def ev(**k): return ask('POST', '/v1/eval', k)
try:
    for _ in range(100):
        try: ask('GET', '/health'); break
        except OSError: time.sleep(.05)
    check('health', json.loads(ask('GET', '/health')[2])['status'], 'ok')
    for q, w in (('', b'Sculptis'), ('?gbnf=1', b'root ::='), ('?dialect=compact', b'new ID'), ('?topic=stdlib', b'@stdlib')): check('spec' + q, w in ask('GET', '/spec' + q)[2], True)
    r = ev(code='a = box(2,1,1)'); check('eval', (r[0], json.loads(r[2])['parts']['a']['volume']), (200, 2))
    r = ev(code='new a box 2 1 1', dialect='compact', format='text'); check('compact text', (r[0], b'vol=2 ' in r[2]), (200, True))
    r = ev(code='a = box(2,1,1)', format='glb', unit='mm'); check('glb', (r[0], r[2][:4], r[1]['X-Sculptis-Watertight'], r[1]['X-Sculptis-Faces']), (200, b'glTF', 'true', '6'))
    for f, w in (('stl', b''), ('obj', b'# sc'), ('3mf', b'PK'), ('step', b'ISO'), ('svg', b'<svg'), ('png', b'\x89PNG'), ('usdz', b'PK'), ('html', b'<!DOCTYPE html>')):
        r = ev(code='a = box(2,1,1)', format=f, size=64); check(f, (r[0], r[2][:len(w)], len(r[2]) > 80), (200, w, True))
    r = ev(code='a = box(2,1,1)', format='png', size=64, fast=True); check('fast', (r[0], r[2][:4], r[2] != ev(code='a = box(2,1,1)', format='png', size=64)[2]), (200, b'\x89PNG', True))
    glb = ev(code='a = box(2,1,1,at=(5,0,0))', format='glb')[2]; b64 = base64.b64encode(glb).decode()
    r = ev(code='a = load("m.glb")', assets={'m.glb': b64}); check('asset', json.loads(r[2])['parts']['a']['volume'], 2)
    r = ask('POST', '/v1/process', {'asset_base64': b64, 'output_format': 'json', 'scale': [1, 2, 3], 'center_z0': True, 'yup': True}); p = json.loads(r[2])['parts']['asset']
    check('process', (round(p['volume'], 4), [round(x, 4) for x in p['bbox_min']]), (12, [-1, -1, 0]))
    for code in ('a = load("m.glb")', 'a = load("C:/Windows/win.ini")', 'a = load("../README.md")', 'include("build.sh")', 'a = nothing(1)', 'a = heightfield("d.csv")'):
        r = ev(code=code); check(code, (r[0], json.loads(r[2])['ok']), (422, False))
    for name, r in (('no code', ev(format='glb')), ('format', ev(code='a=box(1)', format='exe')), ('size', ev(code='a=box(1)', format='png', size=1e9)), ('unit', ev(code='a=box(1)', unit='x"); y(')), ('not JSON', ask('POST', '/v1/eval', 'hello'))): check(name, r[0], 400)
    check('404', ask('GET', '/x')[0], 404); check('405', ask('GET', '/v1/eval')[0], 405)
    check('chunked', raw(b'POST /v1/eval HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n'), b'HTTP/1.1 501 Not Implemented')
    check('too big', raw(b'POST /v1/eval HTTP/1.1\r\nContent-Length: 99999999\r\n\r\n'), b'HTTP/1.1 413 Payload Too Large')
    check('huge number', raw(b'POST /v1/eval HTTP/1.1\r\nContent-Length: 99999999999999999999999\r\n\r\n'), b'HTTP/1.1 413 Payload Too Large')
    check('two lengths', raw(b'POST /v1/eval HTTP/1.1\r\nContent-Length: 1\r\nContent-Length: 2\r\n\r\nx'), b'HTTP/1.1 400 Bad Request')
    check('long header', raw(b'GET /health HTTP/1.1\r\nX: ' + b'a' * 20000 + b'\r\n\r\n'), b'HTTP/1.1 431 Request Header Fields Too Large')
    check('many headers', raw(b'GET /health HTTP/1.1\r\n' + b'X: a\r\n' * 200 + b'\r\n'), b'HTTP/1.1 431 Request Header Fields Too Large')
    check('garbage', raw(b'\x00\x01\x02\r\n\r\n'), b'HTTP/1.1 400 Bad Request')
    r = ask('POST', '/v1/eval', json.dumps({'code': 'a = box(1,1,1)' + ' ' * 3000000}), {'Expect': '100-continue'}); check('large body', r[0], 200)
    got = []; ts = [threading.Thread(target=lambda i=i: got.append((i, json.loads(ev(code=f'a = box({i + 1},1,1)')[2])['parts']['a']['volume']))) for i in range(40)]
    [t.start() for t in ts]; [t.join() for t in ts]; check('forty at once', sorted(got), [(i, i + 1) for i in range(40)])
    # Killing the workers: new ones take their place.
    ps = subprocess.run(['powershell', '-NoProfile', '-Command', f'Get-CimInstance Win32_Process -Filter "ParentProcessId={srv.pid}" | % ProcessId'], capture_output=True, text=True).stdout.split()
    check('workers', len(ps), 3)
    for p in ps: subprocess.run(['taskkill', '/F', '/PID', p], capture_output=True)
    time.sleep(.5); check('after a crash', ask('GET', '/health')[0], 200)
    t = time.time(); [ev(code='a = box(1,1,1) | cut(cyl(0.2,2))') for _ in range(100)]; print(f'{(time.time() - t) * 10:.2f} ms a request')
finally:
    srv.kill(); srv.wait()
time.sleep(.3)
try: socket.create_connection(('127.0.0.1', port), .5); check('stopped', 'still open', 'closed')
except OSError: pass
print(f'server: {bad} wrong'); sys.exit(bad > 0)
