# -*- coding: utf-8 -*-

import math
import uuid

import mod.client.extraClientApi as clientApi
from .island_api import AddIsland, DestroyIslands
from .island_spring import clock
from .island_widgets import WidgetSlot


ScreenNode = clientApi.GetScreenNodeCls()
HUD_HOST = (
    "/variables_button_mappings_and_controls/safezone_screen_matrix/inner_matrix/"
    "safezone_screen_panel/root_screen_panel/island_host")


class IslandHUD(ScreenNode):

    def __init__(self, namespace, name, param):
        ScreenNode.__init__(self, namespace, name, param)
        self.island = None
        self.dismiss = None
        self.actions = None
        self.action_buttons = []
        self.action_visuals = []
        self.content_namespace = "island_content_" + uuid.uuid4().hex
        self.content_animations = set()
        self.content_motion = None
        self.content_generation = 0
        self.content_ready = False
        self.expanded = False
        self.widgets = None
        self.editing_widgets = False
        self.target_panel = None
        self.target_container = None
        self.target_container_visible = False
        self.target_container_cells = []
        # Pooled container cells: (cell, icon, count label) and bound slot.
        self.target_container_pool = []
        self.target_container_slots = []
        self.target_container_signature = None
        self.target_visible = False
        self.target_key = None
        self.target_info = None
        self.target_preview = None
        self.target_item_controls = []
        # Pooled item cells, reused across targets instead of recreated.
        self.target_item_pool = []
        self.target_item_slots = []
        self.target_items_signature = None
        self.dismissed_target = None
        self.follow_position = None
        self.follow_time = None
        self.follow_start = None
        self.follow_target = None
        self.follow_animation = None
        self.follow_bank = 0
        self.follow_namespace = "island_follow_" + uuid.uuid4().hex
        self.target_offset = None
        self.compacting = False
        self.weather = None
        self.weather_icon = None
        self.weather_aligned = False
        self.glass = None

    def Create(self):
        host = self.GetBaseUIControl(HUD_HOST)
        self.dismiss = self.CreateChildControl(
            "dynamic_island.dismiss", "dismiss", host, True)
        if self.dismiss is None:
            raise RuntimeError("failed to create island dismiss control")
        self.dismiss.SetVisible(False)
        self.dismiss.asButton().AddTouchEventParams({"isSwallow": False})
        self.dismiss.asButton().SetButtonTouchUpCallback(self.OnOutsideClick)
        self.island = AddIsland(
            self, HUD_HOST, name="island",
            width=66, height=25, anchor="top_middle",
            offset=(0, 8), transparency=0.0, on_click=self.OnIslandClick)
        self.weather_icon = self.GetBaseUIControl(self.island.path + "/weather")
        self.actions = self.CreateChildControl(
            "dynamic_island.actions", "actions",
            self.GetBaseUIControl(self.island.path), True)
        if self.actions is None:
            DestroyIslands(self)
            self.island = None
            self.RemoveChildControl(self.dismiss)
            self.dismiss = None
            raise RuntimeError("failed to create island action controls")
        self.actions.SetVisible(False)
        for name in ("chat", "pause", "perspective", "fold", "widget_edit"):
            path = self.island.path + "/actions/" + name
            button = self.GetBaseUIControl(path)
            button.asButton().AddTouchEventParams({"isSwallow": True})
            button.asButton().SetButtonTouchUpCallback(self.OnActionButton)
            button.SetTouchEnable(False)
            self.action_buttons.append(button)
            states = (("default", 1.0), ("hover", 1.0), ("pressed", 1.0))
            if name == "widget_edit":
                states = (("default", 0.65), ("hover", 0.85),
                          ("pressed", 1.0), ("label", 1.0))
            for child, alpha in states:
                visual = self.GetBaseUIControl(path + "/" + child)
                visual.SetAlpha(0.0)
                self.action_visuals.append((visual, alpha))
        try:
            self.widgets = WidgetSlot(self, self.island.path)
            self._load_json_widgets()
            if not self.widgets.InsertWidget("text", {"text": u"灵动岛"}):
                raise RuntimeError("failed to create default widget")
            for name in ("previous", "next", "apply", "clear", "back"):
                button = self.GetBaseUIControl(
                    self.widgets.editor_path + "/" + name).asButton()
                button.AddTouchEventParams({"isSwallow": True})
                button.SetButtonTouchUpCallback(self.OnWidgetEditorButton)
        except Exception:
            self.Destroy()
            raise

    def _load_json_widgets(self):
        loader = getattr(clientApi, "GetModConfigJson", None)
        if not callable(loader):
            return
        config = loader("modconfigs/island_widgets.json")
        if not isinstance(config, dict):
            return
        definitions = config.get("widgets", [])
        if not isinstance(definitions, list):
            raise ValueError("island widget config widgets must be a list")
        for definition in definitions:
            self.widgets.RegisterJsonWidget(definition)

    def RegisterWidget(self, *args, **kwargs):
        return self.widgets.RegisterWidget(*args, **kwargs)

    def RegisterJsonWidget(self, definition):
        return self.widgets.RegisterJsonWidget(definition)

    def InsertWidget(self, key, data=None):
        return self.widgets.InsertWidget(key, data)

    def ClearWidget(self):
        return self.widgets.ClearWidget()

    def ShowTargetInfo(self, key, info):
        if self.island is None or (self.expanded and not self.target_visible):
            return False
        # UpdateScreen(True) is a full synchronous layout pass; only pay for it
        # when the shown content actually changed.
        changed = not self.target_visible
        if self.target_panel is None:
            changed = True
            self.target_panel = self.CreateChildControl(
                "dynamic_island.target_info", "target_info",
                self.GetBaseUIControl(self.island.path), True)
            if self.target_panel is None:
                return False
            self.target_offset = None
        container = info.get("container")
        if container is not None and self.target_container is None:
            changed = True
            self.target_container = self.CreateChildControl(
                "dynamic_island.target_container", "target_container",
                self.GetBaseUIControl(self.island.path), True)
            if self.target_container is None:
                return False
            self.target_offset = None
        previous = self.target_info
        was_container = self.target_container_visible
        for field in ("name", "identifier"):
            if previous is None or info.get(field) != previous.get(field):
                changed = True
                self.GetBaseUIControl(
                    self.island.path + "/target_info/content/header/info/" +
                    field).asLabel().SetText(info.get(field, ""))
        if previous is None or any(
                info.get(field) != previous.get(field)
                for field in ("health", "armor")):
            changed = True
            health = info.get("health")
            row_path = self.island.path + "/target_info/content/header/info/entity_hearts"
            row = self.GetBaseUIControl(row_path)
            count = 0 if not health else min(
                20, int(math.ceil(health["maximum"] / 2.0)))
            height = 3 + 8 * ((count + 9) // 10) if count else 0
            row.SetVisible(bool(count))
            row.SetFullSize("x", {"absoluteValue": 8 * min(count, 10)})
            row.SetFullSize("y", {"absoluteValue": height})
            if count:
                maximum = health["maximum"]
                current = min(health["current"], maximum)
                units = int(math.ceil(current * 40.0 / maximum
                                      if maximum > 40 else current))
                for index in range(20):
                    path = row_path + "/heart_" + str(index)
                    self.GetBaseUIControl(path).SetVisible(index < count)
                    if index < count:
                        red = self.GetBaseUIControl(path + "/red")
                        amount = max(0, min(2, units - index * 2))
                        red.SetVisible(amount > 0)
                        red.asImage().SetSpriteClipRatio(1.0 - amount / 2.0)
            armor = info.get("armor")
            armor_row_path = (
                self.island.path +
                "/target_info/content/header/info/entity_armor")
            armor_row = self.GetBaseUIControl(armor_row_path)
            armor_value = min(20, int(math.ceil(armor))) if armor and armor > 0 else 0
            armor_icons = (armor_value + 1) // 2
            armor_visible = armor_icons > 0
            armor_row.SetVisible(armor_visible)
            armor_row.SetFullSize(
                "x", {"absoluteValue": 8 * armor_icons})
            armor_row.SetFullSize(
                "y", {"absoluteValue": 11 if armor_visible else 0})
            if armor_visible:
                full = armor_value // 2
                half = armor_value % 2
                for index in range(10):
                    icon = self.GetBaseUIControl(
                        armor_row_path + "/armor_" + str(index))
                    icon.SetVisible(index < armor_icons)
                    if index < armor_icons:
                        self.GetBaseUIControl(
                            armor_row_path + "/armor_" + str(index) +
                            "/full").SetVisible(index < full)
                        self.GetBaseUIControl(
                            armor_row_path + "/armor_" + str(index) +
                            "/half").SetVisible(
                                index == full and bool(half))
        self.target_info = dict(info)
        self.target_container_visible = container is not None
        if self.target_container_visible != was_container:
            changed = True
        self.target_panel.SetVisible(not self.target_container_visible)
        if self.target_container is not None:
            self.target_container.SetVisible(self.target_container_visible)
        if self.target_container_visible:
            base = self.island.path + "/target_container/content/"
            for field in ("name", "identifier"):
                if not was_container or previous is None or (
                        info.get(field) != previous.get(field)):
                    self.GetBaseUIControl(base + field).asLabel().SetText(
                        info.get(field, ""))
            if self._render_container(container):
                changed = True
        self._position_target_panel()
        if key[0] != "Entity" and not self.target_container_visible:
            self.ResetFollow()
        self._preview_laid_out = False
        if not self.target_container_visible:
            if self._render_target_items(info):
                changed = True
            # The preview runs its own layout pass before binding its model.
            if self._set_target_preview(info.get("preview")):
                changed = True
        if changed and not self._preview_laid_out:
            self.UpdateScreen(True)
        # Size the spring from the laid-out content, so Update() does not
        # start a second "resize" spring one frame later.
        if not self.target_visible:
            if not self.island.SetSize(*self._target_size(), preset="expand"):
                return False
            self.compacting = False
            if self.content_motion is not None:
                self._stop_content_animation()
            self.content_ready = False
            self.actions.SetVisible(False)
            for button in self.action_buttons:
                button.SetTouchEnable(False)
            self.widgets.slot.SetAnchorFrom("top_left")
            self.widgets.slot.SetAnchorTo("top_left")
            self.widgets.slot.SetFullPosition("x", {"absoluteValue": 6})
            self.widgets.slot.SetFullPosition("y", {"absoluteValue": 4})
            self.widgets.slot.SetVisible(True)
            self.weather_aligned = False
            self.dismiss.SetVisible(True)
            self.target_visible = True
            self.expanded = True
            self._sync_weather()
        self.target_key = key
        return True

    def FollowEntity(self, screen_pos, now):
        if not self.target_visible or self.island is None:
            return
        host = self.GetBaseUIControl(HUD_HOST)
        width, height = host.GetSize()
        if width <= 0 or height <= 0:
            return
        control = self.GetBaseUIControl(self.island.path)
        island_width, island_height = control.GetSize()
        target_x = max(4.0, min(
            width - island_width - 4.0,
            screen_pos[0] * width - island_width * 0.5))
        target_y = max(4.0, min(
            height - island_height - 4.0,
            screen_pos[1] * height - island_height - 6.0))
        if self.follow_position is None:
            control.SetAnchorFrom("top_left")
            control.SetAnchorTo("top_left")
            self.follow_position = [(width - island_width) * 0.5, 8.0]
            self.follow_start = list(self.follow_position)
            self.follow_target = list(self.follow_position)
            self.follow_time = now
            for axis, value in zip(("x", "y"), self.follow_position):
                control.SetFullPosition(axis, {"absoluteValue": value})
        fraction = max(0.0, min(1.0, (now - self.follow_time) / 0.12))
        blend = 1.0 - (1.0 - fraction) ** 3
        self.follow_position = [
            start + (end - start) * blend
            for start, end in zip(self.follow_start, self.follow_target)]
        if now - self.follow_time < 1.0 / 30.0 or max(
                abs(end - start) for start, end in zip(
                    self.follow_position, (target_x, target_y))) < 0.5:
            return
        end = [target_x, target_y]
        name = "follow_{}".format(1 - self.follow_bank)
        animation = {
            "namespace": self.follow_namespace,
            name: {"anim_type": "offset", "from": self.follow_position,
                   "to": end, "duration": 0.12, "easing": "out_cubic"}}
        if not clientApi.RegisterUIAnimations(animation, True):
            return
        if self.follow_animation:
            control.RemoveAnimation("offset")
        for axis, value in zip(("x", "y"), self.follow_position):
            control.SetFullPosition(axis, {"absoluteValue": value})
        if not control.SetAnimation("offset", self.follow_namespace, name, True):
            clientApi.UnregisterUIAnimation(self.follow_namespace, name)
            if self.follow_animation:
                clientApi.UnregisterUIAnimation(
                    self.follow_namespace, self.follow_animation)
            self.follow_animation = None
            for axis, value in zip(("x", "y"), end):
                control.SetFullPosition(axis, {"absoluteValue": value})
            self.follow_position = end
            self.follow_start = end
            self.follow_target = end
        else:
            if self.follow_animation:
                clientApi.UnregisterUIAnimation(
                    self.follow_namespace, self.follow_animation)
            self.follow_animation = name
            self.follow_start = list(self.follow_position)
            self.follow_target = end
            self.follow_bank = 1 - self.follow_bank
        self.follow_time = now

    def ResetFollow(self):
        if self.island is None:
            return
        control = self.GetBaseUIControl(self.island.path)
        if self.follow_animation:
            control.RemoveAnimation("offset")
            clientApi.UnregisterUIAnimation(
                self.follow_namespace, self.follow_animation)
            self.follow_animation = None
        if self.follow_position is None:
            return
        control.SetAnchorFrom("top_middle")
        control.SetAnchorTo("top_middle")
        control.SetFullPosition("x", {"absoluteValue": 0})
        control.SetFullPosition("y", {"absoluteValue": 8})
        self.follow_position = None
        self.follow_time = None
        self.follow_start = None
        self.follow_target = None

    def _position_target_panel(self):
        offset = int(math.ceil(self.widgets.slot.GetSize()[1])) + 5
        if offset == self.target_offset:
            return
        for panel in (self.target_panel, self.target_container):
            if panel is not None:
                panel.SetFullPosition("y", {"absoluteValue": offset})
        self.target_offset = offset

    def _set_target_preview(self, preview):
        """Return True when the preview changed."""
        if preview == self.target_preview:
            return False
        self.target_preview = None
        base = self.island.path + "/target_info/content/header/preview/"
        item = self.GetBaseUIControl(base + "item")
        doll = self.GetBaseUIControl(base + "doll")
        item.SetVisible(False)
        doll.SetVisible(False)
        if not preview:
            return True
        control = item if preview["type"] == "item" else doll
        control.SetVisible(True)
        # Resolve the visible renderer's bounds before assigning its model.
        self.UpdateScreen(True)
        self._preview_laid_out = True
        if preview["type"] == "item":
            renderer = item.asItemRenderer()
            if (renderer.SetUiItem(
                    preview["name"], preview.get("aux", 0),
                    preview.get("enchanted", False),
                    preview.get("user_data"))
                    or renderer.SetUiItem("minecraft:unknown", 0)):
                self.target_preview = dict(preview)
            else:
                item.SetVisible(False)
            return True
        params = {
            "entity_id": preview["entity_id"],
            "scale": preview.get("scale", 0.36),
            "render_depth": -35,
            "init_rot_y": 25
        }
        if doll.asNeteasePaperDoll().RenderEntity(params):
            self.target_preview = dict(preview)
        else:
            doll.SetVisible(False)
        return True

    def _render_target_items(self, info):
        """Return True when the item grid changed.

        Cells are pooled: switching targets only toggles visibility and binds
        slots whose item differs, instead of removing and recreating controls.
        """
        tools = list(info.get("tools") or [])
        items = [
            item for item in tools + list(info.get("items") or [])
            if item and item.get("newItemName")
        ][:54]
        signature = tuple(
            (item.get("newItemName"), item.get("newAuxValue", 0),
             bool(item.get("enchanted")), repr(item.get("userData")))
            for item in items)
        if signature == self.target_items_signature:
            return False
        self.target_items_signature = signature
        base = self.island.path + "/target_info/content/header/info/items/"
        parent = self.GetBaseUIControl(base[:-1])
        parent.SetVisible(bool(items))
        shown = []
        for index, item in enumerate(items):
            name = "item_" + str(index)
            if index < len(self.target_item_pool):
                control = self.target_item_pool[index]
            else:
                control = self.CreateChildControl(
                    "dynamic_island.target_item", name, parent, True)
                if control is None:
                    break
                control.SetFullPosition("x", {
                    "absoluteValue": (index % 6) * 18})
                control.SetFullPosition("y", {
                    "absoluteValue": 3 + (index // 6) * 18})
                self.target_item_pool.append(control)
                self.target_item_slots.append(None)
            control.SetVisible(True)
            if self.target_item_slots[index] != signature[index]:
                icon = self.GetBaseUIControl(base + name + "/icon")
                renderer = icon.asItemRenderer()
                used = renderer.SetUiItem(
                    item["newItemName"], item.get("newAuxValue", 0),
                    bool(item.get("enchanted")), item.get("userData"))
                if not used:
                    used = renderer.SetUiItem("minecraft:unknown", 0)
                icon.SetVisible(bool(used))
                self.target_item_slots[index] = signature[index] if used else None
            shown.append(control)
        for index in range(len(shown), len(self.target_item_controls)):
            self.target_item_pool[index].SetVisible(False)
            # Rebind when shown again: renderers bind while visible.
            self.target_item_slots[index] = None
        self.target_item_controls = shown
        if not shown:
            parent.SetFullSize("x", {"absoluteValue": 0})
            parent.SetFullSize("y", {"absoluteValue": 0})
            return True
        rows = (len(shown) + 5) // 6
        parent.SetFullSize("x", {"absoluteValue": 18 * min(6, len(shown))})
        parent.SetFullSize("y", {"absoluteValue": 6 + rows * 18})
        return True

    def _render_container(self, container):
        """Return True when the container grid changed.

        Cells are pooled across containers of different sizes (a chest and a
        furnace): extra cells are hidden instead of removed and recreated,
        and only slots whose item changed are bound again.
        """
        size = max(1, min(54, int(container.get("size") or 27)))
        rows = (size + 8) // 9
        base = self.island.path + "/target_container/content/grid"
        grid = self.GetBaseUIControl(base)
        grid.SetFullSize("y", {"absoluteValue": rows * 13})
        pool = self.target_container_pool
        created = False
        while len(pool) < size:
            index = len(pool)
            control = self.CreateChildControl(
                "dynamic_island.target_container_cell",
                "cell_" + str(index), grid, True)
            if control is None:
                break
            control.SetFullPosition(
                "x", {"absoluteValue": (index % 9) * 13})
            control.SetFullPosition(
                "y", {"absoluteValue": (index // 9) * 13})
            cell_path = base + "/cell_" + str(index)
            pool.append((control, self.GetBaseUIControl(cell_path + "/icon"),
                         self.GetBaseUIControl(cell_path + "/count")))
            self.target_container_slots.append(None)
            created = True
        shown = min(size, len(pool))
        previous = len(self.target_container_cells)
        for index in range(shown, previous):
            pool[index][0].SetVisible(False)
            self.target_container_slots[index] = None
        for index in range(previous, shown):
            pool[index][0].SetVisible(True)
        self.target_container_cells = [cell for cell, _, _ in pool[:shown]]
        slots = {}
        for entry in container.get("slots") or []:
            index = entry.get("slot")
            if isinstance(index, int) and 0 <= index < size:
                slots[index] = entry.get("item")
        signature = tuple(
            (item.get("newItemName"), item.get("newAuxValue", 0),
             bool(item.get("enchanted")), repr(item.get("userData")),
             item.get("count", 1))
            if item and item.get("newItemName") else None for item in
            (slots.get(index) for index in range(size)))
        if (signature == self.target_container_signature and not created
                and shown == previous):
            return False
        self.target_container_signature = signature
        stale = [index for index in range(shown)
                 if self.target_container_slots[index] != ("bound", signature[index])]
        if created or any(signature[index] is not None for index in stale):
            self.UpdateScreen(True)
        for index in stale:
            _, icon, count_label = pool[index]
            item = slots.get(index)
            self.target_container_slots[index] = ("bound", signature[index])
            if signature[index] is None:
                icon.SetVisible(False)
                count_label.SetVisible(False)
                continue
            count_label.SetVisible(False)
            icon.SetVisible(True)
            renderer = icon.asItemRenderer()
            success = renderer.SetUiItem(
                item["newItemName"], item.get("newAuxValue", 0),
                bool(item.get("enchanted")), item.get("userData"))
            if not success:
                success = renderer.SetUiItem("minecraft:unknown", 0)
            icon.SetVisible(bool(success))
            if success:
                count_label.asLabel().SetText(str(item.get("count", 1)))
                count_label.SetVisible(True)
            else:
                self.target_container_slots[index] = None
        return True

    def HideTargetInfo(self):
        if not self.target_visible:
            return True
        if not self.island.SetSize(*self._compact_size(), preset="collapse"):
            return False
        self.ResetFollow()
        self.target_panel.SetVisible(False)
        if self.target_container is not None:
            self.target_container.SetVisible(False)
        self.target_container_signature = None
        self.target_container_slots = [None] * len(self.target_container_slots)
        self.target_preview = None
        self.target_visible = False
        self.expanded = False
        self.dismiss.SetVisible(False)
        self.compacting = True
        self.widgets.slot.SetVisible(True)
        self._sync_weather()
        return True

    def SetWeather(self, weather):
        if weather not in (None, "sun", "rain", "snowflake", "thunderstorm"):
            return
        if weather != self.weather:
            self.weather = weather
            if weather is not None and self.weather_icon is not None:
                self.weather_icon.asImage().SetSprite(
                    "textures/ui/dynamic_island_weather_" + weather + "_animated")
        self._sync_weather()

    def _sync_weather(self):
        if self.weather_icon is None or self.widgets is None:
            return
        visible = (self.weather is not None and self.widgets.active == "fps"
                   and not self.expanded and not self.compacting)
        self.weather_icon.SetVisible(visible)
        if visible and not self.weather_aligned:
            self.widgets.slot.SetAnchorFrom("left_middle")
            self.widgets.slot.SetAnchorTo("left_middle")
            self.widgets.slot.SetFullPosition("x", {"absoluteValue": 8})
            self.widgets.slot.SetFullPosition("y", {"absoluteValue": 0})
            self.weather_aligned = True
        elif (not visible and self.weather_aligned
              and not self.expanded and not self.compacting):
            self.widgets.slot.SetAnchorFrom("center")
            self.widgets.slot.SetAnchorTo("center")
            self.widgets.slot.SetFullPosition("x", {"absoluteValue": 0})
            self.widgets.slot.SetFullPosition("y", {"absoluteValue": 0})
            self.weather_aligned = False

    def _compact_size(self):
        width, height = self.widgets.slot.GetSize()
        weather_width = 24 if self.weather is not None and self.widgets.active == "fps" else 0
        return [max(90 if weather_width else 66,
                    int(math.ceil(width + 16 + weather_width))),
                max(25, int(math.ceil(height + 10)))]

    def _target_size(self):
        panel = self.target_container if self.target_container_visible else self.target_panel
        width, height = panel.GetSize()
        slot_width, slot_height = self.widgets.slot.GetSize()
        return [max(66, int(math.ceil(max(width, slot_width + 12)))),
                max(25, int(math.ceil(height + slot_height + 7)))]

    def Update(self):
        if self.island is None or self.widgets is None:
            return
        if self.target_visible:
            self._position_target_panel()
            size = self._target_size()
        elif self.expanded:
            content = self.widgets.editor if self.editing_widgets else self.actions
            width, height = content.GetSize()
            size = [max(198, int(math.ceil(width))),
                    max(108, int(math.ceil(height)))]
        else:
            size = self._compact_size()
        self._sync_weather()
        if size != self.island.target:
            self.island.SetSize(size[0], size[1], preset="resize")
        if self.compacting and not self.expanded:
            current = self.GetBaseUIControl(self.island.path).GetSize()
            if all(abs(value - end) < 1.0 for value, end in zip(current, size)):
                self.compacting = False
                if self.weather is None or self.widgets.active != "fps":
                    self.widgets.slot.SetAnchorFrom("center")
                    self.widgets.slot.SetAnchorTo("center")
                    self.widgets.slot.SetFullPosition("x", {"absoluteValue": 0})
                    self.widgets.slot.SetFullPosition("y", {"absoluteValue": 0})
                    self.weather_aligned = False
                self._sync_weather()

    def _content_progress(self):
        if self.content_motion is None:
            return 0.0
        started, start, target, delay, duration = self.content_motion
        fraction = max(0.0, min(1.0, (clock() - started - delay) / duration))
        eased = 1.0 - (1.0 - fraction) ** 3 if target else fraction ** 3
        return start + (target - start) * eased

    def _stop_content_animation(self):
        self.content_generation += 1
        self.actions.RemoveAnimEndCallback("content_offset")
        self.actions.RemoveAnimation("offset")
        for button in self.action_buttons:
            button.RemoveAnimation("size")
        for visual, alpha in self.action_visuals:
            visual.RemoveAnimation("alpha")

    def _finish_content(self, generation):
        if generation != self.content_generation or self.actions is None:
            return
        self.content_ready = (self.expanded and not self.editing_widgets
                              and not self.target_visible)
        self.actions.SetVisible(self.content_ready)
        for button in self.action_buttons:
            button.SetTouchEnable(self.content_ready)
        if self.widgets is not None and not self.expanded:
            self.widgets.slot.SetVisible(True)

    def _settle_content(self):
        self._stop_content_animation()
        target = float(self.expanded)
        self.content_motion = (clock(), target, target, 0.0, 0.18)
        for visual, alpha in self.action_visuals:
            visual.SetAlpha(target * alpha)
        self.actions.SetFullPosition("y", {"absoluteValue": 4.0 * (1.0 - target)})
        for button in self.action_buttons[-1:]:
            button.SetFullSize("x", {"absoluteValue": 76.0 + 8.0 * target})
            button.SetFullSize("y", {"absoluteValue": 22.0 + 2.0 * target})
        self._finish_content(self.content_generation)

    def _animate_content(self):
        start = self._content_progress()
        target = float(self.expanded)
        delay = 0.10 if self.expanded and start == 0.0 else 0.0
        duration = max(1.0 / 120.0,
                       (0.18 if self.expanded else 0.14) * abs(target - start))
        self._stop_content_animation()
        self.content_ready = False
        for button in self.action_buttons:
            button.SetTouchEnable(False)
        tracks = [
            ("alpha_65", "alpha", 0.65 * start, 0.65 * target),
            ("alpha_85", "alpha", 0.85 * start, 0.85 * target),
            ("alpha_100", "alpha", start, target),
            ("offset", "offset", [0, 4.0 * (1.0 - start)],
             [0, 4.0 * (1.0 - target)]),
            ("size", "size", [76.0 + 8.0 * start, 22.0 + 2.0 * start],
             [76.0 + 8.0 * target, 22.0 + 2.0 * target])]
        animations = {"namespace": self.content_namespace}
        for suffix, property_name, begin, end in tracks:
            name = "content_" + suffix
            animations[name] = {
                "anim_type": property_name, "from": begin, "to": end,
                "duration": duration,
                "easing": "out_cubic" if self.expanded else "in_cubic"}
            if delay:
                animations[name + "_delay"] = {
                    "anim_type": property_name, "from": begin, "to": begin,
                    "duration": delay,
                    "next": "@{}.{}".format(self.content_namespace, name)}
        if not clientApi.RegisterUIAnimations(animations, True):
            self._settle_content()
            return
        self.content_animations.update(set(animations) - {"namespace"})
        self.content_motion = (clock(), start, target, delay, duration)
        generation = self.content_generation
        if not self.actions.SetAnimEndCallback(
                "content_offset", lambda: self._finish_content(generation)):
            self._settle_content()
            return
        bindings = [(visual, "alpha", "alpha_" + str(int(alpha * 100)))
                    for visual, alpha in self.action_visuals]
        bindings += [(self.actions, "offset", "offset")]
        bindings += [(button, "size", "size") for button in self.action_buttons[-1:]]
        for control, property_name, suffix in bindings:
            name = "content_" + suffix + ("_delay" if delay else "")
            if not control.SetAnimation(property_name, self.content_namespace, name, True):
                self._settle_content()
                return
        self.actions.SetVisible(True)

    def OnIslandClick(self, args):
        if self.target_visible:
            self.dismissed_target = self.target_key
            if not self.HideTargetInfo():
                return
        if (not self.expanded and self.island is not None
                and self.island.SetSize(198, 108, preset="expand")):
            self.expanded = True
            self.compacting = False
            self.widgets.slot.SetAnchorFrom("top_left")
            self.widgets.slot.SetAnchorTo("top_left")
            self.widgets.slot.SetFullPosition("x", {"absoluteValue": 12})
            self.widgets.slot.SetFullPosition("y", {"absoluteValue": 8})
            self.widgets.slot.SetVisible(True)
            self.weather_aligned = False
            self.dismiss.SetVisible(True)
            self._sync_weather()
            self._animate_content()

    def OnOutsideClick(self, args):
        if self.target_visible:
            self.dismissed_target = self.target_key
            self.HideTargetInfo()
            return
        if (self.island is not None and self.expanded
                and self.island.SetSize(*self._compact_size(), preset="collapse")):
            self.expanded = False
            self.compacting = True
            self.widgets.HideEditor()
            was_editing = self.editing_widgets
            self.editing_widgets = False
            self.dismiss.SetVisible(False)
            self._sync_weather()
            if was_editing:
                self._settle_content()
            else:
                self._animate_content()

    def OnActionButton(self, args):
        if not self.expanded or not self.content_ready or self.island is None:
            return
        name = args["ButtonPath"].rsplit("/", 1)[-1]
        if name == "widget_edit":
            if self.widgets.OpenEditor():
                self.editing_widgets = True
                self.widgets.slot.SetVisible(False)
                self._stop_content_animation()
                self._finish_content(self.content_generation)
            return
        if name not in ("chat", "pause", "perspective", "fold"):
            return
        self.OnOutsideClick(args)
        if name == "chat":
            clientApi.OpenChatGui(True)
        elif name == "pause":
            clientApi.OpenPauseGui(True)
        elif name == "fold":
            clientApi.OpenFoldGui()
        elif name == "perspective":
            view = clientApi.GetEngineCompFactory().CreatePlayerView(
                clientApi.GetLocalPlayerId())
            view.SetPerspective((view.GetPerspective() + 1) % 3)

    def OnWidgetEditorButton(self, args):
        if not self.expanded or not self.editing_widgets:
            return
        name = args["ButtonPath"].rsplit("/", 1)[-1]
        if name in ("previous", "next"):
            self.widgets.Browse(-1 if name == "previous" else 1)
        elif name in ("apply", "clear"):
            success = self.widgets.Apply() if name == "apply" else self.ClearWidget()
            if success:
                self.OnOutsideClick(args)
        elif name == "back":
            self.widgets.HideEditor()
            self.editing_widgets = False
            self.widgets.slot.SetVisible(True)
            self._settle_content()

    def Destroy(self):
        if self.glass is not None:
            self.glass.Destroy()
            self.glass = None
        if self.actions is not None:
            self._stop_content_animation()
        self.ResetFollow()
        for name in list(self.content_animations):
            if clientApi.UnregisterUIAnimation(self.content_namespace, name):
                self.content_animations.remove(name)
        DestroyIslands(self)
        self.island = None
        self.actions = None
        self.action_buttons = []
        self.action_visuals = []
        self.content_motion = None
        self.content_ready = False
        self.widgets = None
        self.target_panel = None
        self.target_container = None
        self.target_container_visible = False
        self.target_container_cells = []
        # Pooled container cells: (cell, icon, count label) and bound slot.
        self.target_container_pool = []
        self.target_container_slots = []
        self.target_container_signature = None
        self.target_visible = False
        self.target_key = None
        self.target_info = None
        self.target_preview = None
        self.target_item_controls = []
        # Pooled item cells, reused across targets instead of recreated.
        self.target_item_pool = []
        self.target_item_slots = []
        self.target_items_signature = None
        self.dismissed_target = None
        self.follow_position = None
        self.follow_time = None
        self.follow_start = None
        self.follow_target = None
        self.target_offset = None
        self.compacting = False
        self.weather_icon = None
        self.weather = None
        self.weather_aligned = False
        self.editing_widgets = False
        if self.dismiss is not None:
            self.RemoveChildControl(self.dismiss)
            self.dismiss = None
        self.expanded = False
