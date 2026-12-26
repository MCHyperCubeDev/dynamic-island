"""Measure in-game frame times with liquid glass off vs on, through mcdk.

python tests/measure_glass_fps.py --session fps [--seconds 15] [--rounds 2]
python tests/measure_glass_fps.py --session fps --route   # moving player

Records the timestamp of every GameRenderTickEvent inside the game client,
alternates glass off/on so scene drift does not bias one side, and prints
FPS plus frame-time percentiles and spikes for each mode.

--route moves the player from game code along the same straight path for
every measurement (after one priming pass that generates the terrain), so
off and on see identical chunk loading, like a running player.
"""
import argparse
import json
import subprocess
import time

INSTALL = r'''
import time
import mod.client.extraClientApi as api
client = api.GetSystem("hp_dynamicisland", "hp_dynamicislandC")
class _FrameRecorder(object):
    def __init__(self):
        self.stamps = []
        self.recording = False
    def tick(self, args=None):
        if self.recording:
            self.stamps.append(time.clock())
if getattr(client, "_fps_recorder", None) is None:
    rec = _FrameRecorder()
    client._fps_recorder = rec
    client.ListenForEvent(api.GetEngineNamespace(), api.GetEngineSystemName(),
                          "GameRenderTickEvent", rec, rec.tick)
_result = {"glass": client.islandGlass is not None, "top": api.GetTopUI()}
'''

TOP = r'''
import mod.client.extraClientApi as api
_result = {"top": api.GetTopUI()}
'''

SET_MODE = r'''
import mod.client.extraClientApi as api
client = api.GetSystem("hp_dynamicisland", "hp_dynamicislandC")
glass = client.islandGlass
ok = glass.SetVisible(%s) if glass is not None else False
_result = {"ok": bool(ok)}
'''

START = r'''
import mod.client.extraClientApi as api
client = api.GetSystem("hp_dynamicisland", "hp_dynamicislandC")
rec = client._fps_recorder
rec.stamps = []
rec.recording = True
glass = client.islandGlass
_result = {"active": bool(glass is not None and glass.active), "top": api.GetTopUI()}
'''

READ = r'''
import mod.client.extraClientApi as api
client = api.GetSystem("hp_dynamicisland", "hp_dynamicislandC")
rec = client._fps_recorder
rec.recording = False
s = rec.stamps
d = sorted([(s[i + 1] - s[i]) * 1000.0 for i in range(len(s) - 1)])
glass = client.islandGlass
def pct(p):
    return round(d[min(len(d) - 1, int(len(d) * p))], 2) if d else None
_result = {
    "frames": len(d),
    "fps": round(len(d) / (s[-1] - s[0]), 1) if len(s) > 1 else None,
    "p50_ms": pct(0.50), "p95_ms": pct(0.95), "p99_ms": pct(0.99),
    "max_ms": round(d[-1], 2) if d else None,
    "spikes_over_25ms": len([x for x in d if x > 25.0]),
    "glass_active": bool(glass is not None and glass.active),
    "glass_error": client.liquidGlass.last_error if client.liquidGlass else None,
    "top": api.GetTopUI(),
}
'''

# Server side: fly the player along +x from a fixed origin, set every tick.
ROUTE_INSTALL = r'''
import time
import mod.server.extraServerApi as sapi
system = sapi.GetSystem("hp_dynamicisland", "hp_dynamicislandS")
player = sapi.GetPlayerList()[0]
class _RouteMover(object):
    def __init__(self, player):
        self.player = player
        self.origin = None
        self.started = None
        self.duration = 0.0
        self.speed = 0.0
    def start(self, duration, speed):
        self.started = time.time()
        self.duration = duration
        self.speed = speed
        self.tick()
    def tick(self, args=None):
        if self.started is None:
            return
        elapsed = min(time.time() - self.started, self.duration)
        x, y, z = self.origin
        sapi.GetEngineCompFactory().CreatePos(self.player).SetFootPos(
            (x + self.speed * elapsed, y, z))
        if elapsed >= self.duration:
            self.started = None
mover = getattr(system, "_route_mover", None)
if mover is None:
    mover = _RouteMover(player)
    system._route_mover = mover
    system.ListenForEvent(sapi.GetEngineNamespace(), sapi.GetEngineSystemName(),
                          "OnScriptTickServer", mover, mover.tick)
if mover.origin is None:
    x, y, z = sapi.GetEngineCompFactory().CreatePos(player).GetFootPos()
    mover.origin = (x, 110.0, z)
sapi.GetEngineCompFactory().CreateFly(player).ChangePlayerFlyState(True)
_result = {"origin": list(mover.origin)}
'''

ROUTE_START = r'''
import mod.server.extraServerApi as sapi
system = sapi.GetSystem("hp_dynamicisland", "hp_dynamicislandS")
system._route_mover.start(%f, %f)
_result = {"moving": True}
'''

# Server side: stand the player on the ground with four targets around them.
SWEEP_SETUP = r'''
import mod.server.extraServerApi as sapi
factory = sapi.GetEngineCompFactory()
level = sapi.GetLevelId()
player = sapi.GetPlayerList()[0]
x, y, z = factory.CreatePos(player).GetFootPos()
x, z = int(x), int(z)
top = factory.CreateBlockInfo(level).GetTopBlockHeight((x, z), 0)
fy = top + 1
factory.CreateFly(player).ChangePlayerFlyState(False)
system = sapi.GetSystem("hp_dynamicisland", "hp_dynamicislandS")
mover = getattr(system, "_route_mover", None)
if mover is not None:
    mover.started = None
cmd = factory.CreateCommand(level)
for cx in range(x - 4, x + 5):
    for cz in range(z - 4, z + 5):
        cmd.SetCommand("/setblock %d %d %d grass" % (cx, fy - 1, cz), player)
        for cy in range(fy, fy + 4):
            cmd.SetCommand("/setblock %d %d %d air" % (cx, cy, cz), player)
cmd.SetCommand("/setblock %d %d %d chest" % (x, fy, z + 3), player)
cmd.SetCommand("/setblock %d %d %d furnace" % (x - 3, fy, z), player)
cmd.SetCommand("/setblock %d %d %d stone" % (x, fy, z - 3), player)
cmd.SetCommand("/kill @e[type=armor_stand]", player)
cmd.SetCommand("/summon armor_stand %d %d %d" % (x + 3, fy, z), player)
factory.CreatePos(player).SetFootPos((x + 0.5, fy, z + 0.5))
_result = {"foot": [x, fy, z]}
'''


def sweep_steps(seconds, dwell_ms=700):
    # yaw: 0 south(+z) chest, 90 west furnace, 180 north stone, -90 east stand
    targets = [0, 90, 180, -90]
    steps, elapsed, index = [], 0, 0
    while elapsed < seconds * 1000:
        steps.append({"do": "turn", "yaw": targets[index % 4], "pitch": 22,
                      "absolute": True})
        steps.append({"do": "wait", "ms": dwell_ms})
        steps.append({"do": "turn", "pitch": -60, "yaw": targets[index % 4],
                      "absolute": True})
        steps.append({"do": "wait", "ms": dwell_ms})
        elapsed += dwell_ms * 2
        index += 1
    return steps


def call_tool(session, tool, args, timeout=60):
    out = subprocess.run(
        ["mcdk", "call", tool, "--session", session, "--args", json.dumps(args),
         "--timeout", str(timeout)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout + 30)
    if out.returncode:
        raise RuntimeError(out.stderr or out.stdout)
    return json.loads(out.stdout)


def call(session, code, client=True, timeout=60):
    data = call_tool(session, "execute_code",
                     {"code": code, "is_client": client}, timeout)
    if data.get("isError"):
        raise RuntimeError(json.dumps(data, ensure_ascii=False))
    text = "".join(item.get("text", "") for item in data.get("content", []))
    marker = "Return value JSON:"
    if marker not in text:
        raise RuntimeError(text)
    return json.loads(text.split(marker, 1)[1])


def ensure_hud(session):
    escapes = 0
    for _ in range(30):
        top = call(session, TOP)["top"]
        if top == "hud_screen":
            return
        if top == "pause_screen" and escapes < 3:
            escapes += 1
            call_tool(session, "mc_input", {
                "op": "/key", "args": {"keys": "escape", "delivery": "post"}})
        time.sleep(1.5)
    raise RuntimeError("game is not on the HUD: " + top)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", default="fps")
    parser.add_argument("--seconds", type=float, default=15.0)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--warmup", type=float, default=3.0)
    parser.add_argument("--route", action="store_true")
    parser.add_argument("--sweep", action="store_true",
                        help="turn the camera across targets during recording")
    parser.add_argument("--speed", type=float, default=11.0,
                        help="route speed in blocks/s (sprint-flying ~11)")
    args = parser.parse_args()
    print("install:", json.dumps(call(args.session, INSTALL)))
    route_time = args.warmup + args.seconds
    if args.route:
        print("route:", json.dumps(call(args.session, ROUTE_INSTALL, client=False)))
        ensure_hud(args.session)
        print("priming route (generates terrain once)")
        call(args.session, ROUTE_START % (route_time, args.speed), client=False)
        time.sleep(route_time + 3.0)
    if args.sweep:
        print("sweep:", json.dumps(call(args.session, SWEEP_SETUP, client=False)))
        time.sleep(2.0)
    results = []
    for round_index in range(args.rounds):
        for mode in ("off", "on"):
            ensure_hud(args.session)
            call(args.session, SET_MODE % ("True" if mode == "on" else "False"))
            if args.route:
                call(args.session, ROUTE_START % (route_time, args.speed),
                     client=False)
            time.sleep(args.warmup)
            started = call(args.session, START)
            if args.sweep:
                call_tool(args.session, "mc_input", {
                    "op": "/run", "args": {"steps": sweep_steps(args.seconds),
                                           "delivery": "post"}},
                    timeout=int(args.seconds) + 60)
            else:
                time.sleep(args.seconds)
            stats = call(args.session, READ)
            row = {"round": round_index + 1, "mode": mode, "start": started,
                   "stats": stats}
            results.append(row)
            print(json.dumps(row))
            if args.route:
                time.sleep(1.0)
    call(args.session, SET_MODE % "True")
    for mode in ("off", "on"):
        rows = [r["stats"] for r in results if r["mode"] == mode
                and r["stats"]["top"] == "hud_screen"
                and r["stats"]["glass_active"] == (mode == "on")]
        if rows:
            avg = lambda key: round(sum(r[key] for r in rows) / len(rows), 2)
            print("SUMMARY %s valid=%d fps=%s p50=%s p95=%s p99=%s spikes=%s" % (
                mode, len(rows), avg("fps"), avg("p50_ms"), avg("p95_ms"),
                avg("p99_ms"), sum(r["spikes_over_25ms"] for r in rows)))
        else:
            print("SUMMARY %s valid=0" % mode)


if __name__ == "__main__":
    main()
