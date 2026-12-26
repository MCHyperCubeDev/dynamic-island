# -*- coding: utf-8 -*-

import mod.client.extraClientApi as clientApi
from .island_spring import clock


class FpsWidget(object):

    def __init__(self, hud):
        self.hud = hud
        self.game = clientApi.GetEngineCompFactory().CreateGame(clientApi.GetLevelId())
        self.label = None
        self.text = None
        self.next_refresh = 0.0
        hud.RegisterWidget("fps", u"实时帧率", "dynamic_island.widget_text",
                           render=self.Render)

    def Render(self, screen, path, data):
        self.label = screen.GetBaseUIControl(path).asLabel()
        self.text = None
        self._refresh()

    def _refresh(self):
        text = "{} FPS".format(max(0, int(round(self.game.GetFps()))))
        if text != self.text:
            self.label.SetText(text)
            self.text = text
        self.next_refresh = clock() + 0.5

    def Update(self):
        if (self.hud.widgets is not None
                and self.hud.widgets.active == "fps"
                and self.label is not None and clock() >= self.next_refresh):
            self._refresh()
