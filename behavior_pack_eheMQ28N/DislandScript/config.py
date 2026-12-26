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
# Replace with the item id from the NetEase developer platform before release.
SettingItemId = "hp_dynamicisland"
SettingModName = "灵动岛"
SettingIcon = "textures/ui/dynamic_island_menu"
SettingGlassKey = "hp_dynamicisland_liquid_glass"
SettingDebugKey = "hp_dynamicisland_island_debug"
TargetInfoRequestEvent = "RequestTargetInfo"
TargetInfoResponseEvent = "UpdateTargetInfo"
TargetInfoReleaseEvent = "ReleaseTargetInfo"
WeatherRequestEvent = "RequestIslandWeather"
WeatherResponseEvent = "UpdateIslandWeather"
TargetInfoDistance = 15.0
TargetInfoRefreshSeconds = 0.5
