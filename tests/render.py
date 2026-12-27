"""render.py PROGRAM: what the MCP server does during a long picture, and glass that stands many panes deep."""
import json, os, queue, subprocess, sys, tempfile, threading, time
exe = os.path.abspath(sys.argv[1]); bad = 0
def check(name, ok, got=""):
    global bad
    if not ok: bad += 1; print(f"WRONG: {name}: {got}"[:400])

class Server:
    def __init__(self, cwd):
        self.p = subprocess.Popen([exe, "mcp", "--local"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=cwd); self.q = queue.Queue()
        threading.Thread(target=lambda: [self.q.put(json.loads(l)) for l in self.p.stdout], daemon=True).start()
    def send(self, *ms): self.p.stdin.write("".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in ms).encode()); self.p.stdin.flush()
    def until(self, id, wait=60):
        """All messages up to the answer to `id`."""
        got = []; end = time.time() + wait
        while not got or got[-1].get("id") != id: got.append(self.q.get(timeout=max(end - time.time(), .01)))
        return got

def call(id, name, token=None, **a):
    return {"id": id, "method": "tools/call", "params": {"name": name, "arguments": a, **({"_meta": {"progressToken": token}} if token is not None else {})}}
def ping(id): return {"id": id, "method": "ping"}
def cancel(id): return {"method": "notifications/cancelled", "params": {"requestId": id, "reason": "enough"}}

def server(tmp):
    s = Server(tmp); long = 'a = sphere(1) | mat("glass")\nrender(size=(640, 480), spp=50)'
    try:
        s.send(call(1, "eval", code=long)); s.until(1)
        # Progress and an answer to ping while it renders; what else comes waits its turn.
        s.send(call(2, "export", token='a "b"', path="a.png")); time.sleep(.3); s.send(ping("p1"), call(3, "inspect"), ping(4))
        got = s.until(3); ids = [m.get("id") for m in got if "id" in m]; ps = [m["params"] for m in got if m.get("method") == "notifications/progress"]
        check("ping is answered during a picture, and the rest in turn", ids == ["p1", 4, 2, 3], ids)
        check("the picture still comes", got[[m.get("id") for m in got].index(2)]["result"]["content"][1]["type"] == "image")
        check("progress is sent", len(ps) > 0, got[:3])
        check("progress has the client's token", all(p["progressToken"] == 'a "b"' for p in ps), ps[:2])
        done = [p["progress"] for p in ps]
        check("progress goes up and stays under its total", all(a < b for a, b in zip(done, done[1:])) and all(0 < p["progress"] < p["total"] for p in ps), ps[:5])
        # Nobody asked for progress, so there is none. The last ping comes in the same write as the call.
        s.send(call(5, "export", path="a.png", size=512), ping(6)); got = s.until(5); check("no progress without a token", [m.get("id") for m in got] == [6, 5], [m.get("id") for m in got])
        # Cancelling: another request's id does nothing; the right one stops the picture, which gets no answer and no file.
        s.send(call(7, "eval", edits=[["spp=50", "spp=60000"]])); s.until(7)
        s.send(call(8, "export", token=9, path="never.png")); time.sleep(.5); s.send(cancel("8"), cancel(7), ping(10)); s.until(10); time.sleep(1.5)
        check("only its own id stops a picture", all("id" not in m for m in list(s.q.queue)), list(s.q.queue)[:2])
        t = time.time(); s.send(cancel(8), call(11, "inspect")); got = s.until(11, 30)
        check("a cancelled picture gets no answer", [m["id"] for m in got if "id" in m] == [11], got[:3]); check("it stops soon", time.time() - t < 8, time.time() - t)
        check("a cancelled picture writes no file", not os.path.exists(os.path.join(tmp, "never.png")))
        s.send(call(12, "export", path="b.png", size=64, fast=True)); check("the next picture is fine", not s.until(12)[-1]["result"]["isError"])
    finally: s.p.kill()

def mean(tmp, n, more):
    """How bright the middle of a wall behind n panes of glass is, as (red, green, blue)."""
    f = os.path.join(tmp, f"{n}{len(more)}.y4m")
    text = ('wall = box(4,0.05,3,at=(0,1.5,1.5)) | mat("w", color=(0.8,0.4,0.1))\n' + (f'g = box(3,0.02,2.4,at=[(0,-0.1*i,1.3) for i in range({n})]) | mat("glass")\n' if n else "")
            + f'light("area", at=(-3,-4,6), look=(0,0,0), power=500, size=2)\ncamera((0,-7,1.6), (0,0,1.3), fov=30)\nrender(size=(64,64), spp=128, exposure=0{more})\n')
    r = subprocess.run([exe, "eval", "-q", "--scene", "--render", f, "-"], input=text.encode(), capture_output=True, timeout=60)
    b = open(f, "rb").read(); i = b.index(b"FRAME") + 6; w = [b[i + y * 64 + x] for y in range(24, 40) for x in range(24, 40)]
    check(f"{n} panes render", r.returncode == 0, r.stderr); return sum(w) / len(w)

with tempfile.TemporaryDirectory() as tmp:
    server(tmp)
    want, got, short = mean(tmp, 16, ", bounces=64"), mean(tmp, 16, ""), mean(tmp, 16, ", bounces=12")
    check("16 panes are as clear as with bounces=64", abs(got - want) < 6, (got, want))
    check("bounces= is still a limit", abs(short - want) > 15, (short, want))
print(f"render: {bad} wrong"); sys.exit(bad > 0)
