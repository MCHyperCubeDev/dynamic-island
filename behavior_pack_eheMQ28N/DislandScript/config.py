# -*- coding: utf-8 -*-

ModName = "hp_dynamicisland"
ModVersion = "1.0"
ServerSystemName = "hp_dynamicislandS"
ServerSystemCls = "DislandScript.server.hp_dynamicislandS.hp_dynamicislandS"
ClientSystemName = "hp_dynamicislandC"
ClientSystemCls = "DislandScript.client.hp_dynamicislandC.hp_dynamicislandC"
IslandDebugUIName = "island_debug"
IslandDebugUICls = "DislandScript.client.IslandDebugUI.IslandDebugUI"
IslandDebugUIScreen = "dynamic_island.debug"
IslandHUDName = "island_hud"
IslandHUDCls = "DislandScript.client.IslandHUD.IslandHUD"
IslandHUDScreen = "dynamic_island.main"
IslandDebugOpenEvent = "OpenIslandDebug"
LiquidGlassToggleEvent = "SetLiquidGlass"
TargetInfoRequestEvent = "RequestTargetInfo"
TargetInfoResponseEvent = "UpdateTargetInfo"
TargetInfoReleaseEvent = "ReleaseTargetInfo"
WeatherRequestEvent = "RequestIslandWeather"
WeatherResponseEvent = "UpdateIslandWeather"
TargetInfoDistance = 15.0
TargetInfoRefreshSeconds = 0.5
