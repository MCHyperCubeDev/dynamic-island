# -*- coding: utf-8 -*-

import mod.client.extraClientApi as clientApi
import math
from ..config import (
    TargetInfoDistance,
    TargetInfoReleaseEvent,
    TargetInfoRefreshSeconds,
    TargetInfoRequestEvent,
)
from .island_spring import clock


def _text(value):
    if isinstance(value, type(b"")):
        return value.decode("utf-8", "replace")
    return value


def _time(seconds):
    seconds = max(0, int(seconds))
    if seconds < 60:
        return u"{}秒".format(seconds)
    if seconds < 3600:
        return u"{}分{}秒".format(seconds // 60, seconds % 60)
    return u"{}时{}分".format(seconds // 3600, (seconds % 3600) // 60)


def _level(level):
    names = (
        u"I", u"II", u"III", u"IV", u"V",
        u"VI", u"VII", u"VIII", u"IX", u"X"
    )
    return names[level - 1] if 1 <= level <= len(names) else str(level)

def _project_head(foot, height, origin, forward, fov, aspect):
    horizontal = math.hypot(forward[0], forward[2])
    if horizontal < 0.001 or aspect <= 0:
        return None
    direction = (foot[0] - origin[0],
                 foot[1] + height + 0.25 - origin[1],
                 foot[2] - origin[2])
    depth = sum(direction[index] * forward[index] for index in range(3))
    if depth <= 0.05:
        return None
    right = (-forward[2] / horizontal, 0, forward[0] / horizontal)
    up = (-forward[0] * forward[1] / horizontal, horizontal,
          -forward[2] * forward[1] / horizontal)
    spread = depth * math.tan(math.radians(max(30.0, min(120.0, fov))) / 2.0)
    x = 0.5 + sum(direction[index] * right[index]
                  for index in range(3)) / (2.0 * spread * aspect)
    y = 0.5 - sum(direction[index] * up[index]
                  for index in range(3)) / (2.0 * spread)
    return (x, y) if -0.1 <= x <= 1.1 and -0.1 <= y <= 1.1 else None


_effect_names = {
    "speed": u"速度", "slowness": u"缓慢", "haste": u"急速",
    "mining_fatigue": u"挖掘疲劳", "strength": u"力量",
    "instant_health": u"瞬间治疗", "instant_damage": u"瞬间伤害",
    "jump_boost": u"跳跃增强", "nausea": u"反胃",
    "regeneration": u"生命恢复", "resistance": u"抗性提升",
    "fire_resistance": u"抗火", "water_breathing": u"水下呼吸",
    "invisibility": u"隐身", "blindness": u"失明",
    "night_vision": u"夜视", "hunger": u"饥饿", "weakness": u"虚弱",
    "poison": u"中毒", "wither": u"凋零",
    "health_boost": u"生命提升", "absorption": u"伤害吸收",
    "saturation": u"饱和", "levitation": u"飘浮",
    "fatal_poison": u"致命中毒", "conduit_power": u"潮涌能量",
    "slow_falling": u"缓降", "bad_omen": u"不祥之兆",
    "village_hero": u"\u6751\u5e86\u82f1\u96c4", "darkness": u"黑暗",
    "wind_charged": u"蓄风", "infested": u"寄生", "oozing": u"渗浆",
    "trial_omen": u"试炼之兆", "weaving": u"盘丝",
    "raid_omen": u"袭击之兆"
}


class TargetInfoWidget(object):

    def __init__(self, hud, client_system=None):
        self.hud = hud
        self.client_system = client_system
        self.factory = clientApi.GetEngineCompFactory()
        self.level_id = clientApi.GetLevelId()
        self.camera = self.factory.CreateCamera(self.level_id)
        self.block_info = self.factory.CreateBlockInfo(self.level_id)
        self.item = self.factory.CreateItem(self.level_id)
        self.game = self.factory.CreateGame(self.level_id)
        self.player_id = clientApi.GetLocalPlayerId()
        self.next_check = 0.0
        self.last_seen = 0.0
        self.request_id = 0
        self.request_key = None
        self.next_request = 0.0
        self.server_info = None
        self.target_key = None
        self.block_identifier = None
        self.block_started = 0.0
        self.block_checked = False
        self.block_container = False
        self.mining_pos = None
        self.mining_started = 0.0
        self.mining_duration = 0.0
        self.mining_last_sync = 0.0
        self.mining_progress = 0.0
        self.mining_progress_at = 0.0
        self.custom_effects = None
        self.quality_system = None
        try:
            self.custom_effects = clientApi.GetSystem(
                "custom_attr", "custom_attrClientSystem")
        except Exception:
            self.custom_effects = None

    def Update(self):
        if self.hud.widgets is None:
            return
        now = clock()
        if (self.hud.target_visible and self.target_key is not None
                and clientApi.GetTopUI() == "hud_screen"):
            if self.target_key[0] == "Entity":
                self._follow_entity(self.target_key[1], now)
            elif self.hud.target_container_visible:
                self._follow_container(self.target_key[1], now)
        if now < self.next_check:
            return
        self.next_check = now + 0.1
        if clientApi.GetTopUI() != "hud_screen":
            self.hud.HideTargetInfo()
            self._clear_target()
            return
        picked = self._pick_target()
        key = self._target_key(picked)
        if key is None:
            if now - self.last_seen >= 0.25:
                self.hud.HideTargetInfo()
                self.hud.dismissed_target = None
                self._clear_target()
            return
        self.last_seen = now
        if self.hud.editing_widgets or (
                self.hud.expanded and not self.hud.target_visible):
            self.hud.dismissed_target = key
            self.block_identifier = None
            return
        if key == self.hud.dismissed_target:
            self.block_identifier = None
            return
        if key != self.target_key:
            self.target_key = key
            self.server_info = None
            if key[0] != "Block":
                self.block_checked = False
            self.request_key = None
            self.next_request = 0.0
        info = self._inspect(picked)
        if info is not None:
            if (key[0] == "Block" and self.block_identifier is not None
                    and info["identifier"] != self.block_identifier):
                self.server_info = None
                self.block_checked = False
                self.block_container = False
                self.next_request = 0.0
            info = self._merge_server(info)
            mining = self._mining_detail()
            if mining:
                info["details"] = u"\n".join(
                    line for line in (info.get("details"), mining) if line)
            if (key != self.request_key or now >= self.next_request):
                self._request_server(key, picked)
            if self._show_info(key, info, now):
                if key[0] == "Entity":
                    self._follow_entity(key[1], now)
                elif info.get("container") is not None:
                    self._follow_container(key[1], now)
        else:
            self.hud.HideTargetInfo()
            self._clear_target()

    def _show_info(self, key, info, now):
        identifier = info.get("identifier") if key[0] == "Block" else None
        if identifier != self.block_identifier:
            self.block_identifier = identifier
            self.block_started = now
            if identifier is None:
                self.block_container = False
        if (identifier is not None and info.get("container") is None
                and not self.block_container
                and (self.block_checked or self.client_system is None)
                and now - self.block_started >= 3.0):
            self.hud.HideTargetInfo()
            return False
        return self.hud.ShowTargetInfo(key, info)

    def _follow_entity(self, entity_id, now):
        if not self.game.IsEntityAlive(entity_id):
            return False
        foot = self.factory.CreatePos(entity_id).GetFootPos()
        box = self.factory.CreateCollisionBox(entity_id).GetSize()
        origin = self.camera.GetPosition()
        forward = self.camera.GetForward()
        screen = self.game.GetScreenSize()
        if (not foot or not box or not origin or not forward or not screen
                or screen[1] <= 0):
            return False
        if sum((foot[index] - origin[index]) ** 2 for index in range(3)) > (
                TargetInfoDistance + 1.0) ** 2:
            return False
        projected = _project_head(
            foot, max(0.1, box[1]), origin, forward,
            self.camera.GetFov(), float(screen[0]) / screen[1])
        if projected is None:
            return False
        self.hud.FollowEntity(projected, now)
        return True

    def _follow_container(self, pos, now):
        origin = self.camera.GetPosition()
        forward = self.camera.GetForward()
        screen = self.game.GetScreenSize()
        if not origin or not forward or not screen or screen[1] <= 0:
            return False
        projected = _project_head(
            (pos[0] + 0.5, pos[1], pos[2] + 0.5), 1.0,
            origin, forward, self.camera.GetFov(),
            float(screen[0]) / screen[1])
        if projected is None:
            return False
        self.hud.FollowEntity(projected, now)
        return True

    def _clear_target(self):
        previous_key = self.target_key
        self.request_id += 1
        self.target_key = None
        self.request_key = None
        self.next_request = 0.0
        self.server_info = None
        self.block_identifier = None
        self.block_checked = False
        self.block_container = False
        if previous_key is not None:
            try:
                if self.client_system is not None:
                    self.client_system.NotifyToServer(
                        TargetInfoReleaseEvent, {
                            "request_id": self.request_id
                        })
            except Exception:
                pass

    def StartMining(self, args):
        position = args.get("pos")
        block_name = args.get("blockName")
        if not position or not block_name:
            return
        aux_value = args.get("auxValue")
        if aux_value not in (None, 0, "0"):
            block_name = "{}:{}".format(block_name, aux_value)
        self.mining_pos = tuple(position)
        self.mining_started = clock()
        self.mining_last_sync = self.mining_started
        self.mining_duration = self._mining_duration(block_name)
        self.mining_progress = 0.0
        self.mining_progress_at = self.mining_started

    def StopMining(self, args=None):
        position = (args or {}).get("pos")
        if position is None or tuple(position) == self.mining_pos:
            self.mining_pos = None
            self.mining_started = 0.0
            self.mining_duration = 0.0
            self.mining_last_sync = 0.0
            self.mining_progress = 0.0
            self.mining_progress_at = 0.0

    def FinishMining(self, args):
        self.StopMining(args)

    def _mining_duration(self, block_name):
        try:
            duration = max(0.0, float(
                self.factory.CreatePlayer(
                    self.player_id).GetPlayerDestroyTotalTime(
                        block_name) or 0.0))
        except Exception:
            return 0.0
        airborne = False
        rider = False
        try:
            airborne = not self.factory.CreateAttr(
                self.player_id).isEntityOnGround()
            rider = self.factory.CreateGame(
                self.level_id).GetRiderId(self.player_id) is not None
        except Exception:
            pass
        if airborne or rider:
            duration *= 5.0
        underwater = False
        try:
            underwater = bool(
                self.factory.CreatePlayer(self.player_id).isInWater())
        except Exception:
            pass
        if underwater and not self._has_water_affinity():
            duration *= 5.0
        return duration

    def _has_water_affinity(self):
        items = []
        try:
            held = self.factory.CreateItem(
                self.player_id).GetCarriedItem(True) or {}
            items.append(held)
        except Exception:
            pass
        try:
            enum = clientApi.GetMinecraftEnum()
            helmet = self.factory.CreateItem(self.player_id).GetEntityItem(
                enum.ItemPosType.ARMOR, enum.ArmorSlotType.HEAD, True)
            if isinstance(helmet, dict) and helmet:
                items.append(helmet)
        except Exception:
            pass
        enchantment = getattr(
            clientApi.GetMinecraftEnum().EnchantType,
            "WaterAffinity", "water_affinity")
        for item in items:
            if not isinstance(item, dict):
                continue
            for entry in item.get("enchantData") or []:
                if isinstance(entry, (list, tuple)) and entry:
                    if entry[0] == enchantment:
                        return True
                elif isinstance(entry, dict):
                    if entry.get("id") == enchantment:
                        return True
        return False

    def _mining_detail(self):
        if self.mining_pos is None or self.mining_duration <= 0:
            return u""
        now = clock()
        elapsed = max(0.0, now - self.mining_progress_at)
        self.mining_progress = min(
            1.0, self.mining_progress + elapsed / self.mining_duration)
        self.mining_progress_at = now
        if now - self.mining_last_sync >= 0.25:
            try:
                identifier = self.block_info.GetBlock(self.mining_pos)
                if identifier and identifier[0]:
                    block_name = identifier[0]
                    if identifier[1]:
                        block_name += ":" + str(identifier[1])
                    self.mining_duration = self._mining_duration(block_name)
            except Exception:
                pass
            self.mining_last_sync = now
        if self.mining_progress >= 1.0:
            return u"挖掘进度: 即将完成"
        remaining = (1.0 - self.mining_progress) * self.mining_duration
        return u"挖掘进度: {:.0f}% · 预计 {:.1f}秒后完成".format(
            self.mining_progress * 100.0, remaining)

    def _request_server(self, key, picked):
        self.request_id += 1
        if key != self.request_key:
            self.request_key = key
        self.next_request = clock() + TargetInfoRefreshSeconds
        data = {}
        data["request_id"] = self.request_id
        data["kind"] = key[0]
        if key[0] == "Block":
            data["pos"] = list(key[1])
        else:
            data["entity_id"] = key[1]
        try:
            if self.client_system is not None:
                self.client_system.NotifyToServer(TargetInfoRequestEvent, data)
        except Exception:
            pass

    def OnServerInfo(self, args):
        if args.get("request_id") != self.request_id:
            return
        if args.get("schema") != 1:
            return
        status = args.get("status")
        if status == "throttled":
            return
        if status != "ok":
            self.server_info = None
            self.block_checked = True
            picked = self._pick_target()
            key = self._target_key(picked)
            if key == self.request_key:
                base = self._inspect(picked)
                if base is not None:
                    self._show_info(key, self._merge_server(base), clock())
            return
        kind = args.get("kind")
        key = self.request_key
        if not key or kind != key[0]:
            return
        if kind == "Block":
            pos = args.get("pos")
            if not pos or tuple(pos) != tuple(key[1]):
                return
        elif args.get("entity_id") != key[1]:
            return
        picked = self._pick_target()
        base = self._inspect(picked) if self._target_key(picked) == key else None
        if base is not None:
            if (kind == "Block" and args.get("identifier") not in (
                    None, base["identifier"])):
                return
            self.server_info = dict(args)
            self.block_checked = True
            if kind == "Block":
                self.block_container = args.get("container") is not None
            self._show_info(key, self._merge_server(base), clock())

    def _pick_target(self):
        picked = self.camera.PickFacing() or {}
        if picked.get("type") == "Entity":
            return picked
        origin = self.camera.GetPosition()
        forward = self.camera.GetForward()
        if not origin or not forward:
            return picked
        try:
            entities = self.game.GetEntitiesAroundByType(
                self.player_id, int(TargetInfoDistance),
                clientApi.GetMinecraftEnum().EntityType.ItemEntity)
        except Exception:
            return picked
        if not isinstance(entities, (list, tuple)):
            return picked
        hit = tuple(picked.get("hitPos" + axis) for axis in ("X", "Y", "Z"))
        block_distance = (
            math.sqrt(sum((hit[index] - origin[index]) ** 2
                          for index in range(3)))
            if None not in hit else TargetInfoDistance)
        if picked.get("type") == "Block":
            pos = tuple(picked.get(axis) for axis in ("x", "y", "z"))
            if None not in pos:
                block = self.block_info.GetBlock(pos)
                if block and block[0] in (
                        "minecraft:fern", "minecraft:short_grass",
                        "minecraft:tall_grass", "minecraft:grass",
                        "minecraft:dead_bush"):
                    block_distance = TargetInfoDistance
        closest = (float("inf"), None, None)
        for entity_id in entities:
            foot = self.factory.CreatePos(entity_id).GetFootPos()
            if not foot:
                continue
            delta = [foot[index] - origin[index] for index in range(3)]
            depth = sum(delta[index] * forward[index] for index in range(3))
            if depth <= 0 or depth > min(
                    TargetInfoDistance, block_distance + 0.35):
                continue
            offset = sum(
                (delta[index] - depth * forward[index]) ** 2
                for index in range(3))
            if offset > 0.35 ** 2:
                continue
            if depth < closest[0]:
                closest = (depth, entity_id, foot)
        if closest[1] is None:
            return picked
        return dict({"type": "Entity", "entityId": closest[1]},
                    **dict(zip(("hitPosX", "hitPosY", "hitPosZ"),
                               closest[2])))

    def _target_key(self, picked):
        kind = picked.get("type")
        if kind not in ("Block", "Entity"):
            return None
        hit = tuple(picked.get("hitPos" + axis) for axis in ("X", "Y", "Z"))
        if None in hit:
            return None
        position = self.camera.GetPosition()
        anchor = self.camera.GetCameraAnchor()
        if sum((hit[index] - position[index] - anchor[index]) ** 2
               for index in range(3)) > TargetInfoDistance ** 2:
            return None
        if kind == "Block":
            pos = (picked.get("x"), picked.get("y"), picked.get("z"))
            return ("Block", pos) if None not in pos else None
        entity_id = picked.get("entityId")
        if not entity_id or entity_id == self.player_id:
            return None
        return ("Entity", entity_id)

    def _inspect(self, picked):
        if picked["type"] == "Block":
            pos = (picked["x"], picked["y"], picked["z"])
            block = self.block_info.GetBlock(pos)
            if not block or not block[0] or block[0] == "minecraft:air":
                return None
            identifier, aux_value = block
            name = self.item.GetItemHoverName(identifier, aux_value, None) or identifier
            return {
                "name": _text(name), "kind": u"方块",
                "identifier": _text(identifier),
                "details": u"坐标 {} {} {}\n附加值 {}".format(
                    pos[0], pos[1], pos[2], aux_value),
                "preview": {"type": "item", "name": identifier,
                            "aux": aux_value}}
        entity_id = picked["entityId"]
        if not self.game.IsEntityAlive(entity_id):
            return None
        identifier = self.factory.CreateEngineType(entity_id).GetEngineTypeStr()
        if not identifier:
            return None
        name = self.factory.CreateName(entity_id).GetName()
        if not name:
            short_name = identifier.split(":", 1)[-1] if identifier.startswith(
                "minecraft:") else identifier
            lang_key = "entity.{}.name".format(short_name)
            name = self.game.GetChinese(lang_key)
            if not name or name == lang_key:
                name = identifier
        health_data = None
        armor_data = None
        if identifier not in (
                "minecraft:item", "minecraft:armor_stand",
                "minecraft:painting", "minecraft:item_frame",
                "minecraft:glow_item_frame"):
            component = self.factory.CreateAttr(entity_id)
            enum = clientApi.GetMinecraftEnum().AttrType
            health = component.GetAttrValue(enum.HEALTH)
            maximum = component.GetAttrMaxValue(enum.HEALTH)
            armor = component.GetAttrValue(enum.ARMOR)
            if health is not None and maximum is not None and health >= 0 and maximum > 0:
                health_data = {"current": health, "maximum": maximum}
            if armor is not None and armor >= 0:
                armor_data = armor
        return {"name": _text(name), "kind": u"物品" if identifier == "minecraft:item" else u"实体",
                "identifier": _text(identifier),
                "details": u"",
                "health": health_data,
                "armor": armor_data,
                "preview": None if identifier == "minecraft:item" else {
                    "type": "entity", "entity_id": entity_id}}

    def _merge_server(self, info):
        result = dict(info)
        server = self.server_info or {}
        entity_id = (info.get("preview") or {}).get("entity_id")
        items = server.get("items") or []
        if server.get("kind") == "Block":
            item = server.get("item")
            if item:
                self._merge_item_preview(result, item)
        elif info.get("identifier") == "minecraft:item":
            dropped = server.get("dropped_item") or (items[0] if items else None)
            if dropped:
                self._merge_item_preview(result, dropped)
                result["identifier"] = _text(dropped["newItemName"])
            items = []
        lines = []
        if result.get("details"):
            lines.append(result["details"])
        lines.extend(server.get("lines") or [])
        if result.get("hover_details"):
            lines.append(result["hover_details"])
        sections = server.get("sections") or []
        item_count = int(server.get("item_count") or len(items))
        item_groups = int(server.get("item_groups") or len(items))
        if items:
            summary = u"物品: 共{}件".format(item_count)
            if item_groups:
                summary += u" · {}组".format(item_groups)
            if item_groups > len(items):
                summary += u"（显示前{}组）".format(len(items))
            lines.append(summary)
        trades = server.get("trades") or []
        for trade in trades[:10]:
            lines.append(u"交易: {}".format(trade.get("text", u"")))
        if result.get("kind") == u"实体" and entity_id:
            effects = self._effects(entity_id)
            if effects:
                lines.append(u"效果:\n" + u"\n".join(effects))
        tools = server.get("tools") or []
        required = int(server.get("required_level") or 0)
        held_suitable = server.get("held_suitable")
        if tools or required > 0 or held_suitable is False:
            tool_text = u" / ".join(
                item.get("display") or item.get("newItemName")
                for item in tools) or u"未知"
            suitability = (
                u"未检测" if held_suitable is None else
                u"适合" if held_suitable else u"不适合")
            levels = (u"木", u"石", u"铁", u"钻石", u"下界合金")
            level_name = levels[required] if 0 <= required < len(levels) else (
                str(required))
            lines.append(u"推荐工具: {} · 最低{}级 · 手持{}".format(
                tool_text, level_name, suitability))
        result["details"] = u"\n".join(line for line in lines if line)
        result["items"] = items
        if server.get("kind") == "Block":
            result["container"] = server.get("container")
        result["sections"] = sections
        result["trades"] = trades
        result["tools"] = tools
        if server:
            result["server"] = server
        return result

    def _merge_item_preview(self, result, item):
        if item.get("display"):
            result["name"] = _text(item["display"])
        result["preview"] = {
            "type": "item",
            "name": item.get("newItemName"),
            "aux": item.get("newAuxValue", 0),
            "user_data": item.get("userData"),
            "enchanted": bool(item.get("enchanted"))
        }
        quality = self._quality_info(item)
        if quality:
            result["quality"] = quality
        hover = self._item_hover(item)
        if hover:
            hover_lines = hover.split("\n")
            if len(hover_lines) > 1:
                result["hover_details"] = u"\n".join(hover_lines[1:])

    def _effects(self, entity_id):
        effects = []
        try:
            effects.extend(
                self._effect_entries(
                    self.factory.CreateEffect(entity_id).GetAllEffects()))
        except Exception:
            pass
        if self.custom_effects is None:
            try:
                self.custom_effects = clientApi.GetSystem(
                    "custom_attr", "custom_attrClientSystem")
            except Exception:
                self.custom_effects = None
        if self.custom_effects is not None:
            try:
                effects.extend(
                    self._effect_entries(
                        self.custom_effects.GetAllCustomEffects(entity_id)))
            except Exception:
                pass
        result = []
        for effect in effects:
            name = _text(effect.get("effectName", u"未知效果"))
            if name in _effect_names:
                name = _effect_names[name]
            else:
                try:
                    translated = _text(self.game.GetChinese(name))
                    if (isinstance(translated, (str, type(u""))) and
                            translated and translated != name):
                        name = translated
                except Exception:
                    pass
            try:
                duration = max(0, int(math.ceil(float(
                    effect.get("duration_f", effect.get("duration", 0))))))
                level = max(1, int(effect.get("amplifier", 0)) + 1)
                result.append(u"{} {} {}".format(
                    name, _level(level), _time(duration)))
            except (TypeError, ValueError):
                continue
        return result

    @staticmethod
    def _effect_entries(value):
        if isinstance(value, dict):
            wrapped = value.get("__value__")
            if isinstance(wrapped, (list, tuple)):
                value = wrapped
            else:
                return [value]
        if not isinstance(value, (list, tuple)):
            return []
        return [effect for effect in value if isinstance(effect, dict)]

    def _quality_info(self, item):
        system = self.quality_system
        if system is None:
            try:
                system = clientApi.GetSystem(
                    "ppTooltipScripts", "ppTooltipScriptsClientSystem")
                self.quality_system = system
            except Exception:
                system = None
        if system is not None:
            try:
                quality_id = system.GetItemQualityByItemDict(item)
                quality_data = system.GetItemQualityClass().GetQualityData(
                    quality_id)
                name = _text(getattr(quality_data, "qualityName", u""))
                colors = getattr(quality_data, "qualityColors", None) or []
                color = None
                if colors and isinstance(colors[0], (list, tuple)):
                    first = colors[0]
                    if len(first) >= 3:
                        color = [float(first[index]) for index in range(
                            0, min(4, len(first)))]
                        if len(color) == 3:
                            color.append(1.0)
                        if max(color[:3]) > 1.0:
                            color = [min(1.0, max(0.0, value / 255.0))
                                     for value in color[:3]] + [1.0]
                if name:
                    return {"name": name, "color": color}
            except Exception:
                pass
        user_data = item.get("userData")
        source = dict(item)
        if isinstance(user_data, dict):
            source.update(user_data)
        value = source.get("quality", source.get("rarity"))
        if value in (None, ""):
            return None
        if isinstance(value, dict):
            name = _text(value.get("name") or value.get("qualityName"))
            color = value.get("color") or value.get("qualityColors")
            if name:
                return {"name": name, "color": color}
        names = (u"普通", u"罕见", u"稀有", u"史诗", u"传说", u"神话")
        colors = (
            (0.57, 0.57, 0.57, 1.0), (0.52, 0.80, 0.84, 1.0),
            (1.0, 0.94, 0.25, 1.0), (1.0, 0.32, 0.80, 1.0),
            (1.0, 0.07, 0.09, 1.0), (1.0, 1.0, 1.0, 1.0)
        )
        if value in names:
            index = names.index(value)
        else:
            try:
                index = int(value)
            except (TypeError, ValueError):
                return None
        return {
            "name": names[min(len(names) - 1, max(0, index))],
            "color": list(colors[min(len(colors) - 1, max(0, index))])
        }

    def _item_label(self, item, compact=True):
        if not item:
            return u"空气"
        name = item.get("display")
        if not name:
            name = self.item.GetItemHoverName(
                item.get("newItemName"), item.get("newAuxValue", 0),
                item.get("userData")) or item.get("newItemName")
        count = item.get("count", 1)
        return u"{}×{}".format(name, count) if compact else (
            name if count <= 1 else u"{}×{}".format(name, count))

    def _item_hover(self, item):
        try:
            return self.item.GetItemFormattedHoverText(
                item.get("newItemName"), item.get("newAuxValue", 0),
                False, item.get("userData"))
        except Exception:
            return None
