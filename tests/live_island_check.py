"""Opt-in real-engine acceptance. Requires an owned, running mcpy session.

python tests/live_island_check.py --session SESSION --output .runtime/island-check
No direct debug callbacks: each UI action uses a fresh snapshot and engine input.
"""
import argparse
import json
from pathlib import Path
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]
STATE = '''
import mod.client.extraClientApi as api
u = api.GetTopScreen()
def island_state(handle):
    if handle is None:
        return None
    control = u.GetBaseUIControl(handle.path)
    return {"path": handle.path, "size": list(control.GetSize()),
            "position": list(control.GetPosition()), "target": handle.target,
            "transparency": handle.transparency, "namespace": handle._namespace,
            "frames": len(handle.frames or []), "animations": len(handle._animations)}
_result = {"main": island_state(u.island), "peer": island_state(u.comparison),
           "width": u.width, "height": u.height, "hidden": u.hidden,
           "transparency": u.transparency,
           "status": u.GetBaseUIControl("/" + "debug_panel/status").asLabel().GetText(),
           "owners": len(u._dynamic_island_owner.islands)}
'''


class Acceptance:
    def __init__(self, session, output):
        self.session = session
        self.output = output
        self.output.mkdir(parents=True, exist_ok=True)
        self.events = []
        self.passed = []

    def cli(self, *args):
        command = ["mcpy", "--local", "--project", str(ROOT), "--non-interactive",
                   *args, "--json"]
        result = subprocess.run(command, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=130)
        data = json.loads(result.stdout)
        self.events.append({"command": list(args), "result": data})
        if result.returncode or not data.get("ok"):
            raise AssertionError(data)
        return data

    def py(self, code):
        result = self.cli("runtime", "py", "--session", self.session, "--side", "client",
                          "--code", code)
        if result.get("stderr"):
            raise AssertionError(result["stderr"])
        return result.get("value")

    def check(self, name, condition, evidence):
        if not condition:
            raise AssertionError({"check": name, "evidence": evidence})
        self.passed.append({"name": name, "evidence": evidence})
        print("PASS " + name, flush=True)

    def state(self):
        return self.py(STATE)

    def action(self, name, fraction=None):
        # Snapshot root is explicit: the custom screen has no discoverable canvas
        # BaseUIControl. Semantic labels avoid private callback invocation.
        step = {"action": "ui.click" if fraction is None else "ui.slide"}
        if fraction is not None:
            step["fraction"] = fraction
        code = '''
s = mcpy.ui.snapshot(root="/" + "debug_panel", limit=100, details=True)
assert s.get("ok"), s
nodes = [n for n in s["nodes"] if n["name"] == %s]
assert len(nodes) == 1, nodes
step = %s
step.update(node=nodes[0]["id"], snapshot=s["snapshot"])
_result = mcpy.input.run({"schema_version": 1, "steps": [step]})
''' % ("u" + ascii(name), repr(step))
        result = self.py(code)
        operation = result["operation_id"]
        deadline = time.monotonic() + 15
        while result["state"] not in ("completed", "failed", "cancelled", "unknown"):
            if time.monotonic() > deadline:
                raise AssertionError({"operation_timeout": operation})
            time.sleep(0.1)
            result = self.py("_result=mcpy.input.status(%r, details=True)" % operation)
        if result["state"] != "completed" or not result.get("released"):
            raise AssertionError(result)
        time.sleep(0.8)
        return self.state() if name != "关闭" else result

    def capture(self, name):
        return self.cli("screenshot", "--session", self.session, "--background-only",
                        "--output", str(self.output / (name + ".png")))

    def run(self):
        self.py('''
import mod.client.extraClientApi as api
from DislandScript.config import ModName, ClientSystemName
if api.GetTopScreen() is not None:
    api.PopScreen()
api.GetSystem(ModName, ClientSystemName).OnOpenIslandDebug({})
''')
        time.sleep(0.5)
        state = self.state()
        self.check("initial_creation", state["main"]["size"] == [66, 25], state)
        self.capture("01-initial")
        snapshot = self.py('_result=mcpy.ui.snapshot(root="/"+"debug_panel", limit=100, details=True)')
        actions = [n for n in snapshot["nodes"] if n.get("actions")]
        self.check("all_16_buttons_and_3_sliders_visible",
                   len(actions) == 19 and all(n["in_view"] for n in actions), snapshot)
        for name, size in (("音乐", [198, 108]), ("收回", [66, 25])):
            state = self.action(name)
            self.check("preset_" + name, state["main"]["size"] == size, state)
        state = self.action("width_slider", 0.6)
        state = self.action("height_slider", 0.5)
        self.check("size_sliders_stage_only", state["main"]["size"] == [66, 25]
                   and state["width"] > 150 and state["height"] > 50, state)
        state = self.action("动画应用")
        self.check("animated_size_actual", state["main"]["size"] == [state["width"], state["height"]]
                   and state["main"]["frames"] > 0, state)
        state = self.action("transparency_slider", 0.5)
        self.check("transparency_live_binding", abs(state["transparency"] - 0.5) < 0.06
                   and state["main"]["size"] == [state["width"], state["height"]], state)
        self.capture("02-transparent")
        state = self.action("立即应用")
        self.check("direct_size_clears_animation", state["main"]["frames"] == 0
                   and state["main"]["animations"] == 0, state)
        state = self.action("切换路径")
        self.check("mount_left", state["main"]["path"] == "/island_host/left/island_bg"
                   and state["main"]["frames"] == 0, state)
        state = self.action("切换路径")
        self.check("mount_right", state["main"]["path"] == "/island_host/right/island_bg", state)
        self.capture("03-right-mount")
        state = self.action("显示/隐藏")
        self.check("hide_state", state["hidden"], state)
        self.capture("04-hidden")
        state = self.action("显示/隐藏")
        self.check("show_preserves_state", not state["hidden"]
                   and abs(state["main"]["transparency"] - 0.5) < 0.06, state)
        state = self.action("双岛动画")
        self.check("two_instances", state["owners"] == 2 and state["peer"]["size"] == [150, 44]
                   and state["peer"]["namespace"] != state["main"]["namespace"], state)
        self.capture("05-two-islands")
        # Engine touch rejects an exact right-edge coordinate as clipped.
        state = self.action("transparency_slider", 0.99)
        self.check("peer_transparency_isolated", state["peer"]["transparency"] == 0.35
                   and state["main"]["transparency"] > 0.94, state)
        state = self.action("双岛动画")
        self.check("peer_independent_target", state["peer"]["size"] == [84, 44], state)
        state = self.action("移除副岛")
        self.check("remove_peer_only", state["peer"] is None and state["owners"] == 1, state)
        state = self.action("销毁")
        self.check("destroy_main", state["main"] is None and state["owners"] == 0, state)
        state = self.action("transparency_slider", 0.01)
        state = self.action("重建")
        self.check("recreate_initial_parameters", state["main"]["size"] == [state["width"], state["height"]]
                   and state["main"]["frames"] == 0 and state["main"]["transparency"] < 0.06, state)
        self.capture("06-recreated")
        self.py("_live_old=api.GetTopScreen(); _live_handles=list(_live_old._dynamic_island_owner.islands.values())")
        self.action("关闭")
        result = self.py("_result={'handles_released':all(h._owner is None and not h._animations for h in _live_handles), 'island':str(_live_old.island), 'top':str(api.GetTopScreen())}")
        self.check("close_releases_resources", result["handles_released"] and result["island"] == "None", result)
        self.py("api.GetSystem(ModName, ClientSystemName).OnOpenIslandDebug({})")
        time.sleep(0.5)
        state = self.state()
        self.check("reopen_resets_initial_state", state["main"]["size"] == [66, 25]
                   and state["owners"] == 1, state)
        self.capture("07-reopened")
        result = self.py('''
from DislandScript.client.island_api import AddIsland
u = api.GetTopScreen()
root_probe = AddIsland(u, "/", name="acceptance_root", width=25, height=25,
                       anchor="bottom_right", offset=(-8, -8))
control = u.GetBaseUIControl(root_probe.path)
root_data = {"size": list(control.GetSize()), "position": list(control.GetPosition()),
             "path": root_probe.path}
rejected = []
for kwargs in ({"parent_path":"/missing_acceptance_parent"},
               {"width":24}, {"width":float("nan")},
               {"parent_path":"/", "name":"acceptance_root"}):
    config = {"screen":u, "parent_path":"/island_host", "name":"acceptance_invalid"}
    config.update(kwargs)
    try:
        AddIsland(**config)
    except ValueError:
        rejected.append(True)
    else:
        rejected.append(False)
root_data["destroyed"] = root_probe.Destroy()
root_data["double_destroy"] = root_probe.Destroy()
root_data["rejected"] = rejected
root_data["owners"] = len(u._dynamic_island_owner.islands)
_result = root_data
''')
        self.check("canvas_root_mount_anchor_and_offset", result["size"] == [25, 25]
                   and result["path"] == "/acceptance_root"
                   and all(v >= 0 for v in result["position"]), result)
        self.check("engine_invalid_paths_sizes_and_duplicate_rejected", all(result["rejected"])
                   and result["destroyed"] and result["double_destroy"] and result["owners"] == 1, result)
        self.py('''
u = api.GetTopScreen()
u.island.SetTransparency(1.0)
assert u.island.transparency == 1.0
''')
        self.capture("08-fully-transparent")
        self.py('''
u.island.SetTransparency(0.0)
assert u.island.transparency == 0.0
''')
        self.capture("09-fully-opaque")
        self.check("exact_transparency_endpoints", True, {"transparent": "08-fully-transparent.png",
                                                           "opaque": "09-fully-opaque.png"})
        self.py('''
from DislandScript.client.island_spring import clock
u = api.GetTopScreen()
u.island.SetSize(66, 25, animated=False)
assert u.island.SetSize(198, 108, response=0.44, damping=0.8)
_spring_samples = []
def sample_motion(label):
    _spring_samples.append({"label":label, "size":list(u.GetBaseUIControl(u.island.path).GetSize())})
def reverse_motion():
    size = list(u.GetBaseUIControl(u.island.path).GetSize())
    ok = u.island.SetSize(66, 25)
    _spring_samples.append({"label":"reverse", "size":size, "ok":ok,
                            "start":u.island.frames[0][0], "velocity":u.island.frames[0][1]})
game = api.GetEngineCompFactory().CreateGame(api.GetLevelId())
game.AddTimer(0.05, sample_motion, "expand")
game.AddTimer(0.12, reverse_motion)
game.AddTimer(0.2, sample_motion, "reversing")
game.AddTimer(1.0, sample_motion, "settled")
''')
        time.sleep(1.2)
        samples = self.py("_result=_spring_samples")
        by_label = {s["label"]: s for s in samples}
        self.check("engine_animation_interrupt_preserves_current_size_and_velocity",
                   by_label["reverse"]["ok"]
                   and by_label["reverse"]["size"] == by_label["reverse"]["start"]
                   and max(abs(v) for v in by_label["reverse"]["velocity"]) > 1
                   and 66 < by_label["expand"]["size"][0] < 199
                   and by_label["settled"]["size"] == [66, 25], samples)

    def save(self, error=None):
        report = {"session": self.session, "passed": self.passed, "error": error,
                  "events": self.events}
        (self.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    acceptance = Acceptance(args.session, args.output.resolve())
    try:
        acceptance.run()
    except BaseException as error:
        acceptance.save(str(error))
        raise
    else:
        acceptance.save()
        print("PASS %d real-engine checks; report: %s" %
              (len(acceptance.passed), acceptance.output / "report.json"))
