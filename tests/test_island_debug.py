import importlib
import builtins
import gc
import json
import struct
import sys
import unittest
import weakref
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "behavior_pack_eheMQ28N"))
UI = json.loads((ROOT / "resource_pack_0g2CrQ48/ui/dynamic_island.json").read_text("utf-8"))
BUTTONS = {
    name.split("@")[0]: value["property_bag"]
    for entry in UI["debug"]["controls"][1]["debug_panel"]["controls"]
    for name, value in entry.items() if "property_bag" in value
}


class System:
    def __init__(self, *args):
        self.ListenForEvent = Mock()
        self.NotifyToClient = Mock()
        self.NotifyToServer = Mock()
        self.UnListenAllEvents = Mock()


class Screen:
    def __init__(self, *args):
        self.controls = {}
        self.UpdateScreen = Mock()
        self.created = []
        self.removed = []
        self.fail_creation = False
        self.fail_removal = False

    def GetBaseUIControl(self, path):
        return self.controls.get(path)

    def GetChildrenName(self, parent):
        prefix = parent.rstrip("/") + "/"
        return [path[len(prefix):] for path in self.controls
                if path.startswith(prefix) and "/" not in path[len(prefix):]]

    def CreateChildControl(self, template, name, parent, force_update):
        self.created.append((template, name, parent, force_update))
        if self.fail_creation:
            return None
        parent_path = "/" if parent is None else next(
            path for path, control in self.controls.items() if control is parent)
        path = parent_path.rstrip("/") + "/" + name
        control = Mock()
        control.GetSize.return_value = (173.5, 76.25)
        if template == "dynamic_island.widget_slot":
            control.GetSize.return_value = (0, 0)
        elif template in ("dynamic_island.actions", "dynamic_island.widget_editor"):
            control.GetSize.return_value = (198, 108)
        bag = {}
        control.GetPropertyBag.side_effect = lambda: dict(bag)
        def set_bag(values):
            bag.update(values)
            return True
        control.SetPropertyBag.side_effect = set_bag
        self.controls[path] = control
        if template == "dynamic_island.island":
            for state in ("default", "hover", "pressed"):
                self.controls[path + "/" + state] = Mock()
            self.controls[path + "/weather"] = Mock()
        elif template == "dynamic_island.actions":
            for entry in UI["actions"]["controls"]:
                for child_name in entry:
                    child_path = path + "/" + child_name.split("@")[0]
                    self.controls[child_path] = Mock()
                    template_name = child_name.split("@", 1)[1].split(".", 1)[1]
                    definition = UI.get(template_name)
                    if definition is None:
                        definition = UI["debug_button"]
                    for entry in definition["controls"]:
                        visual = next(iter(entry)).split("@", 1)[0]
                        self.controls[child_path + "/" + visual] = Mock()
        elif template == "dynamic_island.widget_editor":
            for child in ("previous", "next", "title", "content",
                          "apply", "clear", "back"):
                self.controls[path + "/" + child] = Mock()
        elif template == "dynamic_island.widget_text_editor":
            self.controls[path + "/text"] = Mock()
        elif template == "dynamic_island.target_info":
            for child in ("name", "identifier"):
                self.controls[path + "/content/header/info/" + child] = Mock()
            self.controls[path + "/content/header/preview/item"] = Mock()
            self.controls[path + "/content/header/preview/doll"] = Mock()
            self.controls[path + "/content/header/preview"] = Mock()
            self.controls[path + "/content/header/info/entity_hearts"] = Mock()
            self.controls[path + "/content/header/info/entity_armor"] = Mock()
            for index in range(10):
                armor = path + "/content/header/info/entity_armor/armor_" + str(index)
                self.controls[armor] = Mock()
                self.controls[armor + "/full"] = Mock()
                self.controls[armor + "/half"] = Mock()
            self.controls[path + "/content/header/info/items"] = Mock()
            for index in range(20):
                heart = path + "/content/header/info/entity_hearts/heart_" + str(index)
                self.controls[heart] = Mock()
                self.controls[heart + "/red"] = Mock()
        elif template == "dynamic_island.target_item":
            self.controls[path + "/icon"] = Mock()
        elif template == "dynamic_island.target_container":
            for child in ("name", "identifier"):
                self.controls[path + "/content/" + child] = Mock()
            self.controls[path + "/content/grid"] = Mock()
            control.GetSize.return_value = (129, 78)
        elif template == "dynamic_island.target_container_cell":
            self.controls[path + "/icon"] = Mock()
            self.controls[path + "/count"] = Mock()
        elif template == "demo.compact":
            self.controls[path + "/label"] = Mock()
        elif template == "demo.editor":
            self.controls[path + "/value"] = Mock()
        return control

    def RemoveChildControl(self, child):
        if self.fail_removal:
            return False
        path = next(path for path, control in self.controls.items() if control is child)
        self.removed.append(path)
        del self.controls[path]
        for descendant in list(self.controls):
            if descendant.startswith(path + "/"):
                del self.controls[descendant]
        return True


class ViewBinder:
    BF_SliderChanged = 1
    BF_SliderFinished = 2
    BF_BindFloat = 4
    BF_BindInt = 8

    @staticmethod
    def binding(flags):
        def decorate(callback):
            callback.binding_flags = flags
            return callback
        return decorate


class ViewRequest:
    Refresh = object()


class IslandDebugTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        modules = {}
        for name in ("mod", "mod.client", "mod.server",
                     "mod.client.extraClientApi", "mod.server.extraServerApi"):
            modules[name] = ModuleType(name)
        cls.api = modules["mod.client.extraClientApi"]
        cls.api.GetScreenNodeCls = lambda: Screen
        cls.api.GetViewBinderCls = lambda: ViewBinder
        cls.api.GetViewViewRequestCls = lambda: ViewRequest
        cls.api.GetClientSystemCls = lambda: System
        modules["mod.server.extraServerApi"].GetServerSystemCls = lambda: System
        for api in (cls.api, modules["mod.server.extraServerApi"]):
            api.GetEngineNamespace = lambda: "Minecraft"
            api.GetEngineSystemName = lambda: "Engine"
        cls.modules = patch.dict(sys.modules, modules)
        cls.modules.start()
        cls.uiModule = importlib.import_module("DislandScript.client.IslandDebugUI")
        cls.islandModule = importlib.import_module("DislandScript.client.island_api")
        cls.hudModule = importlib.import_module("DislandScript.client.IslandHUD")
        cls.fpsModule = importlib.import_module("DislandScript.client.fps_widget")
        cls.targetModule = importlib.import_module(
            "DislandScript.client.target_info_widget")
        cls.clientModule = importlib.import_module(
            "DislandScript.client.hp_dynamicislandC")
        cls.springModule = importlib.import_module("DislandScript.client.island_spring")
        cls.uiClass = cls.uiModule.IslandDebugUI
        cls.hudClass = cls.hudModule.IslandHUD
        cls.clientClass = cls.clientModule.hp_dynamicislandC
        cls.serverClass = importlib.import_module(
            "DislandScript.server.hp_dynamicislandS").hp_dynamicislandS

    @classmethod
    def tearDownClass(cls):
        cls.modules.stop()

    def setUp(self):
        self.now = 0.0
        timer = patch.object(self.islandModule, "clock", lambda: self.now)
        timer.start()
        self.addCleanup(timer.stop)
        hud_timer = patch.object(self.hudModule, "clock", lambda: self.now)
        hud_timer.start()
        self.addCleanup(hud_timer.stop)
        fps_timer = patch.object(self.fpsModule, "clock", lambda: self.now)
        fps_timer.start()
        self.addCleanup(fps_timer.stop)
        target_timer = patch.object(self.targetModule, "clock", lambda: self.now)
        target_timer.start()
        self.addCleanup(target_timer.stop)
        client_timer = patch.object(self.clientModule, "clock", lambda: self.now)
        client_timer.start()
        self.addCleanup(client_timer.stop)
        self.api.GetLevelId = Mock(return_value="level")
        self.api.GetLocalPlayerId = Mock(return_value="player")
        self.api.GetTopUI = Mock(return_value="hud_screen")
        self.api.GetMinecraftEnum = Mock()
        self.api.GetEngineCompFactory = Mock()
        import LiquidGlass
        LiquidGlass._MANAGERS.clear()
        self.api.GetEngineCompFactory.return_value.CreateGame.return_value.GetFps.return_value = 60.0
        factory = self.api.GetEngineCompFactory.return_value
        factory.CreateCamera.return_value.PickFacing.return_value = {"type": "None"}
        factory.CreateCamera.return_value.GetPosition.return_value = (0, 64, 0)
        factory.CreateCamera.return_value.GetCameraAnchor.return_value = (0, 0, 0)
        factory.CreateCamera.return_value.GetForward.return_value = (0, 0, 1)
        factory.CreateCamera.return_value.GetFov.return_value = 80.0
        factory.CreateGame.return_value.GetScreenSize.return_value = (568, 296)
        factory.CreateGame.return_value.GetScreenViewInfo.return_value = (
            1704, 888, 0, 0)
        factory.CreatePostProcess.return_value.AddPostProcess.return_value = False
        (factory.CreateNeteaseWindow.return_value.RegisterSettingInst.return_value
         .GetToggleValue.return_value) = None
        factory.CreatePos.return_value.GetFootPos.return_value = (0, 64, 4)
        factory.CreateCollisionBox.return_value.GetSize.return_value = (0.6, 1.8)
        factory.CreateBlockInfo.return_value.GetBlock.return_value = (
            "minecraft:stone", 0)
        factory.CreateItem.return_value.GetItemHoverName.return_value = "Stone"
        factory.CreateEngineType.return_value.GetEngineTypeStr.return_value = (
            "minecraft:zombie")
        factory.CreateName.return_value.GetName.return_value = ""
        factory.CreateGame.return_value.GetChinese.return_value = "僵尸"
        factory.CreateGame.return_value.IsEntityAlive.return_value = True
        factory.CreateGame.return_value.GetRiderId.return_value = None
        factory.CreateAttr.return_value.isEntityOnGround.return_value = True
        factory.CreatePlayer.return_value.isInWater.return_value = False
        factory.CreateAttr.return_value.GetAttrValue.return_value = -1
        factory.CreateAttr.return_value.GetAttrMaxValue.return_value = -1
        for name in ("RegisterUIAnimations", "UnregisterUIAnimation", "RegisterUI", "CreateUI",
                     "PushScreen", "GetUI", "GetTopScreen", "PopScreen",
                     "HidePauseGUI", "HideChatGUI", "HideVoiceGUI", "HideEmoteGUI",
                     "HideFoldGUI", "HideReportGUI", "HideNeteaseStoreGui",
                     "HideChangePersonGui"):
            setattr(self.api, name, Mock(return_value=True))
        self.api.GetModConfigJson = Mock(return_value={})
        self.api.CreateUI.return_value = Mock()
        self.api.CreateUI.return_value.island.path = "/test_island"

    def test_target_preview_uses_engine_anchor_names(self):
        self.assertNotIn('"right_top"', json.dumps(UI, ensure_ascii=False))

    def makeUI(self):
        ui = self.uiClass("test", "island", {})
        ui.controls["/island_host"] = Mock()
        ui.controls["/island_host/left"] = Mock()
        ui.controls["/island_host/right"] = Mock()
        for entry in UI["debug"]["controls"][1]["debug_panel"]["controls"]:
            for name, definition in entry.items():
                control = Mock()
                control.GetPropertyBag.return_value = json.dumps(definition.get("property_bag", {}))
                ui.controls["/debug_panel/" + name.split("@")[0]] = control
        ui.Create()
        return ui, ui.controls["/island_host/island_bg"]

    def click(self, ui, name):
        ui.OnDebugButton({"ButtonPath": "/debug_panel/" + name})

    def apiClick(self, ui, name):
        ui.OnApiButton({"ButtonPath": "/debug_panel/" + name})

    def test_debug_api_controls_are_present_and_connected(self):
        ui, _ = self.makeUI()
        panel = UI["debug"]["controls"][1]["debug_panel"]
        definitions = {name.split("@")[0]: definition
                       for entry in panel["controls"] for name, definition in entry.items()}
        for name in ui.API_BUTTONS:
            self.assertIn(name, definitions)
            button = ui.controls["/debug_panel/" + name].asButton()
            button.SetButtonTouchUpCallback.assert_called_once_with(ui.OnApiButton)
            self.assertLessEqual(definitions[name]["offset"][1] + 22, panel["size"][1])
        for axis in ("Width", "Height"):
            slider = definitions[axis.lower() + "_slider"]
            self.assertEqual(slider["$slider_name"], "#IslandDebugUI.On" + axis + "Changed")
            self.assertEqual(slider["$slider_value_binding_name"],
                             "#IslandDebugUI.Get" + axis + "Value")
            self.assertEqual(getattr(ui, "On" + axis + "Changed").binding_flags,
                             ViewBinder.BF_SliderChanged | ViewBinder.BF_SliderFinished)
        ui.controls["/debug_panel/path_label"].asLabel().SetText.assert_called_with(
            "/island_host/island_bg")

    def test_debug_dimension_sliders_stage_then_apply_animated_or_direct(self):
        ui, control = self.makeUI()
        self.assertIs(ui.OnWidthChanged(1.0, False, None), ViewRequest.Refresh)
        self.assertIs(ui.OnHeightChanged(1.0, True, None), ViewRequest.Refresh)
        self.assertEqual((ui.width, ui.height), (300.0, 160.0))
        self.assertEqual((ui.GetWidthValue(), ui.GetHeightValue()), (1.0, 1.0))
        control.SetAnimation.assert_not_called()
        self.apiClick(ui, "apply_animated")
        self.assertEqual(ui.island.target, [300, 160])
        self.assertIsNotNone(ui.island.frames)
        ui.OnWidthChanged(-1, False, None)
        ui.OnHeightChanged(-1, False, None)
        self.assertEqual((ui.GetWidthValue(), ui.GetHeightValue()), (0.0, 0.0))
        self.apiClick(ui, "apply_direct")
        self.assertEqual(ui.island.target, [25, 25])
        self.assertIsNone(ui.island.frames)
        control.SetFullSize.assert_any_call("x", {"absoluteValue": 25.0})
        self.assertFalse(ui.island._animations)

    def test_debug_switch_paths_recreates_with_staged_initial_configuration(self):
        ui, control = self.makeUI()
        ui.OnWidthChanged(0.5, False, None)
        ui.OnHeightChanged(0.5, False, None)
        ui.OnTransparencyChanged(0.4, False, None)
        for parent in ("/island_host/left", "/island_host/right", "/island_host"):
            old_handle = ui.island
            self.apiClick(ui, "switch_mount")
            self.assertIsNone(old_handle._owner)
            self.assertEqual(ui.island.path, parent + "/island_bg")
            self.assertEqual(ui.island.target, [ui.width, ui.height])
            self.assertEqual(ui.island.transparency, 0.4)
            ui.controls[ui.island.path].SetAnimation.assert_not_called()
            ui.controls["/debug_panel/path_label"].asLabel().SetText.assert_called_with(
                parent + "/island_bg")

    def test_debug_destroy_stage_transparency_and_recreate(self):
        ui, _ = self.makeUI()
        self.apiClick(ui, "destroy_island")
        self.apiClick(ui, "destroy_island")
        self.assertIsNone(ui.island)
        self.click(ui, "music")
        self.apiClick(ui, "apply_animated")
        ui.controls["/debug_panel/status"].asLabel().SetText.assert_called_with("请先点击重建")
        ui.OnTransparencyChanged(0.75, False, None)
        ui.OnWidthChanged(1, False, None)
        self.apiClick(ui, "recreate_island")
        self.assertEqual(ui.island.target, [300, 25])
        self.assertEqual(ui.island.transparency, 0.75)
        ui.controls[ui.island.path].SetAlpha.assert_called_once_with(0.25)

    def test_debug_visibility_and_pair_controls_are_isolated(self):
        ui, control = self.makeUI()
        ui.OnWidthChanged(0.6, False, None)
        ui.OnHeightChanged(0.6, False, None)
        self.apiClick(ui, "pair_animate")
        peer = ui.comparison
        self.assertEqual(peer.target, [150, 44])
        self.assertEqual(peer.transparency, 0.35)
        self.assertEqual(peer.path, "/island_host/right/comparison")
        self.assertNotEqual(ui.island._namespace, peer._namespace)
        peer_frames = peer.frames
        frames = ui.island.frames
        self.apiClick(ui, "toggle_visible")
        self.apiClick(ui, "toggle_visible")
        self.assertFalse(ui.hidden)
        control.SetVisible.assert_any_call(False)
        control.SetVisible.assert_any_call(True)
        self.assertIs(ui.island.frames, frames)
        ui.OnTransparencyChanged(0.9, False, None)
        self.assertEqual(peer.transparency, 0.35)
        self.assertIs(peer.frames, peer_frames)
        self.apiClick(ui, "pair_animate")
        self.assertIs(ui.comparison, peer)
        self.assertEqual(peer.target, [84, 44])
        self.apiClick(ui, "remove_pair")
        self.assertIsNone(ui.comparison)
        self.assertIs(ui.island.frames, frames)
        self.assertIsNone(peer._owner)

    def test_debug_failed_recreation_is_reported_and_retryable(self):
        ui, _ = self.makeUI()
        original = ui.island
        ui.fail_removal = True
        self.apiClick(ui, "switch_mount")
        self.assertEqual(ui.mountIndex, 0)
        self.assertIs(ui.island, original)
        ui.fail_removal = False
        ui.fail_creation = True
        self.apiClick(ui, "recreate_island")
        self.assertIsNone(ui.island)
        text = ui.controls["/debug_panel/status"].asLabel().SetText.call_args.args[0]
        self.assertIn("API 错误", text)
        ui.fail_creation = False
        self.apiClick(ui, "recreate_island")
        self.assertIsNotNone(ui.island)

    def test_debug_destroy_cleans_main_and_peer(self):
        ui, _ = self.makeUI()
        self.apiClick(ui, "pair_animate")
        main, peer = ui.island, ui.comparison
        ui.Destroy()
        self.assertIsNone(ui.island)
        self.assertIsNone(ui.comparison)
        for handle in (main, peer):
            self.assertIsNone(handle._owner)
            self.assertFalse(handle._animations)

    def test_transparency_defaults_and_percentage_bindings(self):
        ui = self.uiClass("test", "island", {})
        self.assertEqual(ui.GetTransparency(), 0.0)
        self.assertIsInstance(ui.GetTransparency(), float)
        self.assertEqual(ui.GetTransparencySteps(), 1)
        ui, island = self.makeUI()
        island.SetAlpha.assert_called_once_with(1.0)
        ui.controls["/debug_panel/transparency_label"].asLabel().SetText.assert_called_with(
            "透明度 0%")
        controls = {name: value for entry in UI["debug"]["controls"][1]["debug_panel"]["controls"]
                    for name, value in entry.items()}
        slider = controls["transparency_slider@common.slider"]
        for key, flag in (("$slider_name", ViewBinder.BF_SliderChanged | ViewBinder.BF_SliderFinished),
                          ("$slider_value_binding_name", ViewBinder.BF_BindFloat),
                          ("$slider_steps_binding_name", ViewBinder.BF_BindInt)):
            class_name, method = slider[key][1:].split(".")
            self.assertEqual(class_name, self.uiClass.__name__)
            self.assertEqual(getattr(self.uiClass, method).binding_flags, flag)

    def test_transparency_updates_while_dragging_and_at_endpoints(self):
        ui, island = self.makeUI()
        for value in (0.25, 0.73, 1.0, 0.0):
            self.assertIs(ui.OnTransparencyChanged(value, False, None), ViewRequest.Refresh)
            island.SetAlpha.assert_called_with(1.0 - value)
            self.assertEqual(ui.GetTransparency(), value)
            ui.controls["/debug_panel/transparency_label"].asLabel().SetText.assert_called_with(
                "透明度 {}%".format(int(value * 100 + 0.5)))

    def test_transparency_clamps_values_and_ignores_unchanged_finish(self):
        ui, island = self.makeUI()
        ui.OnTransparencyChanged(2.0, False, None)
        self.assertEqual(ui.GetTransparency(), 1.0)
        island.SetAlpha.assert_called_with(0.0)
        island.SetAlpha.reset_mock()
        ui.OnTransparencyChanged(1.0, True, None)
        island.SetAlpha.assert_not_called()
        ui.OnTransparencyChanged(-1.0, False, None)
        self.assertEqual(ui.GetTransparency(), 0.0)
        island.SetAlpha.assert_called_with(1.0)

    def test_transparency_does_not_interrupt_or_reset_on_size_changes(self):
        ui, island = self.makeUI()
        self.click(ui, "music")
        frames = ui.island.frames
        island.RemoveAnimation.reset_mock()
        ui.OnTransparencyChanged(0.6, False, None)
        self.assertIs(ui.island.frames, frames)
        island.RemoveAnimation.assert_not_called()
        island.SetAlpha.reset_mock()
        self.click(ui, "collapse")
        self.assertEqual(ui.GetTransparency(), 0.6)
        island.SetAlpha.assert_not_called()

    def test_every_state_uses_continuous_engine_animation_chain(self):
        self.assertEqual(len(BUTTONS), 8)
        for name, params in BUTTONS.items():
            if name == "close":
                continue
            with self.subTest(state=name):
                ui, island = self.makeUI()
                # Simulate a host already displaying a non-default size.
                ui.island.SetSize(173.5, 76.25, animated=False)
                island.SetFullSize.reset_mock()
                self.click(ui, name)
                animations = self.api.RegisterUIAnimations.call_args[0][0]
                reference = "@{}.spring_1_0".format(animations["namespace"])
                previous = [173.5, 76.25]
                visited = set()
                while reference:
                    namespace, name = reference[1:].split(".")
                    self.assertEqual(namespace, animations["namespace"])
                    self.assertNotIn(name, visited)
                    visited.add(name)
                    animation = animations[name]
                    self.assertEqual(animation["from"], previous)
                    self.assertGreaterEqual(min(animation["to"]), 25)
                    self.assertEqual(animation["easing"], "linear")
                    self.assertAlmostEqual(animation["duration"], 1.0 / 120.0)
                    previous = animation["to"]
                    reference = animation.get("next")
                self.assertEqual(previous, [params["width"], params["height"]])
                self.assertEqual(len(visited), len(animations) - 1)
                self.assertEqual(ui.island.frames[-1][1], [0, 0])
                island.SetAnimation.assert_called_once_with(
                    "size", animations["namespace"], "spring_1_0", True)
                self.assertEqual(island.SetFullSize.call_count, 2)
                self.assertNotIn("Update", self.uiClass.__dict__)
                self.now += 5
                self.assertEqual(ui.island.CurrentVelocity(self.now), [0, 0])

    def test_interruption_preserves_size_velocity_and_repeated_target(self):
        ui, island = self.makeUI()
        self.click(ui, "music")
        self.now += 0.1
        position = ui.island.frames[12][0]
        velocity = ui.island.CurrentVelocity(self.now)
        island.GetSize.return_value = tuple(position)
        self.assertGreater(velocity[0], 0)
        self.click(ui, "collapse")
        self.assertEqual(ui.island.frames[0][0], position)
        self.assertEqual(ui.island.frames[0][1], velocity)
        self.assertEqual(ui.island.target, [66, 25])
        self.api.RegisterUIAnimations.reset_mock()
        self.click(ui, "collapse")
        self.api.RegisterUIAnimations.assert_not_called()
        self.assertEqual(ui.island.frames[0][1], velocity)
        self.assertGreater(ui.island.CurrentVelocity(self.now + 0.001)[0], 0)
        self.assertEqual(ui.island.frames[-1][0], [66, 25])

    def test_elapsed_time_is_consistent_across_frame_rates(self):
        for damping in (0.8, 1.0):
            expected = self.springModule.step_spring(88, 150, 264, 0.4, damping, 0.2)
            for frames in (2, 6, 12, 24):
                size, velocity = 88, 150
                for _ in range(frames):
                    size, velocity = self.springModule.step_spring(
                        size, velocity, 264, 0.4, damping, 0.2 / frames)
                self.assertAlmostEqual(size, expected[0], places=10)
                self.assertAlmostEqual(velocity, expected[1], places=9)

    def test_motion_presets_use_separate_parameters_on_both_axes(self):
        for preset, expected in (("expand", (0.44, 0.8)),
                                 ("collapse", (0.4, 1.0)),
                                 ("resize", (0.36, 0.9))):
            with self.subTest(preset=preset):
                host = self.makeHost()
                handle = self.islandModule.AddIsland(host, "/main")
                with patch.object(self.islandModule, "spring_frames",
                                  wraps=self.springModule.spring_frames) as build:
                    self.assertTrue(handle.SetSize(100, 100, preset=preset))
                self.assertEqual(build.call_args.args[-2:],
                                 (expected[0], [expected[1], expected[1]]))
                self.assertEqual(handle.frames[-1], ([100, 100], [0, 0]))

    def test_auto_motion_classifies_last_target_not_displayed_overshoot(self):
        cases = (([66, 25], [100, 50], "expand"),
                 ([198, 108], [66, 25], "collapse"),
                 ([198, 44], [78, 78], "resize"),
                 ([100, 50], [100, 70], "expand"),
                 ([100, 70], [100, 50], "collapse"))
        for start, target, expected in cases:
            with self.subTest(start=start, target=target):
                host = self.makeHost()
                handle = self.islandModule.AddIsland(host, "/main", width=start[0], height=start[1])
                # The mock display is 173.5 x 76.25, deliberately unrelated.
                with patch.object(self.islandModule, "spring_frames",
                                  wraps=self.springModule.spring_frames) as build:
                    handle.SetSize(*target, preset="auto")
                response, damping = self.springModule.SPRING_PRESETS[expected]
                self.assertEqual(build.call_args.args[-2:], (response, [damping, damping]))

    def test_presets_allow_numeric_overrides_and_legacy_keeps_axis_clamping(self):
        for preset, expected in ((None, [1.0, 0.7]), ("resize", [0.7, 0.7])):
            host = self.makeHost()
            handle = self.islandModule.AddIsland(host, "/main")
            with patch.object(self.islandModule, "spring_frames",
                              wraps=self.springModule.spring_frames) as build:
                # x shrinks and y grows from the mock's displayed dimensions.
                handle.SetSize(100, 100, response=0.5, damping=0.7, preset=preset)
            self.assertEqual(build.call_args.args[-2:], (0.5, expected))
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        with patch.object(self.islandModule, "spring_frames",
                          wraps=self.springModule.spring_frames) as build:
            handle.SetSize(100, 100)
        self.assertEqual(build.call_args.args[-2:], (0.4, [1.0, 0.84]))

    def test_preset_interruption_repeat_and_immediate_size_preserve_contract(self):
        ui, control = self.makeUI()
        handle = ui.island
        handle.SetSize(198, 108, preset="expand")
        self.now += 0.1
        position = handle.frames[12][0]
        velocity = handle.CurrentVelocity(self.now)
        control.GetSize.return_value = position
        handle.SetSize(78, 78, preset="resize")
        self.assertEqual(handle.frames[0], (position, velocity))
        frames = handle.frames
        self.api.RegisterUIAnimations.reset_mock()
        handle.SetSize(78, 78, preset="expand")
        self.api.RegisterUIAnimations.assert_not_called()
        self.assertIs(handle.frames, frames)
        handle.SetSize(78, 78, animated=False, preset="collapse")
        self.assertIsNone(handle.frames)
        self.assertFalse(handle._animations)

    def test_invalid_presets_and_overrides_do_not_mutate_or_register(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        control = host.controls[handle.path]
        control.reset_mock()
        cases = [dict(preset=value) for value in ("unknown", "", [], {}, True, 1)]
        cases += [dict(preset="expand", response=float("nan")),
                  dict(preset="collapse", damping=1.1),
                  dict(preset="resize", damping=False)]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                handle.SetSize(100, 50, **kwargs)
        self.api.RegisterUIAnimations.assert_not_called()
        control.SetFullSize.assert_not_called()
        control.SetAnimation.assert_not_called()

    def test_debug_state_buttons_select_semantic_presets(self):
        ui, _ = self.makeUI()
        for name, preset in (("music", "expand"), ("transfer", "resize"),
                             ("charging", "resize"), ("face_id", "expand"),
                             ("compact", "resize"), ("call", "expand"),
                             ("collapse", "collapse")):
            with self.subTest(name=name), patch.object(ui.island, "SetSize", return_value=True) as resize:
                self.click(ui, name)
                resize.assert_called_once_with(BUTTONS[name]["width"], BUTTONS[name]["height"],
                                               preset=preset)

    def test_auto_motion_without_valid_target_falls_back_to_displayed_size(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        handle.target = None
        with patch.object(self.islandModule, "spring_frames",
                          wraps=self.springModule.spring_frames) as build:
            handle.SetSize(100, 100, preset="auto")
        self.assertEqual(build.call_args.args[-2:], (0.36, [0.9, 0.9]))

    def test_preset_shapes_have_controlled_bounce_and_smooth_resting_collapse(self):
        expanded = self.springModule.spring_frames([66, 25], [0, 0], [198, 108],
                                                   0.44, [0.8, 0.8])
        peak = max(frame[0][0] for frame in expanded)
        self.assertGreater(peak, 198)
        self.assertLess(peak, 201)
        converted = self.springModule.spring_frames([198, 44], [0, 0], [78, 78],
                                                    0.36, [0.9, 0.9])
        self.assertLess(min(frame[0][0] for frame in converted), 78)
        self.assertGreater(min(frame[0][0] for frame in converted), 77)
        collapsed = self.springModule.spring_frames([198, 108], [0, 0], [66, 25],
                                                    0.4, [1.0, 1.0])
        for before, after in zip(collapsed, collapsed[1:]):
            self.assertTrue(all(end <= start for start, end in zip(before[0], after[0])))
            self.assertGreaterEqual(after[0][0], 66)
            self.assertGreaterEqual(after[0][1], 25)

    def test_expand_has_small_overshoot_and_resting_collapse_is_monotonic(self):
        ui, island = self.makeUI()
        self.click(ui, "music")
        peak = max(frame[0][0] for frame in ui.island.frames)
        self.assertGreater(peak, 198)
        self.assertLess(peak, 201)
        self.now += 5
        island.GetSize.return_value = (198, 108)
        self.click(ui, "collapse")
        for before, after in zip(ui.island.frames, ui.island.frames[1:]):
            for axis, minimum in enumerate((66, 25)):
                self.assertLessEqual(after[0][axis], before[0][axis])
                self.assertGreaterEqual(after[0][axis], minimum)

    def test_nine_slice_boundary_is_preserved_during_large_reversal(self):
        frames = self.springModule.spring_frames(
            [173.5, 76.25], [-5000, -5000], [168, 25], 0.34, [0.9, 1.0])
        for size, velocity in frames:
            self.assertGreaterEqual(min(size), 25)
        self.assertEqual(frames[-1], ([168, 25], [0, 0]))

    def test_registration_failure_preserves_active_trajectory(self):
        ui, island = self.makeUI()
        self.click(ui, "music")
        frames = ui.island.frames
        island.RemoveAnimation.reset_mock()
        self.api.RegisterUIAnimations.return_value = False
        self.click(ui, "collapse")
        self.assertIs(ui.island.frames, frames)
        self.assertEqual(ui.island.target, [198, 108])
        island.RemoveAnimation.assert_not_called()

    def test_playback_failure_clears_trajectory_and_destroy_releases_frames(self):
        ui, island = self.makeUI()
        island.SetAnimation.return_value = False
        self.click(ui, "music")
        self.assertIsNone(ui.island.target)
        self.assertIsNone(ui.island.frames)
        ui.controls["/debug_panel/status"].asLabel().SetText.assert_called_with(
            "动画设置失败，请查看客户端日志")
        island.SetAnimation.return_value = True
        self.click(ui, "music")
        handle = ui.island
        ui.Destroy()
        self.assertIsNone(handle.frames)
        self.assertIsNone(ui.island)

    def makeHost(self):
        host = Screen()
        for path in ("/", "/main", "/main/header", "/main/footer"):
            host.controls[path] = Mock()
        return host

    def test_api_creation_paths_anchors_offsets_and_initial_values(self):
        host = self.makeHost()
        for parent, anchor in (("/", "center"), ("/main/header/", "top_left"),
                               ("/main/footer", "bottom_right")):
            with self.subTest(parent=parent):
                handle = self.islandModule.AddIsland(
                    host, parent, "capsule", 120, 40, anchor, (12, -8), 0.3)
                path = parent.rstrip("/") + "/capsule"
                self.assertEqual(handle.path, path)
                control = host.controls[path]
                control.SetAnchorFrom.assert_called_once_with(anchor)
                control.SetAnchorTo.assert_called_once_with(anchor)
                control.SetFullPosition.assert_any_call("x", {"absoluteValue": 12.0})
                control.SetFullPosition.assert_any_call("y", {"absoluteValue": -8.0})
                control.SetFullSize.assert_any_call("x", {"absoluteValue": 120.0})
                control.SetFullSize.assert_any_call("y", {"absoluteValue": 40.0})
                control.SetAlpha.assert_called_once_with(0.7)
                control.SetAnimation.assert_not_called()
        self.api.RegisterUIAnimations.assert_not_called()
        self.assertEqual(UI["island"]["type"], "button")
        self.assertIn("button_mappings", UI["island"])
        self.assertEqual(host.created[0][0], "dynamic_island.island")

    def test_api_click_callback_binds_to_island_button(self):
        host = self.makeHost()
        callback = Mock()
        handle = self.islandModule.AddIsland(host, "/main", on_click=callback)
        button = host.controls[handle.path].asButton()
        button.AddTouchEventParams.assert_called_once_with({"isSwallow": True})
        button.SetButtonTouchUpCallback.assert_called_once_with(callback)
        control = host.controls[handle.path]
        control.SetTouchEnable.assert_called_once_with(True)
        handle.SetClickCallback(None)
        control.SetTouchEnable.assert_called_with(False)
        replacement = Mock()
        handle.SetClickCallback(replacement)
        button.SetButtonTouchUpCallback.assert_called_with(replacement)
        control.SetTouchEnable.assert_called_with(True)
        with self.assertRaises(ValueError):
            handle.SetClickCallback("invalid")
        self.assertTrue(handle.Destroy())
        with self.assertRaises(RuntimeError):
            handle.SetClickCallback(callback)

    def test_api_without_callback_leaves_gameplay_input_enabled(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        host.controls[handle.path].SetTouchEnable.assert_called_once_with(False)
        host.controls[handle.path].asButton.assert_not_called()
        with self.assertRaises(ValueError):
            self.islandModule.AddIsland(host, "/main", name="invalid", on_click=42)
        self.assertEqual(len(host.created), 1)

    def test_hud_click_expands_island(self):
        hud = self.hudClass("test", "island_hud", {})
        host_path = (
            "/variables_button_mappings_and_controls/safezone_screen_matrix/inner_matrix/"
            "safezone_screen_panel/root_screen_panel/island_host")
        hud.controls[host_path] = Mock()
        hud.Create()
        self.assertFalse(hud.actions.SetVisible.call_args_list[-1].args[0])
        for name in ("chat", "pause", "perspective", "fold"):
            button = hud.controls[host_path + "/island/actions/" + name].asButton()
            button.AddTouchEventParams.assert_called_once_with({"isSwallow": True})
            button.SetButtonTouchUpCallback.assert_called_once_with(
                hud.OnActionButton)
        self.assertFalse(hud.dismiss.SetVisible.call_args_list[-1].args[0])
        hud.dismiss.asButton().AddTouchEventParams.assert_called_once_with(
            {"isSwallow": False})
        hud.dismiss.asButton().SetButtonTouchUpCallback.assert_called_once_with(
            hud.OnOutsideClick)
        self.assertLess(UI["dismiss"]["layer"], UI["island"]["layer"])
        self.assertEqual(UI["dismiss"]["size"], ["100%", "100%"])
        hud.OnOutsideClick({})
        self.api.RegisterUIAnimations.assert_not_called()
        hud.OnIslandClick({"ButtonPath": host_path + "/island"})
        control = hud.controls[host_path + "/island"]
        control.asButton().SetButtonTouchUpCallback.assert_called_once_with(
            hud.OnIslandClick)
        self.assertEqual(hud.island.target, [198.0, 108.0])
        self.assertTrue(hud.island.frames)
        self.assertTrue(hud.expanded)
        hud.actions.SetVisible.assert_called_with(True)
        hud.dismiss.SetVisible.assert_called_with(True)
        self.api.RegisterUIAnimations.reset_mock()
        hud.OnIslandClick({})
        self.api.RegisterUIAnimations.assert_not_called()
        hud.OnOutsideClick({"ButtonPath": host_path + "/dismiss"})
        self.assertEqual(hud.island.target, [66.0, 25.0])
        self.assertFalse(hud.expanded)
        self.assertTrue(hud.actions.SetVisible.call_args_list[-1].args[0])
        hud.actions.SetAnimEndCallback.call_args.args[1]()
        self.assertFalse(hud.actions.SetVisible.call_args_list[-1].args[0])
        self.assertFalse(hud.dismiss.SetVisible.call_args_list[-1].args[0])
        self.api.RegisterUIAnimations.reset_mock()
        hud.OnOutsideClick({})
        self.api.RegisterUIAnimations.assert_not_called()
        hud.OnIslandClick({})
        self.assertEqual(hud.island.target, [198.0, 108.0])
        self.assertTrue(hud.expanded)

    def test_hud_action_buttons_call_client_apis(self):
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[self.hudModule.HUD_HOST] = Mock()
        hud.Create()
        hud.OnIslandClick({})
        hud.actions.SetAnimEndCallback.call_args.args[1]()
        with patch.object(self.api, "OpenChatGui", create=True) as chat, \
             patch.object(self.api, "OpenPauseGui", create=True) as pause, \
             patch.object(self.api, "OpenFoldGui", create=True) as fold, \
             patch.object(self.api, "GetEngineCompFactory", create=True) as factory, \
             patch.object(self.api, "GetLocalPlayerId", create=True,
                          return_value="player") as local_player:
            view = Mock()
            view.GetPerspective.return_value = 0
            factory.return_value.CreatePlayerView.return_value = view
            path = hud.island.path + "/actions/"
            hud.OnActionButton({"ButtonPath": path + "chat"})
            chat.assert_called_once_with(True)
            self.assertFalse(hud.expanded)
            self.assertEqual(hud.island.target, [66.0, 25.0])
            hud.OnActionButton({"ButtonPath": path + "chat"})
            chat.assert_called_once_with(True)
            hud.OnIslandClick({})
            hud.actions.SetAnimEndCallback.call_args.args[1]()
            hud.OnActionButton({"ButtonPath": path + "pause"})
            pause.assert_called_once_with(True)
            hud.OnIslandClick({})
            hud.actions.SetAnimEndCallback.call_args.args[1]()
            hud.OnActionButton({"ButtonPath": path + "fold"})
            fold.assert_called_once_with()
            hud.OnIslandClick({})
            hud.actions.SetAnimEndCallback.call_args.args[1]()
            hud.OnActionButton({"ButtonPath": path + "perspective"})
            local_player.assert_called_once_with()
            factory.return_value.CreatePlayerView.assert_called_once_with("player")
            view.SetPerspective.assert_called_once_with(1)
            self.assertFalse(hud.expanded)
            self.assertTrue(hud.actions.SetVisible.call_args_list[-1].args[0])
            hud.actions.SetAnimEndCallback.call_args.args[1]()
            hud.actions.SetVisible.assert_called_with(False)
            hud.dismiss.SetVisible.assert_called_with(False)
            hud.OnIslandClick({})
            hud.OnActionButton({"ButtonPath": path + "unknown"})
            self.assertTrue(hud.expanded)
            chat.assert_called_once_with(True)
            pause.assert_called_once_with(True)
            fold.assert_called_once_with()
            view.SetPerspective.assert_called_once_with(1)

    def test_hud_perspective_cycles_from_current_engine_view(self):
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[self.hudModule.HUD_HOST] = Mock()
        hud.Create()
        with patch.object(self.api, "GetEngineCompFactory", create=True) as factory, \
             patch.object(self.api, "GetLocalPlayerId", create=True, return_value="player"):
            view = factory.return_value.CreatePlayerView.return_value
            for current, expected in ((0, 1), (1, 2), (2, 0), (2, 0)):
                hud.OnIslandClick({})
                hud.actions.SetAnimEndCallback.call_args.args[1]()
                view.GetPerspective.return_value = current
                hud.OnActionButton({"ButtonPath": hud.island.path + "/actions/perspective"})
                view.SetPerspective.assert_called_with(expected)
                self.assertFalse(hud.expanded)

    def test_hud_content_interruption_keeps_progress_and_ignores_stale_callbacks(self):
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[self.hudModule.HUD_HOST] = Mock()
        hud.Create()
        hud.OnIslandClick({})
        initial = self.api.RegisterUIAnimations.call_args.args[0]
        self.assertEqual(initial["content_alpha_100_delay"]["duration"], 0.1)
        self.assertEqual(initial["content_alpha_100"]["duration"], 0.18)
        self.now = 0.19
        self.assertAlmostEqual(hud._content_progress(), 0.875)
        hud.OnOutsideClick({})
        outgoing = self.api.RegisterUIAnimations.call_args.args[0]
        self.assertAlmostEqual(outgoing["content_alpha_100"]["from"], 0.875)
        old_finish = hud.actions.SetAnimEndCallback.call_args.args[1]
        self.now += 0.03
        progress = hud._content_progress()
        hud.OnIslandClick({})
        incoming = self.api.RegisterUIAnimations.call_args.args[0]
        self.assertAlmostEqual(incoming["content_alpha_100"]["from"], progress)
        self.assertNotIn("content_alpha_100_delay", incoming)
        self.assertTrue(UI["island"]["clips_children"])
        old_finish()
        hud.actions.SetVisible.assert_called_with(True)
        self.assertFalse(hud.content_ready)
        hud.actions.SetAnimEndCallback.call_args.args[1]()
        self.assertTrue(hud.content_ready)
        for button in hud.action_buttons:
            button.SetTouchEnable.assert_called_with(True)

    def test_hud_content_invisible_buttons_cannot_trigger_actions(self):
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[self.hudModule.HUD_HOST] = Mock()
        hud.Create()
        hud.OnIslandClick({})
        with patch.object(self.api, "OpenChatGui", create=True) as chat:
            hud.OnActionButton({"ButtonPath": hud.island.path + "/actions/chat"})
            chat.assert_not_called()
            for button in hud.action_buttons:
                button.SetTouchEnable.assert_called_with(False)
            hud.actions.SetAnimEndCallback.call_args.args[1]()
            hud.OnActionButton({"ButtonPath": hud.island.path + "/actions/chat"})
            chat.assert_called_once_with(True)
            for button in hud.action_buttons:
                button.SetTouchEnable.assert_called_with(False)

    def test_hud_content_failures_settle_visible_controls(self):
        for failure in ("register", "callback", "alpha", "offset", "size"):
            with self.subTest(failure=failure):
                hud = self.hudClass("test", "island_hud", {})
                hud.controls[self.hudModule.HUD_HOST] = Mock()
                hud.Create()
                if failure == "callback":
                    hud.actions.SetAnimEndCallback.return_value = False
                elif failure == "alpha":
                    hud.action_visuals[0][0].SetAnimation.return_value = False
                elif failure == "offset":
                    hud.actions.SetAnimation.return_value = False
                elif failure == "size":
                    hud.action_buttons[-1].SetAnimation.return_value = False
                with patch.object(hud.island, "SetSize", return_value=True), \
                     patch.object(self.api, "RegisterUIAnimations",
                                  return_value=failure != "register"):
                    hud.OnIslandClick({})
                    self.assertTrue(hud.content_ready)
                    hud.actions.SetVisible.assert_called_with(True)
                    for visual, alpha in hud.action_visuals:
                        visual.SetAlpha.assert_called_with(alpha)
                    for button in hud.action_buttons:
                        button.SetTouchEnable.assert_called_with(True)
                    hud.action_buttons[-1].SetFullSize.assert_any_call("x", {"absoluteValue": 84.0})
                    for button in hud.action_buttons[:-1]:
                        button.SetFullSize.assert_not_called()
                        button.SetAnimation.assert_not_called()
                    hud.OnOutsideClick({})
                    self.assertFalse(hud.content_ready)
                    hud.actions.SetVisible.assert_called_with(False)
                    for visual, alpha in hud.action_visuals:
                        visual.SetAlpha.assert_called_with(0.0)
                hud.Destroy()

    def test_hud_content_destroy_removes_animations_and_invalidates_callback(self):
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[self.hudModule.HUD_HOST] = Mock()
        hud.Create()
        hud.OnIslandClick({})
        callback = hud.actions.SetAnimEndCallback.call_args.args[1]
        names = set(hud.content_animations)
        actions = hud.actions
        namespace = hud.content_namespace
        hud.Destroy()
        callback()
        self.assertFalse(hud.content_ready)
        self.assertIsNone(hud.content_motion)
        self.assertFalse(hud.content_animations)
        actions.RemoveAnimEndCallback.assert_called_with("content_offset")
        for name in names:
            self.api.UnregisterUIAnimation.assert_any_call(namespace, name)

    def test_hud_action_panel_creation_failure_cleans_up(self):
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[self.hudModule.HUD_HOST] = Mock()
        create_child = hud.CreateChildControl

        def fail_actions(template, *args):
            if template == "dynamic_island.actions":
                return None
            return create_child(template, *args)

        with patch.object(hud, "CreateChildControl", side_effect=fail_actions):
            with self.assertRaises(RuntimeError):
                hud.Create()
        self.assertIsNone(hud.island)
        self.assertIsNone(hud.actions)
        self.assertIsNone(hud.dismiss)
        self.assertEqual(set(hud.controls), {self.hudModule.HUD_HOST})

    def test_hud_failed_animation_preserves_outside_click_state(self):
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[self.hudModule.HUD_HOST] = Mock()
        hud.Create()
        with patch.object(hud.island, "SetSize", return_value=False):
            hud.OnIslandClick({})
        self.assertFalse(hud.expanded)
        hud.actions.SetVisible.assert_called_with(False)
        hud.dismiss.SetVisible.assert_called_with(False)
        hud.OnIslandClick({})
        with patch.object(hud.island, "SetSize", return_value=False):
            hud.OnOutsideClick({})
        self.assertTrue(hud.expanded)
        hud.actions.SetVisible.assert_called_with(True)
        hud.dismiss.SetVisible.assert_called_with(True)

    def test_api_invalid_parameters_never_create_or_mutate_controls(self):
        host = self.makeHost()
        cases = [dict(width=24), dict(height=-1), dict(width=float("nan")),
                 dict(width=float("inf")), dict(width=True), dict(width="66"),
                 dict(transparency=float("nan")), dict(anchor="invalid"),
                 dict(offset=(1,)), dict(offset=(1, float("inf"))),
                 dict(name="a/b"), dict(name=42), dict(parent_path=42),
                 dict(parent_path="relative"),
                 dict(parent_path="/main//header"), dict(parent_path="/main/../header"),
                 dict(parent_path="/missing")]
        for case in cases:
            args = dict(screen=host, parent_path="/main")
            args.update(case)
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.islandModule.AddIsland(**args)
        self.assertEqual(host.created, [])
        handle = self.islandModule.AddIsland(host, "/main")
        control = host.controls[handle.path]
        control.reset_mock()
        for width, height in ((24, 30), (30, float("inf")), (False, 30)):
            with self.assertRaises(ValueError):
                handle.SetSize(width, height)
        for response, damping in ((0, 0.8), (0.4, 1.1), (0.4, 0)):
            with self.assertRaises(ValueError):
                handle.SetSize(100, 50, response=response, damping=damping)
        with self.assertRaises(ValueError):
            handle.SetTransparency(float("inf"))
        control.SetFullSize.assert_not_called()
        control.SetAlpha.assert_not_called()
        control.SetAnimation.assert_not_called()

    def test_api_imports_without_numbers_in_embedded_python(self):
        original_import = builtins.__import__

        def embedded_import(name, *args, **kwargs):
            if name == "numbers":
                raise ImportError("No module named numbers")
            return original_import(name, *args, **kwargs)

        source = ROOT / "behavior_pack_eheMQ28N/DislandScript/client/island_api.py"
        namespace = {"__name__": "DislandScript.client.island_api",
                     "__package__": "DislandScript.client"}
        with patch("builtins.__import__", embedded_import):
            exec(compile(source.read_text("utf-8"), str(source), "exec"), namespace)
        self.assertEqual(namespace["_size"](66, 25), [66.0, 25.0])

    def test_engine_canvas_root_has_no_control_or_children_proxy(self):
        host = self.makeHost()
        del host.controls["/"]
        children = host.GetChildrenName
        host.GetChildrenName = lambda path: None if path == "/" else children(path)
        handle = self.islandModule.AddIsland(host, "/", name="root_island")
        self.assertIsNone(host.created[0][2])
        self.assertEqual(handle.path, "/root_island")
        with self.assertRaises(ValueError):
            self.islandModule.AddIsland(host, "/", name="root_island")
        self.assertTrue(handle.Destroy())

    def test_duplicate_and_engine_creation_failure(self):
        host = self.makeHost()
        existing = host.controls["/main/header"]
        with self.assertRaises(ValueError):
            self.islandModule.AddIsland(host, "/main", name="header")
        self.assertIs(host.controls["/main/header"], existing)
        self.islandModule.AddIsland(host, "/main")
        with self.assertRaises(ValueError):
            self.islandModule.AddIsland(host, "/main")
        host.fail_creation = True
        with self.assertRaises(RuntimeError):
            self.islandModule.AddIsland(host, "/main", name="other")
        self.assertNotIn("/main/other", host._dynamic_island_owner.islands)

    def test_multiple_instances_across_hosts_isolate_animation_and_cleanup(self):
        host = self.makeHost()
        other_host = self.makeHost()
        handles = [self.islandModule.AddIsland(host, "/main/header"),
                   self.islandModule.AddIsland(host, "/main/footer"),
                   self.islandModule.AddIsland(other_host, "/main/header")]
        namespaces = set()
        for handle in handles:
            self.assertTrue(handle.SetSize(198, 108))
            namespaces.add(self.api.RegisterUIAnimations.call_args[0][0]["namespace"])
        self.assertEqual(len(namespaces), 3)
        survivor_frames = handles[1].frames
        survivor_target = list(handles[1].target)
        handles[0].SetTransparency(1)
        handles[0].SetSize(84, 25)
        self.api.UnregisterUIAnimation.reset_mock()
        namespace = handles[0]._namespace
        names = set(handles[0]._animations)
        self.assertTrue(handles[0].Destroy())
        self.assertEqual({call.args for call in self.api.UnregisterUIAnimation.call_args_list},
                         {(namespace, name) for name in names})
        self.assertIs(handles[1].frames, survivor_frames)
        self.assertEqual(handles[1].target, survivor_target)
        self.assertIn(handles[1].path, host.controls)
        self.assertIn(handles[2].path, other_host.controls)
        self.assertTrue(handles[0].Destroy())
        self.assertEqual(host.removed, [handles[0].path])

    def test_direct_size_cancels_even_same_target_and_unregisters_animation(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main", transparency=0.5)
        handle.SetSize(198, 108)
        names = set(handle._animations)
        control = host.controls[handle.path]
        self.assertTrue(handle.SetSize(198, 108, animated=False))
        self.assertIsNone(handle.frames)
        self.assertEqual(handle.target, [198, 108])
        self.assertEqual(handle.CurrentVelocity(0), [0, 0])
        self.assertFalse(handle._animations)
        self.assertEqual(self.api.UnregisterUIAnimation.call_count, len(names))
        control.RemoveAnimation.assert_called_with("size")
        self.assertEqual(handle.transparency, 0.5)
        control.SetAlpha.assert_called_once_with(0.5)

    def test_show_hide_preserve_state_and_destroy_releases_only_owned_nodes(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main", transparency=0.4)
        handle.SetSize(198, 108)
        frames = handle.frames
        control = host.controls[handle.path]
        handle.Hide()
        handle.Show()
        self.assertEqual(control.SetVisible.call_args_list,
                         [unittest.mock.call(False), unittest.mock.call(True)])
        self.assertIs(handle.frames, frames)
        self.assertEqual(handle.transparency, 0.4)
        self.assertTrue(self.islandModule.DestroyIslands(host))
        self.assertTrue(self.islandModule.DestroyIslands(host))
        self.assertEqual(set(host.controls), {"/", "/main", "/main/header", "/main/footer"})
        self.assertIsNone(handle._owner)
        self.assertIsNone(handle.frames)
        self.assertFalse(handle._animations)
        for action in (handle.Show, handle.Hide, lambda: handle.SetSize(66, 25),
                       lambda: handle.SetTransparency(0.5)):
            with self.assertRaises(RuntimeError):
                action()

    def test_removal_failure_retains_ownership_for_retry(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        host.fail_removal = True
        self.assertFalse(handle.Destroy())
        self.assertIn(handle.path, host._dynamic_island_owner.islands)
        host.fail_removal = False
        self.assertTrue(handle.Destroy())
        self.assertIsNone(handle._owner)

    def test_screen_gc_fallback_releases_external_handles_and_animation_definitions(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        handle.SetSize(198, 108)
        host_ref = weakref.ref(host)
        del host
        gc.collect()
        self.assertIsNone(host_ref())
        self.assertIsNone(handle._owner)
        self.assertIsNone(handle.frames)
        self.assertFalse(handle._animations)
        self.assertTrue(handle.Destroy())

    def test_missing_control_invalidates_handle_without_touching_replacement(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        del host.controls[handle.path]
        with self.assertRaises(RuntimeError):
            handle.Show()
        self.assertIsNone(handle._owner)
        self.assertEqual(host.removed, [])

    def test_replaced_control_is_never_mutated_or_destroyed(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        replacement = Mock()
        replacement.GetPropertyBag.return_value = {}
        host.controls[handle.path] = replacement
        self.assertTrue(handle.Destroy())
        replacement.RemoveAnimation.assert_not_called()
        self.assertIs(host.controls[handle.path], replacement)
        self.assertEqual(host.removed, [])

    def test_property_bag_can_be_serialized_json(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        control = host.controls[handle.path]
        control.GetPropertyBag.side_effect = None
        control.GetPropertyBag.return_value = json.dumps({
            self.islandModule._TOKEN_KEY: handle._namespace})
        self.assertTrue(handle.Show())

    def test_engine_size_failure_reports_failure_and_allows_retry(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        control = host.controls[handle.path]
        control.SetFullSize.return_value = False
        self.assertFalse(handle.SetSize(100, 50, animated=False))
        self.assertIsNone(handle.target)
        control.SetFullSize.return_value = True
        self.assertTrue(handle.SetSize(100, 50, animated=False))

    def test_cleanup_failure_can_be_retried_through_host(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        handle.SetSize(198, 108)
        self.api.UnregisterUIAnimation.return_value = False
        self.assertFalse(self.islandModule.DestroyIslands(host))
        self.assertNotIn(handle.path, host.controls)
        self.assertIn(handle.path, host._dynamic_island_owner.islands)
        self.assertTrue(handle._animations)
        self.api.UnregisterUIAnimation.return_value = True
        self.assertTrue(self.islandModule.DestroyIslands(host))
        self.assertFalse(handle._animations)
        self.assertIsNone(handle._owner)
        self.assertEqual(host.removed, [handle.path])

    def test_no_namespace_growth_during_repeated_animations(self):
        host = self.makeHost()
        handle = self.islandModule.AddIsland(host, "/main")
        namespaces = set()
        for index in range(20):
            self.assertTrue(handle.SetSize(198 if index % 2 else 84, 44))
            names = self.api.RegisterUIAnimations.call_args[0][0]
            namespaces.add(names["namespace"])
            self.assertEqual(handle._animations, set(names) - {"namespace"})
        self.assertEqual(len(namespaces), 1)
        self.assertTrue(handle.Destroy())
        self.assertFalse(handle._animations)

    def test_close_only_pops_this_screen(self):
        ui, _ = self.makeUI()
        self.api.GetTopScreen.return_value = object()
        ui.OnDebugButton({"ButtonPath": "/debug_panel/close"})
        self.api.PopScreen.assert_not_called()
        self.api.GetTopScreen.return_value = ui
        ui.OnDebugButton({"ButtonPath": "/debug_panel/close"})
        self.api.PopScreen.assert_called_once()

    def test_ui_waits_for_registration_and_opens_once(self):
        client = self.clientClass("test", "client")
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        self.api.GetUI.return_value = None
        client.OnOpenIslandDebug({})
        self.api.PushScreen.assert_not_called()
        client.OnUiInitFinished({})
        self.api.PushScreen.assert_called_once()
        self.assertEqual(self.api.RegisterUI.call_count, 2)
        self.assertEqual(client.hud.widgets.active, "fps")
        self.api.RegisterUI.assert_any_call(
            "hp_dynamicisland", "island_debug",
            "DislandScript.client.IslandDebugUI.IslandDebugUI",
            "dynamic_island.debug")
        self.api.RegisterUI.assert_any_call(
            "hp_dynamicisland", "island_hud",
            "DislandScript.client.IslandHUD.IslandHUD",
            "dynamic_island.main")
        self.api.CreateUI.assert_called_once_with(
            "hp_dynamicisland", "island_hud", {"isHud": 1})
        self.api.GetUI.return_value = object()
        client.OnOpenIslandDebug({})
        client.OnUiInitFinished({})
        self.api.PushScreen.assert_called_once()
        # A dimension change drops UI registrations, so every init re-registers
        # but a live HUD is not created twice.
        self.assertEqual(self.api.RegisterUI.call_count, 4)
        self.api.CreateUI.assert_called_once()

    def test_hud_ui_mounts_and_destroys_island(self):
        self.assertEqual(
            UI["main@common.base_screen"]["$screen_content"],
            "dynamic_island.screen_content")
        self.assertIn("island_host", UI["screen_content"]["controls"][0])
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[
            "/variables_button_mappings_and_controls/safezone_screen_matrix/inner_matrix/"
            "safezone_screen_panel/root_screen_panel/island_host"] = Mock()
        hud.Create()
        self.assertEqual(
            hud.island.path,
            "/variables_button_mappings_and_controls/safezone_screen_matrix/inner_matrix/"
            "safezone_screen_panel/root_screen_panel/island_host/island")
        self.assertEqual(hud.island.target, [66, 25])
        self.assertEqual(hud.island.transparency, 0.0)
        widget_path = hud.widgets.path
        self.assertEqual(hud.widgets.active, "text")
        self.assertEqual(hud.widgets.data, {"text": "灵动岛"})
        widget_control = hud.widgets.control
        widget_control.SetTouchEnable.assert_called_with(False)
        hud.Destroy()
        self.assertIsNone(hud.island)
        self.assertIsNone(hud.actions)
        self.assertIsNone(hud.dismiss)
        self.assertFalse(hud.expanded)
        self.assertEqual(
            hud.removed,
            ["/variables_button_mappings_and_controls/safezone_screen_matrix/inner_matrix/"
             "safezone_screen_panel/root_screen_panel/island_host/island",
             "/variables_button_mappings_and_controls/safezone_screen_matrix/inner_matrix/"
             "safezone_screen_panel/root_screen_panel/island_host/dismiss"])
        hud.Destroy()
        hud.OnIslandClick({})
        hud.OnOutsideClick({})
        self.assertEqual(len(hud.removed), 2)
        self.assertFalse(any(path.startswith(widget_path) for path in hud.controls))

    def makeWidgetHUD(self):
        hud = self.hudClass("test", "island_hud", {})
        hud.controls[self.hudModule.HUD_HOST] = Mock()
        hud.controls[self.hudModule.HUD_HOST].GetSize.return_value = (568, 296)
        hud.Create()
        return hud

    def test_liquid_glass_maps_flipped_geometry_and_display_scale(self):
        hud = self.makeWidgetHUD()
        control = hud.GetBaseUIControl(hud.island.path)
        control.GetGlobalPosition.return_value = (170.0, 44.0)
        control.GetSize.return_value = (90.0, 25.0)
        from LiquidGlass import control_geometry
        rect, view, radius, opacity = control_geometry(control)
        self.assertEqual(view, [1704, 888])
        self.assertAlmostEqual(rect[0], 170.0 / 568.0)
        self.assertAlmostEqual(rect[1], 1.0 - 69.0 / 296.0)
        self.assertAlmostEqual(rect[2], 90.0 / 568.0)
        self.assertAlmostEqual(rect[3], 25.0 / 296.0)
        self.assertEqual(radius, 36.0)
        self.assertEqual(opacity, 1.0)

    def test_liquid_glass_background_toggle_ignores_void_set_alpha(self):
        hud = self.makeWidgetHUD()
        controls = [
            hud.GetBaseUIControl(hud.island.path + "/" + state)
            for state in ("default", "hover", "pressed")
        ]
        for control in controls:
            control.SetAlpha.return_value = None
        from LiquidGlass import LiquidGlassManager
        self.api.GetEngineCompFactory.return_value.CreatePostProcess.return_value.AddPostProcess.return_value = True
        manager = LiquidGlassManager("level")
        self.addCleanup(manager.Destroy)
        surface = manager.Attach(
            hud, hud.island.path,
            backgrounds=[hud.island.path + "/" + state
                         for state in ("default", "hover", "pressed")])
        self.assertTrue(surface._set_background(True))
        for control in controls:
            control.SetAlpha.assert_called_once_with(0.0)
        self.assertTrue(surface._set_background(False))
        for control in controls:
            control.SetAlpha.assert_called_with(1.0)

    def test_fps_widget_refreshes_in_place_and_throttles_unchanged_text(self):
        hud = self.makeWidgetHUD()
        widget = self.fpsModule.FpsWidget(hud)
        self.assertTrue(hud.InsertWidget("fps"))
        control = hud.widgets.control
        label = control.asLabel()
        label.SetText.assert_called_with("60 FPS")
        created = len(hud.created)
        game = widget.game
        game.GetFps.reset_mock()
        label.SetText.reset_mock()
        game.GetFps.return_value = 144.2
        self.now = 0.49
        widget.Update()
        game.GetFps.assert_not_called()
        self.now = 0.5
        widget.Update()
        label.SetText.assert_called_once_with("144 FPS")
        self.assertIs(hud.widgets.control, control)
        self.assertEqual(len(hud.created), created)
        self.now = 1.0
        widget.Update()
        self.assertEqual(label.SetText.call_count, 1)
        game.GetFps.return_value = 0.0
        self.now = 1.5
        widget.Update()
        label.SetText.assert_called_with("0 FPS")

    def test_fps_widget_stops_when_removed_and_rebinds_on_reinsert(self):
        hud = self.makeWidgetHUD()
        widget = self.fpsModule.FpsWidget(hud)
        hud.InsertWidget("fps")
        previous = hud.widgets.control
        hud.InsertWidget("text")
        widget.game.GetFps.reset_mock()
        self.now = 1.0
        widget.Update()
        widget.game.GetFps.assert_not_called()
        widget.game.GetFps.return_value = 75.0
        hud.InsertWidget("fps")
        self.assertIsNot(hud.widgets.control, previous)
        hud.widgets.control.asLabel().SetText.assert_called_with("75 FPS")
        hud.ClearWidget()
        widget.game.GetFps.reset_mock()
        self.now = 2.0
        widget.Update()
        widget.game.GetFps.assert_not_called()
        hud.Destroy()
        widget.Update()

    def test_weather_flipbook_assets_have_one_horizontal_row(self):
        animation = UI["weather_frames"]
        icon = next(entry["weather"] for entry in UI["island"]["controls"]
                    if "weather" in entry)
        self.assertEqual(icon["uv"], "@dynamic_island.weather_frames")
        frame_width, frame_height = icon["uv_size"]
        for weather in ("sun", "rain", "snowflake", "thunderstorm"):
            path = ROOT / ("resource_pack_0g2CrQ48/textures/ui/"
                           "dynamic_island_weather_" + weather + "_animated.png")
            header = path.read_bytes()[:24]
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", header[16:24]),
                             (frame_width * animation["frame_count"], frame_height))

    def test_weather_icon_uses_compact_fps_space_only(self):
        hud = self.makeWidgetHUD()
        self.fpsModule.FpsWidget(hud)
        hud.InsertWidget("fps")
        icon = hud.weather_icon
        hud.widgets.slot.GetSize.return_value = (42, 15)
        hud.SetWeather("snowflake")
        icon.asImage().SetSprite.assert_called_with(
            "textures/ui/dynamic_island_weather_snowflake_animated")
        self.assertEqual(hud._compact_size(), [90, 25])
        icon.SetVisible.assert_called_with(True)
        hud.widgets.slot.SetAnchorFrom.assert_called_with("left_middle")
        hud.OnIslandClick({})
        icon.SetVisible.assert_called_with(False)
        hud.OnOutsideClick({})
        icon.SetVisible.assert_called_with(False)
        hud.controls[hud.island.path].GetSize.return_value = tuple(
            hud.island.target)
        hud.Update()
        icon.SetVisible.assert_called_with(True)
        hud.ShowTargetInfo(("Block", (1, 2, 3)), {
            "name": "Stone", "identifier": "minecraft:stone"})
        icon.SetVisible.assert_called_with(False)
        hud.HideTargetInfo()
        hud.controls[hud.island.path].GetSize.return_value = tuple(
            hud.island.target)
        hud.Update()
        icon.SetVisible.assert_called_with(True)
        hud.SetWeather(None)
        self.assertEqual(hud._compact_size(), [66, 25])
        icon.SetVisible.assert_called_with(False)
        hud.widgets.slot.SetAnchorFrom.assert_called_with("center")

    def test_weather_sync_classifies_and_throttles_requests(self):
        hud = self.makeWidgetHUD()
        client = self.clientClass("test", "client")
        client.hud = hud
        client.Update()
        client.NotifyToServer.assert_called_once_with(
            "RequestIslandWeather", {})
        self.now = 4.9
        client.Update()
        self.assertEqual(client.NotifyToServer.call_count, 1)
        self.now = 5.0
        client.Update()
        self.assertEqual(client.NotifyToServer.call_count, 2)
        for payload, expected in (
                ({"dimension": 0, "rain": True, "biome": "snowy_plains"},
                 "snowflake"),
                ({"dimension": 0, "rain": True, "thunder": True},
                 "thunderstorm"),
                ({"dimension": 0, "rain": True, "biome": "plains"},
                 "rain"),
                ({"dimension": 0, "rain": False}, "sun"),
                ({"dimension": 1}, None)):
            client.OnWeatherResponse(payload)
            self.assertEqual(hud.weather, expected)
        self.api.GetTopUI.return_value = "pause_screen"
        self.now = 10.0
        client.Update()
        self.assertEqual(client.NotifyToServer.call_count, 2)

    def test_server_weather_reply_uses_player_dimension_and_biome(self):
        server = self.serverClass("test", "server")
        factory = Mock()
        api = sys.modules["mod.server.extraServerApi"]
        factory_patch = patch.object(
            api, "GetEngineCompFactory", lambda: factory, create=True)
        factory_patch.start()
        self.addCleanup(factory_patch.stop)
        level_patch = patch.object(api, "GetLevelId", lambda: "level", create=True)
        level_patch.start()
        self.addCleanup(level_patch.stop)
        factory.CreateDimension.return_value.GetEntityDimensionId.return_value = 0
        factory.CreatePos.return_value.GetPos.return_value = (3.5, 64, 7.1)
        factory.CreateBiome.return_value.GetBiomeName.return_value = "snowy_plains"
        factory.CreateWeather.return_value.IsRaining.return_value = True
        factory.CreateWeather.return_value.IsThunder.return_value = False
        server.OnWeatherRequest({"__id__": "player"})
        factory.CreateBiome.return_value.GetBiomeName.assert_called_with(
            (3, 64, 7), 0)
        server.NotifyToClient.assert_called_with(
            "player", "UpdateIslandWeather", {
                "dimension": 0, "rain": True, "thunder": False,
                "biome": "snowy_plains"})
        server.NotifyToClient.reset_mock()
        factory.CreateDimension.return_value.GetEntityDimensionId.return_value = 1
        server.OnWeatherRequest({"__id__": "player"})
        server.NotifyToClient.assert_called_once_with(
            "player", "UpdateIslandWeather", {"dimension": 1})
        server.NotifyToClient.reset_mock()
        server.OnWeatherRequest({})
        server.NotifyToClient.assert_not_called()

    def test_target_info_expands_for_block_and_restores_fps(self):
        hud = self.makeWidgetHUD()
        fps = self.fpsModule.FpsWidget(hud)
        hud.InsertWidget("fps")
        original = hud.widgets.control
        widget = self.targetModule.TargetInfoWidget(hud)
        widget.camera.PickFacing.return_value = {
            "type": "Block", "x": 4, "y": 65, "z": -2,
            "hitPosX": 4, "hitPosY": 65, "hitPosZ": -2
        }
        self.now = 0.1
        widget.Update()
        self.assertEqual(hud.widgets.active, "fps")
        self.assertIs(hud.widgets.control, original)
        self.assertTrue(hud.expanded)
        self.assertTrue(hud.target_visible)
        self.assertEqual(hud.target_info["identifier"], "minecraft:stone")
        self.assertEqual(hud.target_info["details"], "坐标 4 65 -2\n附加值 0")
        self.assertEqual(hud.target_info["kind"], "方块")
        base = hud.island.path + "/target_info/content/header/info/"
        hud.GetBaseUIControl(
            base + "name").asLabel().SetText.assert_called_with("Stone")
        hud.GetBaseUIControl(
            base + "identifier").asLabel().SetText.assert_called_with(
                "minecraft:stone")
        hud.GetBaseUIControl(
            hud.island.path + "/target_info/content/header/preview/item"
        ).asItemRenderer().SetUiItem.assert_called_with(
            "minecraft:stone", 0, False, None)
        hud.widgets.slot.SetVisible.assert_called_with(True)
        hud.widgets.slot.SetFullPosition.assert_any_call(
            "x", {"absoluteValue": 6})
        self.now = 0.5
        fps.game.GetFps.return_value = 80.0
        fps.Update()
        original.asLabel().SetText.assert_called_with("80 FPS")
        created = len(hud.created)
        widget.Update()
        self.assertEqual(len(hud.created), created)
        widget.camera.PickFacing.return_value = {"type": "None"}
        self.now = 0.9
        widget.Update()
        self.assertEqual(hud.widgets.active, "fps")
        self.assertIs(hud.widgets.control, original)
        self.assertFalse(hud.expanded)
        self.assertFalse(hud.target_visible)
        hud.widgets.slot.SetAnchorFrom.assert_called_with("top_left")
        hud.GetBaseUIControl(hud.island.path).GetSize.return_value = tuple(
            hud.island.target)
        hud.Update()
        hud.widgets.slot.SetAnchorFrom.assert_called_with("center")

    def test_same_block_type_collapses_after_three_seconds_and_resets(self):
        hud = self.makeWidgetHUD()
        fps = self.fpsModule.FpsWidget(hud)
        hud.InsertWidget("fps")
        original = hud.widgets.control
        widget = self.targetModule.TargetInfoWidget(hud, Mock())
        picked = {
            "type": "Block", "x": 4, "y": 65, "z": -2,
            "hitPosX": 4, "hitPosY": 65, "hitPosZ": -2}
        widget.camera.PickFacing.return_value = picked
        self.now = 0.1
        widget.Update()
        widget.OnServerInfo({
            "schema": 1, "status": "ok", "kind": "Block",
            "request_id": widget.request_id, "pos": [4, 65, -2]})
        self.now = 3.0
        widget.Update()
        self.assertTrue(hud.target_visible)
        picked["x"] = picked["hitPosX"] = 5
        self.now = 3.1
        widget.Update()
        self.assertFalse(hud.target_visible)
        widget.OnServerInfo({
            "schema": 1, "status": "ok", "kind": "Block",
            "request_id": widget.request_id, "pos": [5, 65, -2]})
        self.assertFalse(hud.target_visible)
        widget.OnServerInfo({
            "schema": 1, "status": "ok", "kind": "Block",
            "request_id": widget.request_id, "pos": [5, 65, -2]})
        self.assertFalse(hud.target_visible)
        self.assertIs(hud.widgets.control, original)
        self.now = 3.5
        fps.game.GetFps.return_value = 82.0
        fps.Update()
        original.asLabel().SetText.assert_called_with("82 FPS")
        widget.block_info.GetBlock.return_value = ("minecraft:dirt", 0)
        self.now = 3.6
        widget.Update()
        self.assertTrue(hud.target_visible)
        widget.camera.PickFacing.return_value = {"type": "None"}
        self.now = 4.0
        widget.Update()
        self.assertFalse(hud.target_visible)
        widget.block_info.GetBlock.return_value = ("minecraft:stone", 0)
        widget.camera.PickFacing.return_value = picked
        self.now = 4.2
        widget.Update()
        self.assertTrue(hud.target_visible)

    def test_container_remains_open_while_aimed_at_same_type(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud, Mock())
        widget.block_info.GetBlock.return_value = ("minecraft:chest", 0)
        picked = {
            "type": "Block", "x": 4, "y": 65, "z": -2,
            "hitPosX": 4, "hitPosY": 65, "hitPosZ": -2}
        widget.camera.PickFacing.return_value = picked
        self.now = 0.1
        widget.Update()
        self.now = 3.2
        widget.Update()
        self.assertTrue(hud.target_visible)
        widget.OnServerInfo({
            "schema": 1, "status": "ok", "kind": "Block",
            "request_id": widget.request_id, "pos": [4, 65, -2],
            "container": {"size": 27, "slots": []}})
        self.assertTrue(hud.target_visible)
        self.assertTrue(hud.target_container_visible)
        self.now = 6.5
        widget.Update()
        self.assertTrue(hud.target_container_visible)
        picked["x"] = picked["hitPosX"] = 5
        self.now = 6.7
        widget.Update()
        self.assertTrue(hud.target_visible)
        widget.OnServerInfo({
            "schema": 1, "status": "ok", "kind": "Block",
            "request_id": widget.request_id, "pos": [5, 65, -2],
            "container": {"size": 27, "slots": []}})
        self.assertTrue(hud.target_container_visible)
        widget.block_info.GetBlock.return_value = ("minecraft:stone", 0)
        self.now = 6.9
        widget.Update()
        self.assertTrue(hud.target_visible)
        self.assertFalse(hud.target_container_visible)
        widget.OnServerInfo({
            "schema": 1, "status": "ok", "kind": "Block",
            "request_id": widget.request_id, "pos": [5, 65, -2],
            "identifier": "minecraft:chest",
            "container": {"size": 27, "slots": []}})
        self.assertFalse(hud.target_container_visible)
        widget.OnServerInfo({
            "schema": 1, "status": "ok", "kind": "Block",
            "request_id": widget.request_id, "pos": [5, 65, -2],
            "identifier": "minecraft:stone", "container": None})
        self.now = 10.0
        widget.Update()
        self.assertFalse(hud.target_visible)

    def test_container_follows_block_above_target_and_resets_for_other_blocks(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud)
        widget.block_info.GetBlock.return_value = ("minecraft:chest", 0)
        widget.camera.PickFacing.return_value = {
            "type": "Block", "x": 0, "y": 64, "z": 4,
            "hitPosX": 0.5, "hitPosY": 64.5, "hitPosZ": 4.5}
        self.now = 0.1
        widget.Update()
        self.assertIsNone(hud.follow_position)
        widget.server_info = {
            "kind": "Block", "container": {"size": 27, "slots": []}}
        self.now = 0.2
        widget.Update()
        self.assertTrue(hud.target_container_visible)
        self.assertIsNotNone(hud.follow_position)
        control = hud.GetBaseUIControl(hud.island.path)
        control.SetAnchorFrom.assert_called_with("top_left")
        self.now = 0.25
        widget.camera.GetPosition.return_value = (1, 64, 0)
        widget.Update()
        self.assertIsNotNone(hud.follow_animation)
        animation = self.api.RegisterUIAnimations.call_args.args[0][
            hud.follow_animation]
        self.assertEqual(animation["anim_type"], "offset")
        widget.camera.PickFacing.return_value = {
            "type": "Block", "x": 1, "y": 64, "z": 4,
            "hitPosX": 1.5, "hitPosY": 64.5, "hitPosZ": 4.5}
        widget.block_info.GetBlock.return_value = ("minecraft:stone", 0)
        self.now = 0.31
        widget.Update()
        self.assertFalse(hud.target_container_visible)
        self.assertIsNone(hud.follow_position)
        control.SetAnchorFrom.assert_called_with("top_middle")

    def test_container_projection_rejects_targets_behind_camera(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud)
        hud.ShowTargetInfo(
            ("Block", (0, 64, -5)), {
                "name": "Chest", "identifier": "minecraft:chest",
                "container": {"size": 27, "slots": []}})
        self.assertFalse(widget._follow_container((0, 64, -5), 0.1))
        self.assertIsNone(hud.follow_position)

    def test_entity_panel_animates_toward_head_and_restores_top_anchor(self):
        hud = self.makeWidgetHUD()
        fps = self.fpsModule.FpsWidget(hud)
        hud.InsertWidget("fps")
        widget = self.targetModule.TargetInfoWidget(hud)
        widget.camera.PickFacing.return_value = {
            "type": "Entity", "entityId": "mob",
            "hitPosX": 0, "hitPosY": 65, "hitPosZ": 4}
        self.now = 0.1
        widget.Update()
        self.assertTrue(hud.target_visible)
        self.assertIs(hud.widgets.control, fps.hud.widgets.control)
        control = hud.GetBaseUIControl(hud.island.path)
        control.SetAnchorFrom.assert_called_with("top_left")
        initial = tuple(hud.follow_position)
        widget.camera.PickFacing.return_value = {"type": "None"}
        widget.factory.CreatePos.return_value.GetFootPos.return_value = (3, 64, 4)
        self.now = 0.15
        widget.Update()
        self.assertTrue(hud.target_visible)
        self.assertLess(hud.follow_target[0], initial[0])
        animation = self.api.RegisterUIAnimations.call_args.args[0]
        name = hud.follow_animation
        self.assertEqual(animation[name]["anim_type"], "offset")
        self.assertEqual(animation[name]["from"], list(initial))
        self.assertEqual(animation[name]["to"], hud.follow_target)
        control.SetAnimation.assert_called_with(
            "offset", hud.follow_namespace, name, True)
        self.now = 0.21
        widget.Update()
        self.assertLess(hud.follow_position[0], initial[0])
        self.assertEqual(hud.widgets.active, "fps")
        self.now = 0.5
        widget.Update()
        self.assertFalse(hud.target_visible)
        self.assertIsNone(hud.follow_position)
        control.RemoveAnimation.assert_any_call("offset")
        self.api.UnregisterUIAnimation.assert_any_call(
            hud.follow_namespace, name)
        control.SetAnchorFrom.assert_called_with("top_middle")

    def test_entity_follow_retargets_in_native_frames_and_cleans_up(self):
        hud = self.makeWidgetHUD()
        hud.ShowTargetInfo(
            ("Entity", "mob"), {"name": "Mob", "identifier": "minecraft:cow"})
        control = hud.GetBaseUIControl(hud.island.path)
        self.now = 0.1
        hud.FollowEntity((0.5, 0.5), self.now)
        initial = list(hud.follow_position)
        control.SetFullPosition.assert_any_call(
            "x", {"absoluteValue": initial[0]})
        control.SetFullPosition.assert_any_call(
            "y", {"absoluteValue": initial[1]})
        self.now = 0.15
        hud.FollowEntity((0.7, 0.5), self.now)
        first = hud.follow_animation
        self.assertIsNotNone(first)
        self.api.RegisterUIAnimations.reset_mock()
        self.now = 0.16
        hud.FollowEntity((0.75, 0.5), self.now)
        self.api.RegisterUIAnimations.assert_not_called()
        self.now = 0.2
        hud.FollowEntity((0.8, 0.5), self.now)
        second = hud.follow_animation
        self.assertNotEqual(first, second)
        self.api.UnregisterUIAnimation.assert_any_call(
            hud.follow_namespace, first)
        animation = self.api.RegisterUIAnimations.call_args.args[0][second]
        self.assertGreater(animation["to"][0], animation["from"][0])
        self.assertEqual(animation["duration"], 0.12)
        hud.ResetFollow()
        self.api.UnregisterUIAnimation.assert_any_call(
            hud.follow_namespace, second)
        control.RemoveAnimation.assert_any_call("offset")
        self.assertIsNone(hud.follow_animation)

    def test_entity_follow_animation_failure_restores_static_position(self):
        hud = self.makeWidgetHUD()
        hud.ShowTargetInfo(
            ("Entity", "mob"), {"name": "Mob", "identifier": "minecraft:cow"})
        self.now = 0.1
        hud.FollowEntity((0.5, 0.5), self.now)
        self.now = 0.15
        hud.FollowEntity((0.7, 0.5), self.now)
        previous = hud.follow_animation
        control = hud.GetBaseUIControl(hud.island.path)
        control.SetAnimation.return_value = False
        self.now = 0.2
        hud.FollowEntity((0.8, 0.5), self.now)
        self.assertIsNone(hud.follow_animation)
        self.api.UnregisterUIAnimation.assert_any_call(
            hud.follow_namespace, previous)
        control.SetFullPosition.assert_any_call(
            "x", {"absoluteValue": hud.follow_target[0]})

    def test_entity_projection_rejects_targets_behind_camera(self):
        project = self.targetModule._project_head
        center = project((0, 64, 5), 1.8, (0, 65, 0),
                         (0, 0, 1), 80, 16.0 / 9.0)
        self.assertAlmostEqual(center[0], 0.5)
        self.assertLess(center[1], 0.5)
        right = project((2, 64, 5), 1.8, (0, 65, 0),
                        (0, 0, 1), 80, 16.0 / 9.0)
        self.assertLess(right[0], center[0])
        self.assertIsNone(project((0, 64, -5), 1.8, (0, 65, 0),
                                  (0, 0, 1), 80, 16.0 / 9.0))

    def test_target_info_requests_and_releases_through_client_system(self):
        hud = self.makeWidgetHUD()
        client_system = Mock()
        widget = self.targetModule.TargetInfoWidget(hud, client_system)
        widget.request_id = 7
        widget._request_server(("Block", (4, 65, -2)), {})
        client_system.NotifyToServer.assert_called_with(
            self.targetModule.TargetInfoRequestEvent, {
                "request_id": 8,
                "kind": "Block",
                "pos": [4, 65, -2],
            })
        widget.target_key = ("Block", (4, 65, -2))
        widget._clear_target()
        client_system.NotifyToServer.assert_called_with(
            self.targetModule.TargetInfoReleaseEvent, {
                "request_id": 9,
            })

    def test_target_info_updates_entity_health_bar_without_rebinding_preview(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud)
        widget.camera.PickFacing.return_value = {
            "type": "Entity", "entityId": "entity-1",
            "hitPosX": 2, "hitPosY": 64, "hitPosZ": 0
        }
        self.api.GetMinecraftEnum.return_value.AttrType.HEALTH = 1
        factory = self.api.GetEngineCompFactory.return_value
        factory.CreateAttr.return_value.GetAttrValue.return_value = 17.0
        factory.CreateAttr.return_value.GetAttrMaxValue.return_value = 20.0
        self.now = 0.1
        widget.Update()
        self.assertEqual(hud.target_info["name"], "僵尸")
        self.assertEqual(hud.target_info["kind"], "实体")
        self.assertEqual(hud.target_info["identifier"], "minecraft:zombie")
        self.assertEqual(hud.target_info["health"], {
            "current": 17.0, "maximum": 20.0})
        self.assertEqual(hud.target_info["details"], "")
        health_path = hud.island.path + "/target_info/content/header/info/entity_hearts"
        row = hud.GetBaseUIControl(health_path)
        red = hud.GetBaseUIControl(health_path + "/heart_8/red")
        red.asImage().SetSpriteClipRatio.assert_called_with(0.5)
        row.SetVisible.assert_called_with(True)
        row.SetFullSize.assert_called_with("y", {"absoluteValue": 11})
        hud.GetBaseUIControl(
            hud.island.path + "/target_info/content/header/preview/doll"
        ).asNeteasePaperDoll().RenderEntity.assert_called_once()
        original_panel = hud.target_panel
        factory.CreateAttr.return_value.GetAttrValue.return_value = 10.0
        self.now = 0.3
        widget.Update()
        self.assertIs(hud.target_panel, original_panel)
        self.assertEqual(hud.target_info["health"], {
            "current": 10.0, "maximum": 20.0})
        red.SetVisible.assert_called_with(False)
        hud.GetBaseUIControl(
            hud.island.path + "/target_info/content/header/preview/doll"
        ).asNeteasePaperDoll().RenderEntity.assert_called_once()

    def test_target_effects_format_standard_enum_and_custom_names(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        widget.factory.CreateEffect.return_value.GetAllEffects.return_value = [
            {"effectName": "jump_boost", "duration_f": 2.2, "amplifier": 1},
            {"effectName": "speed", "duration": 65, "amplifier": 0},
        ]
        widget.custom_effects = Mock()
        widget.custom_effects.GetAllCustomEffects.return_value = {
            "effectName": u"龙珠·气焰".encode("utf-8"),
            "duration": 4.1, "amplifier": 2
        }
        widget.game.GetChinese.side_effect = (
            lambda key: u"僵尸" if key == "entity.zombie.name" else key)

        self.assertEqual(widget._effects("entity-1"), [
            u"跳跃增强 II 3秒",
            u"速度 I 1分5秒",
            u"龙珠·气焰 III 5秒",
        ])

    def test_target_effect_village_hero_uses_readable_name(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        widget.factory.CreateEffect().GetAllEffects.return_value = [{
            "effectName": "village_hero",
            "amplifier": 0,
            "duration": 20,
        }]
        widget.custom_effects = None
        self.assertEqual(
            widget._effects("entity-1"),
            [u"\u6751\u5e86\u82f1\u96c4 I 20秒"]
        )

    def test_target_effects_remain_without_server_detail_response(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        widget.server_info = None
        widget.factory.CreateEffect.return_value.GetAllEffects.return_value = [{
            "effectName": "speed", "duration": 12, "amplifier": 0,
        }]
        widget.custom_effects = Mock()
        widget.custom_effects.GetAllCustomEffects.return_value = [{
            "effectName": u"龙珠·气焰", "duration": 9, "amplifier": 1,
        }]
        widget.game.GetChinese.side_effect = lambda key: key
        merged = widget._merge_server({
            "name": "僵尸", "kind": u"实体",
            "identifier": "minecraft:zombie", "details": "",
            "preview": {"type": "entity", "entity_id": "entity-1"},
        })
        self.assertIn(u"效果:", merged["details"])
        self.assertIn(u"速度 I 12秒", merged["details"])
        self.assertIn(u"龙珠·气焰 II 9秒", merged["details"])

    def test_dropped_item_uses_item_preview_instead_of_paper_doll(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud)
        user_data = {
            "enchantData": [[9, 3]],
            "custom_payload": "keep",
        }
        widget.server_info = {
            "kind": "Entity",
            "items": [{
                "newItemName": "minecraft:diamond",
                "newAuxValue": 0,
                "count": 1,
                "display": u"钻石",
                "userData": user_data,
                "enchanted": True,
            }],
            "item_count": 1,
        }
        widget.item.GetItemFormattedHoverText.return_value = ""
        info = widget._merge_server({
            "name": u"物品", "kind": u"实体",
            "identifier": "minecraft:item", "details": "",
            "preview": {"type": "entity", "entity_id": "item-entity"},
        })
        self.assertEqual(info["name"], u"钻石")
        self.assertEqual(info["identifier"], "minecraft:diamond")
        self.assertEqual(info["preview"], {
            "type": "item",
            "name": "minecraft:diamond",
            "aux": 0,
            "user_data": user_data,
            "enchanted": True,
        })
        self.assertEqual(info["items"], [])
        hud.ShowTargetInfo(("Entity", "item-entity"), info)
        base = hud.island.path + "/target_info/content/header/preview/"
        hud.GetBaseUIControl(
            base + "item").asItemRenderer().SetUiItem.assert_called_with(
                "minecraft:diamond", 0, True, user_data)
        hud.GetBaseUIControl(
            base + "doll").asNeteasePaperDoll().RenderEntity.assert_not_called()

    def test_dropped_item_tracks_above_item_and_keeps_fps_widget(self):
        hud = self.makeWidgetHUD()
        fps = self.fpsModule.FpsWidget(hud)
        hud.InsertWidget("fps")
        original = hud.widgets.control
        widget = self.targetModule.TargetInfoWidget(hud, Mock())
        widget.factory.CreateEngineType.return_value.GetEngineTypeStr.return_value = (
            "minecraft:item")
        widget.item.GetItemFormattedHoverText.return_value = ""
        widget.camera.PickFacing.return_value = {
            "type": "Entity", "entityId": "drop",
            "hitPosX": 0, "hitPosY": 64, "hitPosZ": 4,
        }
        self.now = 0.1
        widget.Update()
        self.assertTrue(hud.target_visible)
        self.assertIsNotNone(hud.follow_position)
        self.assertIsNone(hud.target_info["preview"])
        widget.OnServerInfo({
            "schema": 1, "status": "ok", "kind": "Entity",
            "request_id": widget.request_id,
            "entity_id": "drop", "identifier": "minecraft:item",
            "dropped_item": {
                "newItemName": "minecraft:emerald",
                "newAuxValue": 0, "count": 2, "display": u"绿宝石",
            },
        })
        self.assertEqual(hud.target_info["name"], u"绿宝石")
        self.assertEqual(hud.target_info["identifier"], "minecraft:emerald")
        self.assertEqual(hud.target_info["kind"], u"物品")
        self.assertIs(hud.widgets.control, original)
        renderer = hud.GetBaseUIControl(
            hud.island.path + "/target_info/content/header/preview/item"
        ).asItemRenderer()
        renderer.SetUiItem.assert_called_with(
            "minecraft:emerald", 0, False, None)
        previous = list(hud.follow_target)
        widget.factory.CreatePos.return_value.GetFootPos.return_value = (
            3, 64, 4)
        self.now = 0.2
        widget.Update()
        self.assertLess(hud.follow_target[0], previous[0])
        self.now = 0.5
        fps.game.GetFps.return_value = 87.0
        fps.Update()
        original.asLabel().SetText.assert_called_with("87 FPS")

    def test_dropped_item_pick_uses_nearby_crosshair_ray_without_seeing_through_blocks(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        widget.camera.GetPosition.return_value = (0.0, 2.0, 0.0)
        widget.camera.GetForward.return_value = (0.0, 0.0, 1.0)
        widget.game.GetEntitiesAroundByType.return_value = ["drop"]
        widget.factory.CreatePos.return_value.GetFootPos.return_value = (
            0.1, 1.8, 3.0)
        widget.camera.PickFacing.return_value = {
            "type": "Block", "hitPosX": 0.0,
            "hitPosY": 2.0, "hitPosZ": 3.2,
        }
        picked = widget._pick_target()
        self.assertEqual(picked["type"], "Entity")
        self.assertEqual(picked["entityId"], "drop")
        widget.camera.PickFacing.return_value["hitPosZ"] = 2.0
        self.assertEqual(widget._pick_target()["type"], "Block")
        widget.camera.PickFacing.return_value["hitPosZ"] = 3.2
        widget.factory.CreatePos.return_value.GetFootPos.return_value = (
            0.8, 1.8, 3.0)
        self.assertEqual(widget._pick_target()["type"], "Block")
        widget.factory.CreatePos.return_value.GetFootPos.return_value = (
            0.1, 1.8, 3.0)
        widget.camera.PickFacing.return_value.update(
            {"x": 0, "y": 1, "z": 2, "hitPosZ": 2.0})
        widget.block_info.GetBlock.return_value = ("minecraft:fern", 0)
        self.assertEqual(widget._pick_target()["entityId"], "drop")

    def test_block_preview_passes_enchantment_and_user_data(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud)
        user_data = {
            "enchantData": [[9, 3]],
            "custom_payload": "keep",
        }
        widget.server_info = {
            "kind": "Block",
            "lines": [],
            "items": [],
            "item": {
                "newItemName": "minecraft:diamond_pickaxe",
                "newAuxValue": 0,
                "count": 1,
                "display": u"钻石镐",
                "userData": user_data,
                "enchanted": True,
            },
        }
        widget.item.GetItemFormattedHoverText.return_value = ""
        info = widget._merge_server({
            "name": u"钻石矿石",
            "kind": u"方块",
            "identifier": "minecraft:diamond_ore",
            "details": "",
        })
        hud.ShowTargetInfo(("Block", (4, 65, -2)), info)
        hud.GetBaseUIControl(
            hud.island.path +
            "/target_info/content/header/preview/item"
        ).asItemRenderer().SetUiItem.assert_called_with(
            "minecraft:diamond_pickaxe", 0, True, user_data)

    def test_required_tool_level_is_shown_even_without_recommended_item(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        widget.server_info = {
            "kind": "Block",
            "lines": [],
            "tools": [],
            "required_level": 2,
            "held_suitable": False,
        }
        info = widget._merge_server({
            "name": u"未知矿石", "kind": u"方块",
            "identifier": "mod:ore", "details": "",
        })
        self.assertIn(
            u"推荐工具: 未知 · 最低铁级 · 手持不适合",
            info["details"])

    def test_large_container_reports_truncated_item_count(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        items = [{
            "newItemName": "minecraft:item_{}".format(index),
            "count": 1,
        } for index in range(54)]
        widget.server_info = {
            "kind": "Entity",
            "items": items,
            "item_count": 70,
            "item_groups": 70,
        }
        info = widget._merge_server({
            "name": u"盔甲架", "kind": u"实体",
            "identifier": "minecraft:armor_stand", "details": "",
            "preview": {"type": "entity", "entity_id": "stand"},
        })
        self.assertIn(
            u"物品: 共70件 · 70组（显示前54组）", info["details"])
        self.assertEqual(len(info["items"]), 54)

    def test_target_armor_caps_icon_row_without_numeric_fallback(self):
        hud = self.makeWidgetHUD()
        for armor, width in ((0, 0), (10, 40), (20, 80), (21, 80)):
            hud.ShowTargetInfo("entity", {"armor": armor})
            row = hud.GetBaseUIControl(
                hud.island.path + "/target_info/content/header/info/entity_armor")
            row.SetVisible.assert_called_with(armor > 0)
            row.SetFullSize.assert_any_call("x", {"absoluteValue": width})

    def test_target_high_health_scales_to_twenty_hearts(self):
        hud = self.makeWidgetHUD()
        hud.ShowTargetInfo("entity", {
            "health": {"current": 30.0, "maximum": 60.0},
            "preview": {"type": "entity", "entity_id": "entity-1"},
        })
        path = hud.island.path + "/target_info/content/header/info/entity_hearts"
        hud.GetBaseUIControl(path + "/heart_19").SetVisible.assert_called_with(True)
        hud.GetBaseUIControl(path + "/heart_9/red").SetVisible.assert_called_with(True)
        hud.GetBaseUIControl(path + "/heart_10/red").SetVisible.assert_called_with(False)

    def test_target_items_render_six_column_grid_fallback_and_clear(self):
        hud = self.makeWidgetHUD()
        items = [{
            "newItemName": "minecraft:item_{}".format(index),
            "newAuxValue": 0,
            "count": 1 if index == 0 else index + 1,
            "userData": {"index": index},
        } for index in range(60)]
        info = {
            "name": "箱子", "kind": "方块",
            "identifier": "minecraft:chest", "details": "",
            "items": items,
        }
        hud.ShowTargetInfo("block", info)
        self.assertEqual(len(hud.target_item_controls), 54)
        base = (
            hud.island.path +
            "/target_info/content/header/info/items/item_")
        first = hud.GetBaseUIControl(base + "0")
        first.SetFullPosition.assert_any_call("x", {"absoluteValue": 0})
        first.SetFullPosition.assert_any_call("y", {"absoluteValue": 3})
        seventh = hud.GetBaseUIControl(base + "6")
        seventh.SetFullPosition.assert_any_call("x", {"absoluteValue": 0})
        seventh.SetFullPosition.assert_any_call("y", {"absoluteValue": 21})
        tenth = hud.GetBaseUIControl(base + "9")
        tenth.SetFullPosition.assert_any_call("x", {"absoluteValue": 54})
        tenth.SetFullPosition.assert_any_call("y", {"absoluteValue": 21})
        icon = hud.GetBaseUIControl(base + "0/icon")
        parent = hud.GetBaseUIControl(
            hud.island.path +
            "/target_info/content/header/info/items")
        parent.SetFullSize.assert_any_call("x", {"absoluteValue": 108})
        parent.SetFullSize.assert_any_call("y", {"absoluteValue": 168})

        created = len(hud.created)
        hud.ShowTargetInfo("block", info)
        self.assertEqual(len(hud.created), created)

        info["items"] = [items[0]]
        hud.ShowTargetInfo("block", info)
        # Cells are pooled: shrinking the list hides cells, it creates none.
        self.assertEqual(len(hud.created), created)
        self.assertEqual(len(hud.target_item_controls), 1)
        hud.target_item_pool[1].SetVisible.assert_called_with(False)

        icon = hud.GetBaseUIControl(base + "0/icon")
        icon.asItemRenderer().SetUiItem.side_effect = [False, True]
        info["items"] = [items[1]]
        hud.ShowTargetInfo("block", info)
        icon.asItemRenderer().SetUiItem.assert_any_call("minecraft:unknown", 0)
        icon.asItemRenderer().SetUiItem.side_effect = None

        info["items"] = []
        hud.ShowTargetInfo("block", info)
        self.assertEqual(hud.target_item_controls, [])
        parent.SetVisible.assert_called_with(False)
        parent.SetFullSize.assert_any_call("x", {"absoluteValue": 0})
        parent.SetFullSize.assert_any_call("y", {"absoluteValue": 0})

    def test_unchanged_target_skips_layout_pass_and_reuses_cells(self):
        hud = self.makeWidgetHUD()
        info = {"name": "Stone", "identifier": "minecraft:stone",
                "tools": [{"newItemName": "minecraft:wooden_pickaxe"}]}
        hud.ShowTargetInfo("block", info)
        hud.UpdateScreen.reset_mock()
        created = len(hud.created)
        for _ in range(5):
            hud.ShowTargetInfo("block", dict(info))
        hud.UpdateScreen.assert_not_called()
        # Server info adds items: only the new cell is created and bound.
        richer = dict(info, items=[{"newItemName": "minecraft:cobblestone"}])
        hud.ShowTargetInfo("block", richer)
        hud.UpdateScreen.assert_called_once_with(True)
        self.assertEqual(len(hud.created), created + 1)
        first = hud.GetBaseUIControl(
            hud.island.path + "/target_info/content/header/info/items/item_0/icon")
        first.asItemRenderer().SetUiItem.assert_called_once_with(
            "minecraft:wooden_pickaxe", 0, False, None)

    def test_container_cells_are_pooled_across_container_sizes(self):
        hud = self.makeWidgetHUD()
        chest = {"name": "Chest", "identifier": "minecraft:chest",
                 "container": {"size": 27, "slots": [
                     {"slot": 4, "item": {"newItemName": "minecraft:apple"}}]}}
        furnace = {"name": "Furnace", "identifier": "minecraft:furnace",
                   "container": {"size": 3, "slots": []}}
        hud.ShowTargetInfo("chest", chest)
        created = len(hud.created)
        hud.ShowTargetInfo("furnace", furnace)
        self.assertEqual(len(hud.target_container_cells), 3)
        hud.target_container_pool[26][0].SetVisible.assert_called_with(False)
        hud.ShowTargetInfo("chest", chest)
        self.assertEqual(len(hud.created), created)
        self.assertEqual(len(hud.target_container_cells), 27)
        hud.target_container_pool[26][0].SetVisible.assert_called_with(True)
        base = hud.island.path + "/target_container/content/grid/cell_4/icon"
        hud.GetBaseUIControl(base).asItemRenderer().SetUiItem.assert_called_with(
            "minecraft:apple", 0, False, None)

    def test_target_tools_share_the_item_grid_and_wrap(self):
        hud = self.makeWidgetHUD()
        tools = [{"newItemName": name} for name in (
            "minecraft:wooden_axe", "minecraft:stone_axe", "minecraft:iron_axe",
            "minecraft:diamond_axe", "minecraft:netherite_axe")]
        hud.ShowTargetInfo("block", {
            "tools": tools,
            "items": [{"newItemName": "minecraft:apple", "count": 3},
                      {"newItemName": "minecraft:emerald", "count": 1}],
        })
        base = hud.island.path + "/target_info/content/header/info/items/item_"
        self.assertEqual(len(hud.target_item_controls), 7)
        for index, name in enumerate((
                "minecraft:wooden_axe", "minecraft:stone_axe",
                "minecraft:iron_axe", "minecraft:diamond_axe",
                "minecraft:netherite_axe", "minecraft:apple",
                "minecraft:emerald")):
            icon = hud.GetBaseUIControl(base + str(index) + "/icon")
            icon.asItemRenderer().SetUiItem.assert_called_once_with(name, 0, False, None)
        hud.target_item_controls[6].SetFullPosition.assert_any_call(
            "y", {"absoluteValue": 21})

    def test_container_grid_keeps_slots_and_fps_when_switching_targets(self):
        hud = self.makeWidgetHUD()
        fps = self.fpsModule.FpsWidget(hud)
        hud.InsertWidget("fps")
        original = hud.widgets.control
        widget = self.targetModule.TargetInfoWidget(hud)
        widget.server_info = {
            "kind": "Block", "items": [], "tools": [{
                "newItemName": "minecraft:wooden_axe"}],
            "container": {"size": 27, "slots": [
                {"slot": 0, "item": {"newItemName": "minecraft:emerald"}},
                {"slot": 10, "item": {"newItemName": "minecraft:apple", "count": 3}},
            ]},
        }
        info = widget._merge_server({
            "name": u"箱子", "identifier": "minecraft:chest",
            "kind": u"方块", "details": ""})
        self.assertTrue(hud.ShowTargetInfo("chest", info))
        self.assertTrue(hud.target_container_visible)
        self.assertFalse(hud.target_panel.SetVisible.call_args.args[0])
        self.assertEqual(len(hud.target_container_cells), 27)
        base = hud.island.path + "/target_container/content/"
        hud.GetBaseUIControl(base + "name").asLabel().SetText.assert_called_with(
            u"箱子")
        hud.GetBaseUIControl(base + "identifier").asLabel().SetText.assert_called_with(
            "minecraft:chest")
        hud.GetBaseUIControl(base + "grid").SetFullSize.assert_called_with(
            "y", {"absoluteValue": 39})
        cell = hud.GetBaseUIControl(base + "grid/cell_10")
        cell.SetFullPosition.assert_any_call("x", {"absoluteValue": 13})
        cell.SetFullPosition.assert_any_call("y", {"absoluteValue": 13})
        hud.GetBaseUIControl(
            base + "grid/cell_10/icon").asItemRenderer().SetUiItem.assert_called_once_with(
                "minecraft:apple", 0, False, None)
        count_label = hud.GetBaseUIControl(base + "grid/cell_10/count")
        count_label.asLabel().SetText.assert_called_once_with("3")
        count_label.SetVisible.assert_called_with(True)
        first_count = hud.GetBaseUIControl(base + "grid/cell_0/count")
        first_count.asLabel().SetText.assert_called_once_with("1")
        first_count.SetVisible.assert_called_with(True)
        hud.GetBaseUIControl(base + "grid/cell_1/icon").SetVisible.assert_called_with(False)
        self.assertEqual(hud.target_item_controls, [])
        created = len(hud.created)
        hud.ShowTargetInfo("chest", info)
        self.assertEqual(len(hud.created), created)
        self.assertEqual(
            hud.GetBaseUIControl(
                base + "grid/cell_10/icon").asItemRenderer().SetUiItem.call_count,
            1)
        updated = dict(info, container={"size": 27, "slots": [
            {"slot": 10, "item": {"newItemName": "minecraft:apple", "count": 64}}
        ]})
        hud.ShowTargetInfo("chest", updated)
        count_label.asLabel().SetText.assert_called_with("64")
        changed = dict(info, container={"size": 27, "slots": [
            {"slot": 10, "item": {"newItemName": "minecraft:apple", "count": 1}}
        ]})
        hud.ShowTargetInfo("chest", changed)
        count_label.asLabel().SetText.assert_called_with("1")
        count_label.SetVisible.assert_called_with(True)
        fps.game.GetFps.return_value = 96.0
        self.now = 0.5
        fps.Update()
        self.assertIs(hud.widgets.control, original)
        original.asLabel().SetText.assert_called_with("96 FPS")

        widget.server_info = {
            "kind": "Block", "container": {"size": 27, "slots": []},
        }
        empty = widget._merge_server({
            "name": u"箱子", "identifier": "minecraft:chest",
            "kind": u"方块", "details": ""})
        hud.ShowTargetInfo("chest", empty)
        self.assertEqual(len(hud.target_container_cells), 27)
        hud.GetBaseUIControl(base + "grid/cell_10/icon").SetVisible.assert_called_with(False)
        count_label.SetVisible.assert_called_with(False)
        hud.ShowTargetInfo("stone", {
            "name": u"石头", "identifier": "minecraft:stone",
            "kind": u"方块", "preview": {
                "type": "item", "name": "minecraft:stone"},
        })
        self.assertFalse(hud.target_container_visible)
        hud.target_container.SetVisible.assert_called_with(False)
        self.assertIs(hud.widgets.control, original)

    def test_target_details_remain_during_throttled_server_response(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        widget.request_id = 7
        widget.request_key = ("Entity", "entity-1")
        widget.server_info = {"kind": "Entity", "lines": [u"主人: Alex"]}
        widget.OnServerInfo({
            "request_id": 7, "schema": 1, "status": "throttled"})
        self.assertEqual(widget.server_info, {
            "kind": "Entity", "lines": [u"主人: Alex"]})

    def test_mining_progress_recalculates_duration_as_conditions_change(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        player = widget.factory.CreatePlayer.return_value
        player.GetPlayerDestroyTotalTime.return_value = 10.0
        self.now = 1.0
        widget.StartMining({
            "pos": (4, 65, -2),
            "blockName": "minecraft:stone",
            "auxValue": 0,
        })
        self.now = 3.0
        self.assertEqual(
            widget._mining_detail(),
            u"挖掘进度: 20% · 预计 8.0秒后完成")

        widget.block_info.GetBlock.return_value = ("minecraft:obsidian", 0)
        player.GetPlayerDestroyTotalTime.return_value = 20.0
        self.now = 3.3
        self.assertEqual(
            widget._mining_detail(),
            u"挖掘进度: 23% · 预计 15.4秒后完成")
        self.now = 4.3
        self.assertEqual(
            widget._mining_detail(),
            u"挖掘进度: 28% · 预计 14.4秒后完成")
        widget.StopMining({"pos": (4, 65, -2)})
        self.assertEqual(widget._mining_detail(), u"")

    def test_mining_duration_applies_airborne_and_underwater_penalties(self):
        widget = self.targetModule.TargetInfoWidget(self.makeWidgetHUD())
        factory = widget.factory
        player = factory.CreatePlayer.return_value
        player.GetPlayerDestroyTotalTime.return_value = 2.0
        factory.CreateAttr.return_value.isEntityOnGround.return_value = True
        factory.CreateGame.return_value.GetRiderId.return_value = None
        player.isInWater.return_value = False
        self.assertEqual(widget._mining_duration("minecraft:stone"), 2.0)

        factory.CreateAttr.return_value.isEntityOnGround.return_value = False
        self.assertEqual(widget._mining_duration("minecraft:stone"), 10.0)
        factory.CreateAttr.return_value.isEntityOnGround.return_value = True
        factory.CreateGame.return_value.GetRiderId.return_value = "horse"
        self.assertEqual(widget._mining_duration("minecraft:stone"), 10.0)

        factory.CreateGame.return_value.GetRiderId.return_value = None
        player.isInWater.return_value = True
        self.assertEqual(widget._mining_duration("minecraft:stone"), 10.0)

        self.api.GetMinecraftEnum.return_value.EnchantType.WaterAffinity = 8
        self.api.GetMinecraftEnum.return_value.ItemPosType.ARMOR = 2
        self.api.GetMinecraftEnum.return_value.ArmorSlotType.HEAD = 0
        factory.CreateItem.return_value.GetCarriedItem.return_value = {
            "newItemName": "minecraft:diamond_pickaxe",
            "enchantData": [[8, 1]],
        }
        self.assertEqual(widget._mining_duration("minecraft:stone"), 2.0)
        factory.CreateItem.return_value.GetCarriedItem.return_value = {
            "newItemName": "minecraft:diamond_pickaxe",
            "enchantData": [],
        }
        factory.CreateItem.return_value.GetEntityItem.return_value = {
            "newItemName": "minecraft:diamond_helmet",
            "enchantData": [[8, 1]],
        }
        self.assertEqual(widget._mining_duration("minecraft:stone"), 2.0)

    def test_target_health_clears_for_missing_data_and_blocks(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud)
        entity = {"type": "Entity", "entityId": "entity-1",
                  "hitPosX": 2, "hitPosY": 64, "hitPosZ": 0}
        widget.camera.PickFacing.return_value = entity
        factory = self.api.GetEngineCompFactory.return_value
        attr = factory.CreateAttr.return_value
        attr.GetAttrValue.return_value = 0.0
        attr.GetAttrMaxValue.return_value = 20.0
        self.now = 0.1
        widget.Update()
        health_path = hud.island.path + "/target_info/content/header/info/entity_hearts"
        row = hud.GetBaseUIControl(health_path)
        red = hud.GetBaseUIControl(health_path + "/heart_8/red")
        red.SetVisible.assert_called_with(False)
        row.SetVisible.assert_called_with(True)
        for current, maximum in ((None, 20), (-1, 20), (10, None), (10, 0)):
            attr.GetAttrValue.return_value = current
            attr.GetAttrMaxValue.return_value = maximum
            self.now += 0.2
            widget.Update()
            row.SetVisible.assert_called_with(False)
            row.SetFullSize.assert_called_with("y", {"absoluteValue": 0})
        attr.GetAttrValue.return_value = 30.0
        attr.GetAttrMaxValue.return_value = 20.0
        self.now += 0.2
        widget.Update()
        row.SetVisible.assert_called_with(True)
        red.asImage().SetSpriteClipRatio.assert_called_with(0.0)
        widget.camera.PickFacing.return_value = {
            "type": "Block", "x": 4, "y": 65, "z": -2,
            "hitPosX": 4, "hitPosY": 65, "hitPosZ": -2}
        self.now += 0.2
        widget.Update()
        row.SetVisible.assert_called_with(False)
        row.SetFullSize.assert_called_with("y", {"absoluteValue": 0})

    def test_target_preview_switch_failure_and_retry(self):
        hud = self.makeWidgetHUD()
        info = {"name": "Stone", "identifier": "minecraft:stone", "details": "",
                "preview": {"type": "item", "name": "minecraft:stone", "aux": 0}}
        hud.ShowTargetInfo("block", info)
        base = hud.island.path + "/target_info/content/header/preview/"
        item = hud.GetBaseUIControl(base + "item")
        doll = hud.GetBaseUIControl(base + "doll")
        info["preview"] = {"type": "entity", "entity_id": "entity-1"}
        doll.asNeteasePaperDoll().RenderEntity.return_value = False
        hud.ShowTargetInfo("entity", info)
        item.SetVisible.assert_called_with(False)
        doll.SetVisible.assert_called_with(False)
        self.assertIsNone(hud.target_preview)
        doll.asNeteasePaperDoll().RenderEntity.return_value = True
        hud.ShowTargetInfo("entity", info)
        doll.SetVisible.assert_called_with(True)
        self.assertEqual(doll.asNeteasePaperDoll().RenderEntity.call_count, 2)
        info["preview"] = {"type": "item", "name": "mod:no_item"}
        item.asItemRenderer().SetUiItem.side_effect = [False, True]
        hud.ShowTargetInfo("block", info)
        item.asItemRenderer().SetUiItem.assert_called_with("minecraft:unknown", 0)
        doll.SetVisible.assert_called_with(False)
        item.SetVisible.assert_called_with(True)

    def test_target_preview_binds_after_visible_layout_on_reopen(self):
        hud = self.makeWidgetHUD()
        info = {"name": "Mushroom Stem", "identifier": "minecraft:mushroom_stem",
                "preview": {"type": "item", "name": "minecraft:mushroom_stem"}}
        hud.ShowTargetInfo("block", info)
        hud.HideTargetInfo()
        hud.UpdateScreen.reset_mock()
        item = hud.GetBaseUIControl(
            hud.island.path + "/target_info/content/header/preview/item")
        item.SetVisible.reset_mock()
        bind = item.asItemRenderer().SetUiItem
        bind.reset_mock()

        def check_visible_layout(sync_refresh):
            hud.target_panel.SetVisible.assert_called_with(True)
            item.SetVisible.assert_called_with(True)

        def check_layout(*args):
            hud.UpdateScreen.assert_called_once_with(True)
            return True

        hud.UpdateScreen.side_effect = check_visible_layout
        bind.side_effect = check_layout
        hud.ShowTargetInfo("block", info)
        hud.ShowTargetInfo("block", info)
        bind.assert_called_once_with("minecraft:mushroom_stem", 0, False, None)

    def test_target_info_respects_manual_menu_dismissal_and_range(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud)
        picked = {"type": "Block", "x": 1, "y": 64, "z": 0,
                  "hitPosX": 1, "hitPosY": 64, "hitPosZ": 0}
        widget.camera.PickFacing.return_value = picked
        self.now = 0.1
        widget.Update()
        hud.OnOutsideClick({})
        self.now = 0.3
        widget.Update()
        self.assertFalse(hud.target_visible)
        widget.camera.PickFacing.return_value = {"type": "None"}
        self.now = 0.7
        widget.Update()
        self.assertIsNone(hud.dismissed_target)
        widget.camera.PickFacing.return_value = picked
        self.now = 0.9
        widget.Update()
        self.assertTrue(hud.target_visible)
        hud.OnIslandClick({})
        hud._settle_content()
        self.assertTrue(hud.content_ready)
        self.assertFalse(hud.target_visible)
        self.now = 1.1
        widget.Update()
        self.assertFalse(hud.target_visible)
        self.assertTrue(hud.expanded)
        hud.OnOutsideClick({})
        picked["hitPosX"] = 100
        self.now = 1.5
        widget.Update()
        self.assertFalse(hud.expanded)

    def test_target_info_hides_for_menu_and_ignores_missing_air_and_self(self):
        hud = self.makeWidgetHUD()
        widget = self.targetModule.TargetInfoWidget(hud)
        self.assertIsNone(widget._target_key({"type": "Block", "x": 0}))
        self.assertIsNone(widget._target_key({
            "type": "Entity", "entityId": "player",
            "hitPosX": 0, "hitPosY": 64, "hitPosZ": 0}))
        widget.block_info.GetBlock.return_value = ("minecraft:air", 0)
        widget.camera.PickFacing.return_value = {
            "type": "Block", "x": 1, "y": 64, "z": 0,
            "hitPosX": 1, "hitPosY": 64, "hitPosZ": 0}
        self.now = 0.1
        widget.Update()
        self.assertFalse(hud.target_visible)
        widget.block_info.GetBlock.return_value = ("minecraft:stone", 0)
        self.now = 0.3
        widget.Update()
        self.assertTrue(hud.target_visible)
        self.api.GetTopUI.return_value = "inventory_screen"
        self.now = 0.5
        widget.Update()
        self.assertFalse(hud.target_visible)
        hud.Destroy()
        widget.Update()

    def test_target_panel_failure_and_size_preserve_current_widget(self):
        hud = self.makeWidgetHUD()
        previous = hud.widgets.control
        info = {"name": "Stone", "kind": "方块",
                "identifier": "minecraft:stone", "details": ""}
        with patch.object(hud, "CreateChildControl", return_value=None):
            self.assertFalse(hud.ShowTargetInfo(("Block", (0, 64, 0)), info))
        self.assertFalse(hud.expanded)
        self.assertTrue(hud.ShowTargetInfo(("Block", (0, 64, 0)), info))
        hud.target_panel.GetSize.return_value = (220, 84)
        hud.widgets.slot.GetSize.return_value = (50, 10)
        hud.Update()
        self.assertEqual(hud.island.target, [220, 101])
        hud.target_panel.SetFullPosition.assert_any_call(
            "y", {"absoluteValue": 15})
        self.assertIs(hud.widgets.control, previous)
        hud.target_panel.GetSize.return_value = (114, 67)
        hud.widgets.slot.GetSize.return_value = (26, 9)
        hud.Update()
        self.assertEqual(hud.island.target, [114, 83])
        self.api.RegisterUIAnimations.reset_mock()
        hud.Update()
        self.api.RegisterUIAnimations.assert_not_called()
        hud.widgets.slot.GetSize.return_value = (180.2, 20.1)
        hud.Update()
        self.assertEqual(hud.island.target, [193, 95])

    def test_target_panel_stays_below_fps_during_resize(self):
        hud = self.makeWidgetHUD()
        hud.widgets.slot.GetSize.return_value = (40, 14)
        hud.ShowTargetInfo(
            ("Block", (1, 2, 3)),
            {"name": "Stone", "identifier": "minecraft:stone"})
        panel = hud.target_panel
        panel.SetFullPosition.assert_any_call(
            "y", {"absoluteValue": 19})
        self.assertEqual(hud._target_size()[1], 98)
        hud.widgets.slot.GetSize.return_value = (40, 22)
        hud.Update()
        panel.SetFullPosition.assert_any_call(
            "y", {"absoluteValue": 27})
        self.assertEqual(UI["target_info"]["anchor_from"], "top_left")
        hud.HideTargetInfo()
        self.assertTrue(hud.compacting)
        hud.widgets.slot.SetAnchorFrom.assert_called_with("top_left")
        hud.GetBaseUIControl(hud.island.path).GetSize.return_value = tuple(
            hud.island.target)
        hud.Update()
        hud.widgets.slot.SetAnchorFrom.assert_called_with("center")

    def test_client_updates_and_releases_fps_widget(self):
        client = self.clientClass("test", "client")
        client.Update()
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        client.OnUiInitFinished({})
        self.assertEqual(client.hud.widgets.active, "fps")
        client.fpsWidget.game.GetFps.return_value = 90.0
        self.now = 0.5
        client.Update()
        client.hud.widgets.control.asLabel().SetText.assert_called_with("90 FPS")
        client.Destroy()
        self.assertIsNone(client.fpsWidget)
        client.Update()

    def openWidgetEditor(self, hud):
        hud.OnIslandClick({})
        hud._settle_content()
        hud.OnActionButton({"ButtonPath": hud.island.path + "/actions/widget_edit"})

    def test_hud_resizes_with_widget_width_height_and_skips_unchanged_size(self):
        hud = self.makeWidgetHUD()
        hud.widgets.slot.GetSize.return_value = (120.2, 42.1)
        hud.Update()
        self.assertEqual(hud.island.target, [137, 53])
        self.api.RegisterUIAnimations.reset_mock()
        hud.Update()
        self.api.RegisterUIAnimations.assert_not_called()
        hud.widgets.slot.GetSize.return_value = (18, 9)
        hud.Update()
        self.assertEqual(hud.island.target, [66, 25])
        hud.Destroy()
        hud.Update()

    def test_hud_collapses_to_widget_size_and_clear_returns_minimum(self):
        hud = self.makeWidgetHUD()
        hud.widgets.slot.GetSize.return_value = (148, 32)
        hud.OnIslandClick({})
        hud.OnOutsideClick({})
        self.assertEqual(hud.island.target, [164, 42])
        self.assertTrue(hud.ClearWidget())
        hud.widgets.slot.GetSize.return_value = (0, 0)
        hud.Update()
        self.assertEqual(hud.island.target, [66, 25])

    def test_hud_expanded_size_follows_active_panel_without_compact_interference(self):
        hud = self.makeWidgetHUD()
        hud.widgets.slot.GetSize.return_value = (300, 60)
        hud.OnIslandClick({})
        hud.Update()
        self.assertEqual(hud.island.target, [198, 108])
        hud.actions.GetSize.return_value = (240, 128)
        hud.Update()
        self.assertEqual(hud.island.target, [240, 128])
        hud._settle_content()
        hud.OnActionButton({"ButtonPath": hud.island.path + "/actions/widget_edit"})
        hud.widgets.editor.GetSize.return_value = (220, 160)
        hud.Update()
        self.assertEqual(hud.island.target, [220, 160])

    def test_widget_edit_apply_and_clear_through_hud(self):
        hud = self.makeWidgetHUD()
        self.openWidgetEditor(hud)
        self.assertTrue(hud.editing_widgets)
        self.assertFalse(hud.content_ready)
        hud.actions.SetVisible.assert_called_with(False)
        hud.widgets.slot.SetVisible.assert_called_with(False)
        editor = hud.GetBaseUIControl(
            hud.widgets.selected_path + "/text").asTextEditBox()
        editor.SetEditText.assert_called_with("灵动岛")
        editor.GetEditText.return_value = "Hello"
        hud.OnWidgetEditorButton({"ButtonPath": hud.widgets.editor_path + "/apply"})
        self.assertFalse(hud.expanded)
        self.assertFalse(hud.editing_widgets)
        self.assertEqual(hud.widgets.data, {"text": "Hello"})
        hud.widgets.control.asLabel().SetText.assert_called_with("Hello")
        hud.widgets.slot.SetVisible.assert_called_with(True)
        self.openWidgetEditor(hud)
        hud.OnWidgetEditorButton({"ButtonPath": hud.widgets.editor_path + "/clear"})
        self.assertIsNone(hud.widgets.active)
        self.assertIsNone(hud.widgets.control)
        self.assertFalse(hud.expanded)

    def test_widget_back_and_outside_discard_unsaved_edits(self):
        hud = self.makeWidgetHUD()
        self.openWidgetEditor(hud)
        original = hud.widgets.control
        hud.GetBaseUIControl(
            hud.widgets.selected_path + "/text").asTextEditBox().GetEditText.return_value = "draft"
        hud.OnWidgetEditorButton({"ButtonPath": hud.widgets.editor_path + "/back"})
        self.assertTrue(hud.expanded)
        self.assertFalse(hud.editing_widgets)
        self.assertTrue(hud.content_ready)
        self.assertIs(hud.widgets.control, original)
        hud.OnActionButton({"ButtonPath": hud.island.path + "/actions/widget_edit"})
        hud.OnOutsideClick({})
        self.assertFalse(hud.expanded)
        self.assertFalse(hud.editing_widgets)
        self.assertEqual(hud.widgets.data, {"text": "灵动岛"})
        hud.widgets.editor.SetVisible.assert_called_with(False)
        self.assertIs(hud.widgets.control, original)

    def test_widget_custom_registration_browse_insert_and_editor_callbacks(self):
        hud = self.makeWidgetHUD()
        render, load, read = Mock(), Mock(), Mock(return_value={"value": 7})
        hud.RegisterWidget("custom", "Custom", "demo.compact", "demo.editor",
                           render, load, read)
        self.openWidgetEditor(hud)
        hud.OnWidgetEditorButton({"ButtonPath": hud.widgets.editor_path + "/next"})
        self.assertEqual(hud.widgets.selected, "custom")
        load.assert_called_once_with(hud, hud.widgets.selected_path, {})
        hud.OnWidgetEditorButton({"ButtonPath": hud.widgets.editor_path + "/apply"})
        self.assertEqual(hud.widgets.active, "custom")
        self.assertEqual(hud.widgets.data, {"value": 7})
        read.assert_called_once()
        render.assert_called_once_with(
            hud, hud.widgets.path + "/" + hud.created[-1][1], {"value": 7})
        self.openWidgetEditor(hud)
        hud.OnWidgetEditorButton({"ButtonPath": hud.widgets.editor_path + "/previous"})
        self.assertEqual(hud.widgets.selected, "text")

    def test_json_widget_definition_syncs_text_field(self):
        hud = self.makeWidgetHUD()
        hud.RegisterJsonWidget({
            "key": "status",
            "title": "Status",
            "template": "demo.compact",
            "editor_template": "demo.editor",
            "fields": [{
                "name": "text",
                "compact": "label",
                "editor": "value",
                "default": "Idle",
                "max_length": 12
            }]
        })
        self.assertTrue(hud.InsertWidget("status", {"text": "Building"}))
        label = hud.GetBaseUIControl(
            hud.widgets.path + "/" + hud.created[-1][1] + "/label").asLabel()
        label.SetText.assert_called_with("Building")
        self.assertTrue(hud.widgets.OpenEditor())
        editor = hud.GetBaseUIControl(
            hud.widgets.selected_path + "/value").asTextEditBox()
        editor.GetEditText.return_value = "Done"
        self.assertTrue(hud.widgets.Apply())
        self.assertEqual(hud.widgets.data, {"text": "Done"})

    def test_hud_loads_json_widget_config_automatically(self):
        self.api.GetModConfigJson.return_value = {
            "widgets": [{
                "key": "status",
                "title": "Status",
                "template": "demo.compact",
                "editor_template": "demo.editor",
                "fields": [{
                    "name": "text",
                    "compact": "label",
                    "editor": "value",
                    "default": "Idle",
                    "max_length": 12
                }]
            }]
        }
        hud = self.makeWidgetHUD()
        self.api.GetModConfigJson.assert_called_once_with(
            "modconfigs/island_widgets.json")
        self.assertTrue(hud.InsertWidget("status", {"text": "Ready"}))

    def test_json_widget_can_be_static_without_editor(self):
        hud = self.makeWidgetHUD()
        hud.RegisterJsonWidget({
            "key": "icon",
            "title": "Icon",
            "template": "demo.compact"
        })
        self.assertTrue(hud.InsertWidget("icon"))
        self.assertIsNone(hud.widgets.registry["icon"][2])
        self.assertIsNone(hud.widgets.registry["icon"][3])

    def test_widget_insert_failures_keep_previous_widget(self):
        hud = self.makeWidgetHUD()
        previous = hud.widgets.control
        data = dict(hud.widgets.data)
        with patch.object(hud, "CreateChildControl", return_value=None):
            self.assertFalse(hud.InsertWidget("text", {"text": "lost"}))
        self.assertIs(hud.widgets.control, previous)
        with patch.object(hud, "RemoveChildControl", side_effect=[False, True]):
            self.assertFalse(hud.InsertWidget("text", {"text": "lost"}))
        self.assertIs(hud.widgets.control, previous)
        self.assertEqual(hud.widgets.data, data)
        with patch.object(hud, "RemoveChildControl", return_value=False):
            self.assertFalse(hud.ClearWidget())
        self.assertIs(hud.widgets.control, previous)
        renderer = Mock(side_effect=ValueError("render"))
        hud.RegisterWidget("broken", "Broken", "demo.broken", render=renderer)
        before = set(hud.controls)
        with self.assertRaises(ValueError):
            hud.InsertWidget("broken")
        self.assertEqual(set(hud.controls), before)
        self.assertIs(hud.widgets.control, previous)

    def test_widget_editor_failure_keeps_selection_and_validates_text(self):
        hud = self.makeWidgetHUD()
        self.openWidgetEditor(hud)
        previous = hud.widgets.editor_control
        hud.RegisterWidget("custom", "Custom", "demo.compact", "demo.editor")
        with patch.object(hud, "CreateChildControl", return_value=None):
            self.assertFalse(hud.widgets.Browse(1))
        self.assertIs(hud.widgets.editor_control, previous)
        self.assertEqual(hud.widgets.selected, "text")
        text = hud.GetBaseUIControl(hud.widgets.selected_path + "/text").asTextEditBox()
        text.GetEditText.return_value = None
        with self.assertRaises(ValueError):
            hud.widgets.Apply()
        self.assertEqual(hud.widgets.data, {"text": "灵动岛"})
        text.GetEditText.return_value = "A" * 40
        self.assertTrue(hud.widgets.Apply())
        self.assertEqual(hud.widgets.data["text"], "A" * 32)

    def test_widget_registration_validation_and_instance_isolation(self):
        hud = self.makeWidgetHUD()
        other = self.makeWidgetHUD()
        for key, title, template, kwargs in (
                ("text", "Duplicate", "demo.label", {}),
                ("bad/key", "Bad", "demo.label", {}),
                ("valid", "", "demo.label", {}),
                ("valid", "Valid", None, {}),
                ("valid", "Valid", "invalid", {}),
                ("valid", "Valid", "demo.label", {"render": 1}),
                ("valid", "Valid", "demo.label", {"read": Mock()})):
            with self.subTest(key=key, template=template), self.assertRaises(ValueError):
                hud.RegisterWidget(key, title, template, **kwargs)
        with self.assertRaises(ValueError):
            hud.InsertWidget("missing")
        with self.assertRaises(ValueError):
            hud.InsertWidget("text", [])
        hud.RegisterWidget("custom", "Custom", "demo.label")
        self.assertNotIn("custom", other.widgets.registry)
        self.assertTrue(hud.InsertWidget("custom"))
        self.assertEqual(other.widgets.active, "text")
        hud.Destroy()
        hud.OnWidgetEditorButton({"ButtonPath": "/apply"})

    def test_widget_creation_failure_cleans_hud_and_can_destroy_again(self):
        for template in ("dynamic_island.widget_slot", "dynamic_island.widget_editor",
                         "dynamic_island.widget_text"):
            with self.subTest(template=template):
                hud = self.hudClass("test", "island_hud", {})
                hud.controls[self.hudModule.HUD_HOST] = Mock()
                create = hud.CreateChildControl

                def fail_selected(definition, *args):
                    return None if definition == template else create(definition, *args)

                with patch.object(hud, "CreateChildControl", side_effect=fail_selected):
                    with self.assertRaises(RuntimeError):
                        hud.Create()
                self.assertEqual(set(hud.controls), {self.hudModule.HUD_HOST})
                self.assertIsNone(hud.widgets)
                hud.Destroy()

    def test_hud_hides_native_buttons_on_initialization(self):
        client = self.clientClass("test", "client")
        client.OnUiInitFinished({})
        client.OnUiInitFinished({})
        for name in ("HidePauseGUI", "HideChatGUI", "HideVoiceGUI", "HideEmoteGUI",
                     "HideFoldGUI", "HideReportGUI", "HideNeteaseStoreGui",
                     "HideChangePersonGui"):
            getattr(self.api, name).assert_called_once_with(True)

    def test_dimension_change_reregisters_and_recreates_hud(self):
        client = self.clientClass("test", "client")
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        client.OnUiInitFinished({})
        first = client.hud
        first.island = None  # IslandHUD.Destroy ran when the engine dropped the UI
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        client.OnUiInitFinished({})
        self.assertEqual(self.api.RegisterUI.call_count, 4)
        self.assertEqual(self.api.CreateUI.call_count, 2)
        self.assertIsNot(client.hud, first)
        self.assertEqual(client.hud.widgets.active, "fps")

    def test_hud_still_creates_when_change_person_api_is_unavailable(self):
        with patch.object(self.api, "HideChangePersonGui", side_effect=AttributeError):
            client = self.clientClass("test", "client")
            client.OnUiInitFinished({})
        self.assertTrue(client.uiReady)
        self.api.CreateUI.assert_called_once_with(
            "hp_dynamicisland", "island_hud", {"isHud": 1})

    def test_command_notifies_only_issuing_player(self):
        command = json.loads((ROOT / "behavior_pack_eheMQ28N/netease_commands/"
                              "hp_dynamicisland_island_debug.json").read_text("utf-8"))
        server = self.serverClass("test", "server")
        server.OnCustomCommand({"command": "other"})
        server.NotifyToClient.assert_not_called()
        server.OnCustomCommand({"command": command["name"], "origin": {"entityId": "player1"}})
        server.NotifyToClient.assert_called_once_with("player1", "OpenIslandDebug", {})
        server.NotifyToClient.reset_mock()
        args = {"command": command["name"], "origin": {}}
        server.OnCustomCommand(args)
        self.assertTrue(args["return_failed"])
        server.NotifyToClient.assert_not_called()

    def test_liquid_glass_command_validates_and_notifies_player(self):
        command = json.loads((ROOT / "behavior_pack_eheMQ28N/netease_commands/"
                              "hp_dynamicisland_liquid_glass.json").read_text("utf-8"))
        server = self.serverClass("test", "server")
        for value, enabled in (("on", True), ("off", False), ("OFF", False)):
            server.NotifyToClient.reset_mock()
            args = {"command": command["name"], "origin": {"entityId": "player1"},
                    "args": [{"name": "off/on", "type": "str", "value": value}]}
            server.OnCustomCommand(args)
            server.NotifyToClient.assert_called_once_with(
                "player1", "SetLiquidGlass", {"enabled": enabled})
            self.assertNotIn("return_failed", args)
        server.NotifyToClient.reset_mock()
        for params in ([], [{"value": "maybe"}]):
            args = {"command": command["name"], "origin": {"entityId": "player1"},
                    "args": params}
            server.OnCustomCommand(args)
            self.assertTrue(args["return_failed"])
        server.NotifyToClient.assert_not_called()

    def test_liquid_glass_toggle_survives_hud_recreation(self):
        self.api.GetEngineCompFactory.return_value.CreatePostProcess.return_value.AddPostProcess.return_value = True
        client = self.clientClass("test", "client")
        client.OnSetLiquidGlass({"enabled": False})
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        client.OnUiInitFinished({})
        self.assertFalse(client.islandGlass.enabled)
        client.OnSetLiquidGlass({"enabled": True})
        self.assertTrue(client.islandGlass.enabled)
        client.OnSetLiquidGlass({"enabled": False})
        client.hud.island = None
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        client.OnUiInitFinished({})
        self.assertFalse(client.islandGlass.enabled)

    def test_liquid_glass_follows_render_dragon_graphics_mode(self):
        factory = self.api.GetEngineCompFactory.return_value
        factory.CreatePostProcess.return_value.AddPostProcess.return_value = True
        molang = factory.CreateQueryVariable.return_value.EvalMolangExpression
        client = self.clientClass("test", "client")
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        molang.return_value = {"value": 1.0}
        client.OnUiInitFinished({})
        self.assertFalse(client.islandGlass.enabled)
        client.OnSetLiquidGlass({"enabled": True})
        self.assertFalse(client.islandGlass.enabled)
        molang.return_value = {"value": 0.0}
        self.now += 2.0
        client.Update()
        self.assertTrue(client.islandGlass.enabled)
        molang.return_value = {"value": 1.0}
        client.Update()
        self.assertTrue(client.islandGlass.enabled)
        self.now += 2.0
        client.Update()
        self.assertFalse(client.islandGlass.enabled)
        client.OnSetLiquidGlass({"enabled": False})
        for unsupported in ({"value": 0.0}, {"error": "unknown query"}, None):
            molang.return_value = unsupported
            self.assertFalse(client.IsRenderDragon())
        self.now += 2.0
        client.Update()
        self.assertFalse(client.islandGlass.enabled)

    def test_settings_page_mirrors_commands(self):
        factory = self.api.GetEngineCompFactory.return_value
        factory.CreatePostProcess.return_value.AddPostProcess.return_value = True
        window = factory.CreateNeteaseWindow.return_value
        page = window.RegisterSettingInst.return_value
        page.GetToggleValue.return_value = False
        client = self.clientClass("test", "client")
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        client.OnUiInitFinished({})
        self.assertFalse(client.islandGlass.enabled)
        key, _, onToggle = page.AddToggle.call_args.args
        self.assertIs(page.AddToggle.call_args.kwargs["default"], True)
        onToggle(key, True)
        self.assertTrue(client.islandGlass.enabled)
        page.SetToggleValue.assert_not_called()
        client.OnSetLiquidGlass({"enabled": False})
        page.SetToggleValue.assert_called_once_with(key, False)
        page.SetToggleValue.side_effect = AttributeError("dispatch")
        client.OnSetLiquidGlass({"enabled": True})
        self.assertTrue(client.islandGlass.enabled)
        client.OnUiInitFinished({})
        page.AddToggle.assert_called_once()
        client.OnOpenIslandDebug = Mock()
        debugKey, _, _, onDebug = page.AddButton.call_args.args
        onDebug(debugKey, None)
        window.CloseSettingUI.assert_called_once_with()
        client.OnOpenIslandDebug.assert_called_once_with({})

    def test_settings_page_registration_failure_keeps_commands_working(self):
        factory = self.api.GetEngineCompFactory.return_value
        factory.CreateNeteaseWindow.return_value.RegisterSettingInst.return_value = None
        client = self.clientClass("test", "client")
        self.api.CreateUI.return_value = self.makeWidgetHUD()
        client.OnUiInitFinished({})
        client.OnSetLiquidGlass({"enabled": False})
        self.assertFalse(client.glassEnabled)


if __name__ == "__main__":
    unittest.main()
