# -*- coding: utf-8 -*-

import json
import mod.client.extraClientApi as clientApi
from .island_api import AddIsland, DestroyIslands

ScreenNode = clientApi.GetScreenNodeCls()
ViewBinder = clientApi.GetViewBinderCls()
ViewRequest = clientApi.GetViewViewRequestCls()


class IslandDebugUI(ScreenNode):

    def __init__(self, namespace, name, param):
        ScreenNode.__init__(self, namespace, name, param)
        self.transparency = 0.0
        self.island = None
        self.comparison = None
        self.width = 66.0
        self.height = 25.0
        self.mountIndex = 0
        self.hidden = False

    MOUNTS = ("/island_host", "/island_host/left", "/island_host/right")
    API_BUTTONS = ("apply_animated", "apply_direct", "switch_mount", "toggle_visible",
                   "destroy_island", "recreate_island", "pair_animate", "remove_pair")

    def Create(self):
        self.CreateIsland()
        self.SetTransparencyLabel()
        self.SetDimensionLabels()
        for name in ("compact", "music", "transfer", "charging",
                     "call", "face_id", "collapse", "close"):
            button = self.GetBaseUIControl("/debug_panel/" + name).asButton()
            button.AddTouchEventParams({"isSwallow": True})
            button.SetButtonTouchUpCallback(self.OnDebugButton)
        for name in self.API_BUTTONS:
            button = self.GetBaseUIControl("/debug_panel/" + name).asButton()
            button.AddTouchEventParams({"isSwallow": True})
            button.SetButtonTouchUpCallback(self.OnApiButton)

    def CreateIsland(self):
        self.island = AddIsland(
            self, self.MOUNTS[self.mountIndex], name="island_bg",
            width=self.width, height=self.height, anchor="top_middle",
            offset=(0, 4), transparency=self.transparency)
        self.hidden = False
        self.SetPathLabel()

    def SetPathLabel(self):
        path = self.island.path if self.island is not None else "未创建"
        self.GetBaseUIControl("/debug_panel/path_label").asLabel().SetText(path)

    def SetDimensionLabels(self):
        for name, value in (("width", self.width), ("height", self.height)):
            title = "宽" if name == "width" else "高"
            self.GetBaseUIControl("/debug_panel/" + name + "_label").asLabel().SetText(
                "{} {}px".format(title, int(value)))

    @ViewBinder.binding(ViewBinder.BF_SliderChanged | ViewBinder.BF_SliderFinished)
    def OnWidthChanged(self, value, isFinish, _unused):
        self.width = float(int(25 + max(0.0, min(1.0, value)) * 275 + 0.5))
        self.SetDimensionLabels()
        return ViewRequest.Refresh

    @ViewBinder.binding(ViewBinder.BF_SliderChanged | ViewBinder.BF_SliderFinished)
    def OnHeightChanged(self, value, isFinish, _unused):
        self.height = float(int(25 + max(0.0, min(1.0, value)) * 135 + 0.5))
        self.SetDimensionLabels()
        return ViewRequest.Refresh

    @ViewBinder.binding(ViewBinder.BF_BindFloat)
    def GetWidthValue(self):
        return (self.width - 25.0) / 275.0

    @ViewBinder.binding(ViewBinder.BF_BindFloat)
    def GetHeightValue(self):
        return (self.height - 25.0) / 135.0

    def OnApiButton(self, args):
        name = args["ButtonPath"].rsplit("/", 1)[-1]
        # Catch only documented API failures at the interactive debug boundary.
        try:
            self.ApplyApiAction(name)
        except (ValueError, RuntimeError) as error:
            self.SetStatus("API 错误: {}".format(error))

    def ApplyApiAction(self, name):
        if name == "remove_pair":
            if self.comparison is not None:
                if not self.comparison.Destroy():
                    self.SetStatus("副岛销毁失败，可重试")
                    return
                self.comparison = None
            self.SetStatus("副岛已移除，主岛不变")
            return
        if name == "destroy_island":
            if self.island is not None:
                if not self.island.Destroy():
                    self.SetStatus("销毁失败，可重试")
                    return
                self.island = None
            self.SetPathLabel()
            self.SetStatus("主岛已销毁，可用当前宽高重建")
            return
        if name in ("recreate_island", "switch_mount"):
            if self.island is not None and not self.island.Destroy():
                self.SetStatus("旧控件销毁失败，未重建")
                return
            self.island = None
            self.SetPathLabel()
            if name == "switch_mount":
                self.mountIndex = (self.mountIndex + 1) % len(self.MOUNTS)
            self.CreateIsland()
            self.SetStatus("AddIsland 初始 {} x {}".format(int(self.width), int(self.height)))
            return
        if self.island is None:
            self.SetStatus("请先点击重建")
            return
        if name == "toggle_visible":
            if self.hidden:
                self.island.Show()
            else:
                self.island.Hide()
            self.hidden = not self.hidden
            self.SetStatus("已隐藏，尺寸与透明度保留" if self.hidden else "已显示")
            return
        if name == "pair_animate":
            if self.comparison is None:
                parent = "/island_host/right" if self.mountIndex != 2 else "/island_host/left"
                self.comparison = AddIsland(
                    self, parent, name="comparison", width=66, height=25,
                    anchor="bottom_middle", offset=(0, -4), transparency=0.35)
            first = self.island.SetSize(self.width, self.height, preset="auto")
            # Deliberately use different targets to make isolation visible.
            second = self.comparison.SetSize(
                84 if self.comparison.target == [150, 44] else 150, 44, preset="resize")
            self.SetStatus("双岛独立动画，副岛透明度 35%" if first and second else "双岛动画设置失败")
            return
        if name in ("apply_animated", "apply_direct"):
            animated = name == "apply_animated"
            if self.island.SetSize(self.width, self.height, animated=animated, preset="auto"):
                self.SetStatus("{} {} x {}".format(
                    "动画应用" if animated else "立即应用", int(self.width), int(self.height)))
            else:
                self.SetStatus("尺寸设置失败，请查看客户端日志")

    @ViewBinder.binding(ViewBinder.BF_SliderChanged | ViewBinder.BF_SliderFinished)
    def OnTransparencyChanged(self, value, isFinish, _unused):
        self.transparency = max(0.0, min(1.0, value))
        if self.island is not None:
            self.island.SetTransparency(self.transparency)
            self.transparency = self.island.transparency
        self.SetTransparencyLabel()
        return ViewRequest.Refresh

    @ViewBinder.binding(ViewBinder.BF_BindFloat)
    def GetTransparency(self):
        return self.transparency

    @ViewBinder.binding(ViewBinder.BF_BindInt)
    def GetTransparencySteps(self):
        return 1

    def SetTransparencyLabel(self):
        self.GetBaseUIControl("/debug_panel/transparency_label").asLabel().SetText(
            "透明度 {}%".format(int(self.transparency * 100.0 + 0.5)))

    def OnDebugButton(self, args):
        path = args["ButtonPath"]
        if path.rsplit("/", 1)[-1] == "close":
            if clientApi.GetTopScreen() is self:
                clientApi.PopScreen()
            return
        if self.island is None:
            self.SetStatus("请先点击重建")
            return
        params = self.GetBaseUIControl(path).GetPropertyBag()
        if not isinstance(params, dict):
            params = json.loads(params)
        self.width = float(params["width"])
        self.height = float(params["height"])
        self.SetDimensionLabels()
        if not self.island.SetSize(
                params["width"], params["height"],
                preset=params["preset"]):
            self.SetStatus("动画设置失败，请查看客户端日志")
            return
        motion = {"expand": u"展开", "collapse": u"收回", "resize": u"切换"}[params["preset"]]
        self.SetStatus(u"{}  {} x {} · {}".format(
            params["label"], params["width"], params["height"], motion))

    def Destroy(self):
        DestroyIslands(self)
        self.island = None
        self.comparison = None

    def SetStatus(self, text):
        self.GetBaseUIControl("/debug_panel/status").asLabel().SetText(text)
