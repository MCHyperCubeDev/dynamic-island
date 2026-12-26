# -*- coding: utf-8 -*-

import mod.client.extraClientApi as clientApi
from ..config import *
from .island_spring import clock
from .fps_widget import FpsWidget
from LiquidGlass import LiquidGlassManager
from .target_info_widget import TargetInfoWidget

ClientSystem = clientApi.GetClientSystemCls()

# Graphics modes that only exist on RenderDragon, where the GLSL glass cannot run.
RENDER_DRAGON_QUERY = "query.graphics_mode_is_any('deferred', 'raytraced')"

class hp_dynamicislandC(ClientSystem):

    def __init__(self, namespace, systemName):
        super(hp_dynamicislandC, self).__init__(namespace, systemName)
        print("{} Hello World!".format(ClientSystemName))
        self.uiReady = False
        self.openPending = False
        self.hud = None
        self.fpsWidget = None
        self.targetInfoWidget = None
        self.liquidGlass = None
        self.islandGlass = None
        self.glassEnabled = True
        self.settingInst = None
        self.renderDragon = False
        self.nextRendererCheck = 0.0
        self.nextWeatherRequest = 0.0
        self.ListenForEvent(
            clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(),
            "UiInitFinished", self, self.OnUiInitFinished)
        self.ListenForEvent(
            ModName, ServerSystemName, IslandDebugOpenEvent,
            self, self.OnOpenIslandDebug)
        self.ListenForEvent(
            ModName, ServerSystemName, LiquidGlassToggleEvent,
            self, self.OnSetLiquidGlass)
        self.ListenForEvent(
            ModName, ServerSystemName, TargetInfoResponseEvent,
            self, self.OnTargetInfoResponse)
        self.ListenForEvent(
            ModName, ServerSystemName, WeatherResponseEvent,
            self, self.OnWeatherResponse)
        self.ListenForEvent(
            clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(),
            "StartDestroyBlockClientEvent", self, self.OnStartDestroyBlock)
        self.ListenForEvent(
            clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(),
            "StopDestroyBlockClientEvent", self, self.OnStopDestroyBlock)
        self.ListenForEvent(
            clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(),
            "PlayerTryDestroyBlockClientEvent", self, self.OnDestroyBlock)
        self.ListenForEvent(
            clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName(),
            "GameRenderTickEvent", self, self.OnGameRenderTick)

    def OnUiInitFinished(self, args):
        if not self.uiReady:
            clientApi.HidePauseGUI(True)
            clientApi.HideChatGUI(True)
            clientApi.HideVoiceGUI(True)
            clientApi.HideEmoteGUI(True)
            clientApi.HideFoldGUI(True)
            clientApi.HideReportGUI(True)
            clientApi.HideNeteaseStoreGui(True)
            try:
                clientApi.HideChangePersonGui(True)
            except:
                pass
        # 切换维度后引擎会销毁全部 UI 和 UI 注册并重新触发 UiInitFinished，
        # 所以每次都要重新 RegisterUI 再创建 HUD
        debugRegistered = clientApi.RegisterUI(
            ModName, IslandDebugUIName, IslandDebugUICls, IslandDebugUIScreen)
        hudRegistered = clientApi.RegisterUI(
            ModName, IslandHUDName, IslandHUDCls, IslandHUDScreen)
        self.uiReady = debugRegistered and hudRegistered
        # IslandHUD.Destroy clears .island when the engine tears the HUD down
        if self.uiReady and (self.hud is None or self.hud.island is None
                             or clientApi.GetUI(ModName, IslandHUDName) is None):
            self.CreateHud()
        if self.openPending and self.uiReady:
            self.OnOpenIslandDebug({})
        self.RegisterSettings()

    def RegisterSettings(self):
        # UiInitFinished fires again after a dimension change; add controls once.
        if self.settingInst is not None:
            return
        self.settingInst = self.NeteaseWindow().RegisterSettingInst(
            SettingItemId, SettingModName, SettingIcon)
        if self.settingInst is None:
            print("[settings] Failed to register the settings page")
            return
        self.settingInst.AddToggle(
            SettingGlassKey, "液态玻璃", self.OnGlassSetting,
            default=self.glassEnabled)
        self.settingInst.AddButton(
            SettingDebugKey, "调试界面", "打开", self.OnDebugSetting)
        # The engine stores the player's choice; None means it has none.
        stored = self.settingInst.GetToggleValue(SettingGlassKey)
        if stored is not None:
            self.SetGlassEnabled(stored)

    def NeteaseWindow(self):
        return clientApi.GetEngineCompFactory().CreateNeteaseWindow(
            clientApi.GetLevelId())

    def OnGlassSetting(self, key, value):
        self.SetGlassEnabled(value)

    def OnDebugSetting(self, *args):
        self.NeteaseWindow().CloseSettingUI()
        self.OnOpenIslandDebug({})

    def CreateHud(self):
        if self.liquidGlass is not None and self.islandGlass is not None:
            self.liquidGlass.Detach(self.islandGlass)
        self.islandGlass = None
        self.fpsWidget = None
        self.targetInfoWidget = None
        self.hud = clientApi.CreateUI(ModName, IslandHUDName, {"isHud": 1})
        if self.hud is None:
            return
        self.fpsWidget = FpsWidget(self.hud)
        self.targetInfoWidget = TargetInfoWidget(self.hud, self)
        self.hud.InsertWidget("fps")
        self.nextWeatherRequest = 0.0
        if self.liquidGlass is None:
            self.liquidGlass = LiquidGlassManager(clientApi.GetLevelId())
        hud = self.hud
        self.islandGlass = self.liquidGlass.Attach(
            hud, hud.island.path,
            backgrounds=[hud.island.path + "/" + state
                         for state in ("default", "hover", "pressed")],
            opacity=lambda: 1.0 - hud.island.transparency,
            visible=lambda: clientApi.GetTopUI() == "hud_screen")
        hud.glass = self.islandGlass
        self.renderDragon = self.IsRenderDragon()
        self.ApplyGlassState()

    def IsRenderDragon(self):
        result = clientApi.GetEngineCompFactory().CreateQueryVariable(
            clientApi.GetLocalPlayerId()).EvalMolangExpression(RENDER_DRAGON_QUERY)
        # Engines without the query return an error entry instead of a value.
        return isinstance(result, dict) and result.get("value") == 1.0

    def ApplyGlassState(self):
        if self.islandGlass is not None:
            self.islandGlass.SetVisible(self.glassEnabled and not self.renderDragon)

    def OnSetLiquidGlass(self, args):
        self.SetGlassEnabled(args.get("enabled"))
        if self.settingInst is not None:
            # Keeps the settings page in step with the command.
            try:
                self.settingInst.SetToggleValue(SettingGlassKey, self.glassEnabled)
            except AttributeError as error:
                # Clients without the Cocos UI save the value, then fail to refresh it.
                print("[settings] Page not refreshed: {}".format(error))

    def SetGlassEnabled(self, enabled):
        # Kept on the system so a HUD rebuilt after a dimension change obeys it.
        self.glassEnabled = bool(enabled)
        self.ApplyGlassState()
        if self.glassEnabled and self.renderDragon:
            clientApi.GetEngineCompFactory().CreateTextNotifyClient(
                clientApi.GetLevelId()).SetLeftCornerNotify(
                    "当前为渲染龙图形模式，液态玻璃保持关闭")

    def OnOpenIslandDebug(self, args):
        if not self.uiReady:
            self.openPending = True
            return
        self.openPending = False
        if clientApi.GetUI(ModName, IslandDebugUIName) is None:
            if clientApi.PushScreen(ModName, IslandDebugUIName) is None:
                print("[island_debug] Failed to open UI")

    def OnTargetInfoResponse(self, args):
        if self.targetInfoWidget is not None:
            self.targetInfoWidget.OnServerInfo(args)

    def OnWeatherResponse(self, args):
        if self.hud is None:
            return
        if args.get("dimension") != 0:
            self.hud.SetWeather(None)
            return
        if args.get("thunder"):
            weather = "thunderstorm"
        elif args.get("rain"):
            biome = str(args.get("biome") or "").lower()
            weather = "snowflake" if any(
                name in biome for name in ("snow", "frozen", "ice", "grove")
            ) else "rain"
        else:
            weather = "sun"
        self.hud.SetWeather(weather)

    def OnStartDestroyBlock(self, args):
        if self.targetInfoWidget is not None:
            self.targetInfoWidget.StartMining(args)

    def OnStopDestroyBlock(self, args):
        if self.targetInfoWidget is not None:
            self.targetInfoWidget.StopMining(args)

    def OnDestroyBlock(self, args):
        if self.targetInfoWidget is not None:
            self.targetInfoWidget.FinishMining(args)

    def Update(self):
        # Players can switch graphics mode in-game, so keep checking.
        if self.islandGlass is not None and clock() >= self.nextRendererCheck:
            self.nextRendererCheck = clock() + 1.0
            renderDragon = self.IsRenderDragon()
            if renderDragon != self.renderDragon:
                self.renderDragon = renderDragon
                self.ApplyGlassState()
        if (self.hud is not None
                and clientApi.GetTopUI() == "hud_screen"
                and clock() >= self.nextWeatherRequest):
            self.nextWeatherRequest = clock() + 5.0
            self.NotifyToServer(WeatherRequestEvent, {})
        if self.fpsWidget is not None:
            self.fpsWidget.Update()
        if self.targetInfoWidget is not None:
            self.targetInfoWidget.Update()

    def OnGameRenderTick(self, args=None):
        if self.liquidGlass is not None:
            self.liquidGlass.Update()

    def Destroy(self):
        if self.liquidGlass is not None:
            self.liquidGlass.Destroy()
            self.liquidGlass = None
        self.islandGlass = None
        self.fpsWidget = None
        self.targetInfoWidget = None
        self.hud = None
        self.settingInst = None
        self.UnListenAllEvents()
