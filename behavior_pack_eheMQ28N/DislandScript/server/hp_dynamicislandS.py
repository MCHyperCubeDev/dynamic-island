# -*- coding: utf-8 -*-

import mod.server.extraServerApi as serverApi
from ..config import *
from .target_info_probe import TargetInfoProbe

ServerSystem = serverApi.GetServerSystemCls()


class hp_dynamicislandS(ServerSystem):

    def __init__(self, namespace, systemName):
        super(hp_dynamicislandS, self).__init__(namespace, systemName)
        print("{} Hello World!".format(ServerSystemName))
        self.target_probe = TargetInfoProbe()
        self.ListenForEvent(
            serverApi.GetEngineNamespace(), serverApi.GetEngineSystemName(),
            "CustomCommandTriggerServerEvent", self, self.OnCustomCommand)
        self.ListenForEvent(
            ModName, ClientSystemName, TargetInfoRequestEvent,
            self, self.OnTargetInfoRequest)
        self.ListenForEvent(
            ModName, ClientSystemName, TargetInfoReleaseEvent,
            self, self.OnTargetInfoRelease)
        self.ListenForEvent(
            ModName, ClientSystemName, WeatherRequestEvent,
            self, self.OnWeatherRequest)

    def OnWeatherRequest(self, args):
        player_id = args.get("__id__")
        if not player_id:
            return
        factory = serverApi.GetEngineCompFactory()
        dimension = factory.CreateDimension(player_id).GetEntityDimensionId()
        if dimension != 0:
            self.NotifyToClient(player_id, WeatherResponseEvent, {
                "dimension": dimension})
            return
        weather = factory.CreateWeather(serverApi.GetLevelId())
        position = factory.CreatePos(player_id).GetPos()
        biome = factory.CreateBiome(serverApi.GetLevelId()).GetBiomeName(
            tuple(int(value) for value in position), dimension) if position else None
        self.NotifyToClient(player_id, WeatherResponseEvent, {
            "dimension": dimension,
            "rain": bool(weather.IsRaining()),
            "thunder": bool(weather.IsThunder()),
            "biome": biome or ""
        })

    def OnTargetInfoRequest(self, args):
        player_id = args.get("__id__")
        if not player_id:
            return
        result = self.target_probe.Inspect(player_id, args)
        self.NotifyToClient(player_id, TargetInfoResponseEvent, result)

    def OnTargetInfoRelease(self, args):
        player_id = args.get("__id__")
        if player_id:
            self.target_probe.Release(player_id)

    def OnCustomCommand(self, args):
        if args["command"] != "island_debug":
            return
        playerId = args["origin"].get("entityId")
        if not playerId:
            args["return_failed"] = True
            args["return_msg_key"] = "请由玩家执行此命令"
            return
        self.NotifyToClient(playerId, IslandDebugOpenEvent, {})
        args["return_msg_key"] = "已请求打开灵动岛调试界面"

    def Destroy(self):
        self.target_probe = None
        self.UnListenAllEvents()
