"""Host-side API/lifetime checks. The real renderer is checked in-game."""
import importlib.util
import gc
import sys
import unittest
import weakref
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]


class Screen:
    def __init__(self):
        self.controls = {}

    def GetBaseUIControl(self, path):
        return self.controls.get(path)

    def add(self, path, pos=(50, 40), size=(100, 30)):
        control = Mock()
        control.GetVisible.return_value = True
        control.GetGlobalPosition.return_value = pos
        control.GetSize.return_value = size
        control.SetAlpha.return_value = None
        self.controls[path] = control
        return control


class LiquidGlassTests(unittest.TestCase):
    def setUp(self):
        api = ModuleType("mod.client.extraClientApi")
        self.factory = Mock()
        api.GetEngineCompFactory = Mock(return_value=self.factory)
        api.GetLevelId = lambda: "level"
        self.post = self.factory.CreatePostProcess.return_value
        self.post.AddPostProcess.return_value = True
        self.post.SetEnableByName.return_value = True
        self.post.SetParameter.return_value = True
        self.post.PostPassResultToOtherPass.return_value = True
        self.game = self.factory.CreateGame.return_value
        self.game.GetScreenSize.return_value = (568, 296)
        self.game.GetScreenViewInfo.return_value = (1704, 888, 0, 0)
        modules = {name: ModuleType(name) for name in ("mod", "mod.client")}
        modules[api.__name__] = api
        patches = patch.dict(sys.modules, modules)
        patches.start()
        self.addCleanup(patches.stop)
        spec = importlib.util.spec_from_file_location(
            "_test_liquid", ROOT / "behavior_pack_eheMQ28N/LiquidGlass/__init__.py")
        self.lib = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.lib)
        self.manager = self.lib.LiquidGlassManager("level")
        self.addCleanup(self.manager.Destroy)
        self.screen = Screen()
        self.parent = self.screen.add("/root")
        self.first = self.screen.add("/root/first")
        self.bg = self.screen.add("/root/first/bg")
        self.second = self.screen.add("/root/second", (220, 80))

    def attach(self, **kwargs):
        return self.manager.Attach(
            self.screen, "/root/first",
            backgrounds=[("/root/first/bg", 0.65)], **kwargs)

    def test_same_level_shares_manager_across_callers(self):
        self.assertIs(self.lib.LiquidGlassManager("level"), self.manager)

    def test_live_geometry_tracks_motion_scale_and_corner_independently(self):
        surface = self.attach(radius=0)
        self.assertTrue(self.manager.Update())
        self.post.SetParameter.assert_any_call(surface.effect.name, "ui_scale", 3.0)
        self.post.SetParameter.assert_any_call(surface.effect.name, "radius", 0.0)
        self.bg.SetAlpha.assert_called_with(0.0)
        self.first.GetGlobalPosition.return_value = (70, 90)
        self.first.GetSize.return_value = (200, 80)
        self.manager.Update()
        expected = [70 / 568, 1 - 170 / 296, 200 / 568, 80 / 296]
        self.post.SetParameter.assert_any_call(surface.effect.name, "rect", expected)
        self.game.GetScreenSize.return_value = (852, 444)
        self.manager.Update()
        self.post.SetParameter.assert_any_call(surface.effect.name, "ui_scale", 2.0)

    def test_unchanged_geometry_does_not_resubmit_parameters(self):
        self.attach()
        self.manager.Update()
        self.post.SetParameter.reset_mock()
        self.post.PostPassResultToOtherPass.reset_mock()
        self.manager.Update()
        self.post.SetParameter.assert_not_called()
        self.post.PostPassResultToOtherPass.assert_not_called()

    def test_hidden_parent_restores_background_and_resumes(self):
        surface = self.attach()
        self.manager.Update()
        self.parent.GetVisible.return_value = False
        self.assertFalse(self.manager.Update())
        self.assertFalse(surface.active)
        self.bg.SetAlpha.assert_called_with(0.65)
        self.parent.GetVisible.return_value = True
        self.assertTrue(self.manager.Update())
        self.assertTrue(surface.active)

    def test_zero_opacity_disables_and_restores_then_recovers(self):
        alpha = [1.0]
        surface = self.attach(opacity=lambda: alpha[0])
        self.manager.Update()
        alpha[0] = 0.0
        self.assertFalse(self.manager.Update())
        self.assertFalse(surface.active)
        self.bg.SetAlpha.assert_called_with(0.65)
        alpha[0] = 0.4
        self.assertTrue(self.manager.Update())
        self.post.SetParameter.assert_any_call(surface.effect.name, "opacity", 0.4)

    def test_multi_surface_links_composites_and_survives_hidden_first(self):
        first = self.attach()
        second = self.manager.Attach(self.screen, "/root/second")
        self.assertTrue(self.manager.Update())
        self.post.PostPassResultToOtherPass.assert_called_with(
            first.effect.name, 3, second.effect.name, 3, 3)
        self.assertTrue(first.active and second.active)
        first.SetVisible(False)
        self.manager.Update()
        self.post.SetParameter.assert_any_call(
            second.effect.name, "has_previous", 0.0)
        self.assertFalse(first.active)
        self.assertTrue(second.active)

    def test_destroy_recycles_engine_slot_in_original_render_order(self):
        first = self.attach()
        second = self.manager.Attach(self.screen, "/root/second")
        self.manager.Update()
        self.assertTrue(self.manager.Detach(first))
        replacement = self.attach()
        self.assertIs(replacement.effect, first.effect)
        self.assertEqual(self.post.AddPostProcess.call_count, 2)
        self.manager.Update()
        self.assertEqual(self.manager._surfaces, [replacement, second])
        self.assertTrue(replacement.active and second.active)
        self.assertTrue(first.Destroy())

    def test_registration_failure_leaves_original_ui_and_can_retry(self):
        self.post.AddPostProcess.return_value = False
        self.assertIsNone(self.attach())
        self.bg.SetAlpha.assert_not_called()
        self.post.AddPostProcess.return_value = True
        self.assertIsNotNone(self.attach())
        self.assertEqual(len(self.manager._slots), 1)

    def test_link_failure_keeps_other_surface_active_and_restores_background(self):
        first = self.attach()
        second = self.manager.Attach(self.screen, "/root/second")
        self.post.PostPassResultToOtherPass.return_value = False
        self.manager.Update()
        self.assertTrue(first.active)
        self.assertFalse(second.active)
        self.assertIn("/root/second", self.manager.last_error)

    def test_parameter_failure_restores_old_background_and_recovers(self):
        surface = self.attach()
        self.manager.Update()
        self.first.GetSize.return_value = (150, 50)
        self.post.SetParameter.return_value = False
        self.assertFalse(self.manager.Update())
        self.assertFalse(surface.active)
        self.bg.SetAlpha.assert_called_with(0.65)
        self.post.SetParameter.return_value = True
        self.assertTrue(self.manager.Update())

    def test_deleted_control_and_closed_screen_release_surfaces(self):
        surface = self.attach()
        self.manager.Update()
        del self.screen.controls[surface.path]
        self.manager.Update()
        self.assertTrue(surface._destroyed)
        self.assertFalse(surface.active)
        self.assertEqual(self.manager._surfaces, [])
        self.screen.add("/root/first")
        new_surface = self.attach()
        self.manager.Update()
        self.assertTrue(self.manager.DestroyForScreen(self.screen))
        self.assertFalse(new_surface.active)
        self.bg.SetAlpha.assert_called_with(0.65)

    def test_screen_is_not_kept_alive_by_binding(self):
        self.attach()
        ref = weakref.ref(self.screen)
        self.screen = None
        gc.collect()
        self.assertIsNone(ref())
        self.manager.Update()
        self.assertEqual(self.manager._surfaces, [])

    def test_visible_predicate_and_bad_callback_do_not_interrupt_other_glass(self):
        first = self.attach(visible=False)
        second = self.manager.Attach(self.screen, "/root/second")
        self.manager.Update()
        self.assertFalse(first.active)
        self.assertTrue(second.active)
        first.visible = lambda: 1 / 0
        self.manager.Update()
        self.assertTrue(second.active)
        self.assertIsNotNone(self.manager.last_error)

    def test_partial_offscreen_geometry_keeps_original_rounded_outline(self):
        self.first.GetGlobalPosition.return_value = (-20, 40)
        surface = self.attach()
        self.assertTrue(self.manager.Update())
        self.assertLess(surface.effect._rect[0], 0)
        self.first.GetGlobalPosition.return_value = (-200, 40)
        self.assertFalse(self.manager.Update())
        self.bg.SetAlpha.assert_called_with(0.65)

    def test_invalid_binding_and_style_fail_before_registration(self):
        for kwargs in ({"radius": -1}, {"radius": float("nan")},
                       {"opacity": float("inf")}, {"radius": True}):
            with self.assertRaises(ValueError):
                self.attach(**kwargs)
        with self.assertRaises(ValueError):
            self.manager.Attach(self.screen, "/missing")
        with self.assertRaises(ValueError):
            self.manager.Attach(
                self.screen, "/root/first", backgrounds=["/root/second"])
        self.post.AddPostProcess.assert_not_called()
        self.attach()
        with self.assertRaises(ValueError):
            self.attach()

    def test_partial_background_failure_rolls_back_without_hiding_other_glass(self):
        broken_bg = self.screen.add("/root/first/broken_bg")
        def set_alpha(alpha):
            if alpha == 0.0:
                raise RuntimeError("stale control")
        broken_bg.SetAlpha.side_effect = set_alpha
        first = self.manager.Attach(
            self.screen, "/root/first",
            backgrounds=[("/root/first/bg", 0.65), "/root/first/broken_bg"])
        second = self.manager.Attach(self.screen, "/root/second")
        self.assertTrue(self.manager.Update())
        self.assertFalse(first.active)
        self.assertTrue(second.active)
        self.bg.SetAlpha.assert_called_with(0.65)
        self.assertIn("stale control", self.manager.last_error)

    def test_false_disable_result_is_reported_and_destroy_can_retry(self):
        surface = self.attach()
        self.manager.Update()
        self.post.SetEnableByName.return_value = False
        self.assertFalse(surface.Destroy())
        self.assertTrue(surface.active)
        self.post.SetEnableByName.return_value = True
        self.assertTrue(surface.Destroy())
        self.assertFalse(surface.active)
        self.bg.SetAlpha.assert_called_with(0.65)


if __name__ == "__main__":
    unittest.main()
