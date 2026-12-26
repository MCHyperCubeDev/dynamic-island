# -*- coding: utf-8 -*-

import ast
import json
import math
import time

import mod.server.extraServerApi as serverApi


MAX_DISTANCE = 15.0
MAX_TRADES = 10
MAX_CONTAINER_ITEMS = 54


def _value(value, default=None):
    if isinstance(value, dict) and "__value__" in value:
        return value.get("__value__", default)
    return default if value is None else value


def _number(value, default=0):
    value = _value(value, default)
    if isinstance(value, (list, tuple)):
        value = value[0] if value else default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _integer(value, default=0):
    try:
        return int(round(_number(value, default)))
    except (TypeError, ValueError):
        return default


def _bool(value):
    return bool(_integer(value, 0))


def _seconds(value):
    seconds = max(0, int(math.ceil(value)))
    if seconds < 60:
        return u"{}秒".format(seconds)
    if seconds < 3600:
        return u"{}分{}秒".format(seconds / 60, seconds % 60)
    return u"{}时{}分".format(seconds / 3600, (seconds % 3600) / 60)


def _percent(value, maximum):
    if not maximum:
        return u"0%"
    return u"{:.0f}%".format(max(0.0, min(100.0, value * 100.0 / maximum)))


def _as_list(value):
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, dict):
        wrapped = value.get("__value__")
        if isinstance(wrapped, (list, tuple)):
            return list(wrapped)
    return []


def _item_values(value):
    value = _container_value(value)
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, dict):
        return [value]
    return []


def _as_dict(value):
    if isinstance(value, dict):
        wrapped = value.get("__value__")
        if isinstance(wrapped, dict):
            return wrapped
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            try:
                parsed = ast.literal_eval(value)
            except (ValueError, SyntaxError):
                parsed = None
        if isinstance(parsed, dict):
            return parsed
    return {}


def _container_value(value):
    if isinstance(value, dict) and "__value__" in value:
        value = value.get("__value__")
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            try:
                return ast.literal_eval(value)
            except (ValueError, SyntaxError):
                return value
    return value


def _item_from_nbt(item_data):
    if isinstance(item_data, dict) and "__value__" in item_data:
        wrapped = item_data.get("__value__")
        if isinstance(wrapped, dict):
            item_data = wrapped
        elif isinstance(wrapped, str):
            item_data = _as_dict(wrapped)
    if not isinstance(item_data, dict):
        return None
    name = _value(item_data.get("Name"), "")
    if not name or name == "minecraft:air":
        return None
    aux_value = 0
    block_data = item_data.get("Block")
    if isinstance(block_data, dict) and "val" in block_data:
        aux_value = _integer(block_data.get("val"), 0)
    elif "Damage" in item_data:
        aux_value = _integer(item_data.get("Damage"), 0)
    result = {
        "newItemName": name,
        "newAuxValue": aux_value,
        "count": max(1, _integer(item_data.get("Count"), 1))
    }
    if isinstance(item_data.get("tag"), dict):
        result["userData"] = item_data["tag"]
    if "leftTime" in item_data:
        result["leftTime"] = item_data["leftTime"]
    return result


def _item_from_dict(item_data):
    item_data = _container_value(item_data)
    if not isinstance(item_data, dict):
        return None
    if "item" in item_data:
        result = {
            "newItemName": _value(item_data.get("item"), ""),
            "newAuxValue": _integer(item_data.get("data"), 0),
            "count": max(1, _integer(item_data.get("count"), 1))
        }
        if item_data.get("tag") is not None:
            result["userData"] = item_data.get("tag")
        return _item_from_dict(result)
    if "newItemName" in item_data:
        name = _value(item_data.get("newItemName"))
        if not isinstance(name, str) or not name or name == "minecraft:air":
            return None
        aux_value = _integer(item_data.get("newAuxValue"), 0)
        count = _integer(item_data.get("count"), 1)
        result = {
            "newItemName": name,
            "newAuxValue": aux_value,
            "count": max(1, count)
        }
        if item_data.get("userData") is not None:
            result["userData"] = _container_value(item_data["userData"])
        if "leftTime" in item_data:
            result["leftTime"] = item_data["leftTime"]
        for key in (
                "display", "enchanted", "itemType", "itemTierLevel",
                "quality", "rarity", "enchantData", "modEnchantData",
                "Enchantments", "ench"):
            if key in item_data:
                result[key] = item_data[key]
        return result
    return _item_from_nbt(item_data)


def _items_from_value(value):
    value = _container_value(value)
    if isinstance(value, (list, tuple)):
        result = []
        for item in value:
            result.extend(_items_from_value(item))
        return result
    if not isinstance(value, dict):
        return []
    slots = _as_dict(value.get("slots"))
    if slots:
        result = []
        for key in sorted(
                slots, key=lambda item: (
                    _integer(item, 0), str(item))):
            result.extend(_items_from_value(slots[key]))
        return result
    item = _item_from_dict(value)
    if item:
        return [item]
    result = []
    for nested in value.values():
        result.extend(_items_from_value(nested))
    return result


def _merge_items(items, limit=MAX_CONTAINER_ITEMS):
    result = []
    indexes = {}
    for item in items:
        item = _item_from_dict(item)
        if not item:
            continue
        key = (
            item["newItemName"],
            item.get("newAuxValue", 0),
            repr(item.get("userData"))
        )
        if key in indexes:
            result[indexes[key]]["count"] += item.get("count", 1)
        else:
            indexes[key] = len(result)
            result.append(item)
    return result if limit is None else result[:limit]


def _nbt_items(values):
    result = []
    for value in _item_values(values):
        item = _item_from_nbt(value)
        if item:
            result.append(item)
    return result


def _item_total(items):
    return sum(
        max(1, _integer(item.get("count"), 1))
        for item in items
        if item and item.get("newItemName"))


_color_names = (
    u"白", u"橙", u"品红", u"淡蓝", u"黄", u"黄绿", u"粉红", u"灰",
    u"淡灰", u"青", u"紫", u"蓝", u"棕", u"绿", u"红", u"黑"
)
_cat_names = (
    u"白猫", u"西服猫", u"红虎斑猫", u"暹罗猫", u"英国短毛猫", u"花猫",
    u"波斯猫", u"布偶猫", u"虎斑猫", u"黑猫", u"Jellie"
)
_horse_colors = (
    u"白色", u"奶油色", u"栗色", u"褐色", u"黑色", u"灰色", u"深褐色"
)
_horse_styles = (u"纯色", u"白脚", u"白条纹", u"白斑点", u"黑斑点")
_wolf_names = (
    u"苍狼", u"灰狼", u"黑狼", u"栗色狼", u"赭红狼",
    u"雪狼", u"斑点狼", u"条纹狼", u"森林狼"
)
_frog_names = (u"橙色", u"绿色", u"白色")
_fox_names = (u"普通", u"雪狐")
_axolotl_names = (u"粉红色", u"青色", u"金色", u"棕色", u"蓝色")
_parrot_names = (u"红色", u"蓝色", u"绿色", u"黄色", u"灰色")
_llama_names = (u"奶油色", u"白色", u"褐色", u"灰色")
_panda_names = (u"普通", u"懒惰", u"忧郁", u"顽皮", u"棕色", u"体弱", u"好斗")
_rabbit_names = (u"褐色", u"白色", u"黑色", u"黑白斑点", u"黄色", u"棕白色")
_fish_shapes = (u"飞翼", u"条纹", u"闪鳞", u"方身", u"背蒂", u"陶鱼")
_fish_patterns = (u"石首", u"日纹", u"窥伺", u"速跃", u"咸水", u"多斑")
_villager_levels = (u"新手", u"学徒", u"老手", u"专家", u"大师")
_villager_jobs = {
    "armorer": u"盔甲匠", "butcher": u"屠夫", "cartographer": u"制图师",
    "cleric": u"牧师", "farmer": u"农民", "fisherman": u"渔夫",
    "fletcher": u"制箭师", "leatherworker": u"皮匠", "librarian": u"图书管理员",
    "mason": u"石匠", "nitwit": u"傻子", "shepherd": u"牧羊人",
    "toolsmith": u"工具匠", "weaponsmith": u"武器匠"
}
_potion_names = {
    0: u"水瓶", 1: u"平凡药水", 4: u"粗制药水",
    5: u"夜视", 7: u"隐身", 9: u"跳跃", 12: u"抗火",
    14: u"迅捷", 17: u"迟缓", 19: u"水肺", 21: u"治疗",
    23: u"伤害", 25: u"剧毒", 28: u"再生", 31: u"力量",
    34: u"虚弱", 37: u"神龟", 40: u"缓降"
}
_beacon_effects = {
    1: u"速度", 3: u"急速", 5: u"力量", 8: u"跳跃增强",
    10: u"生命恢复", 11: u"抗性提升"
}
_copper_golem_oxidation = {
    0: u"未氧化", 1: u"斑驳", 2: u"锈蚀", 3: u"氧化",
    "unaffected": u"未氧化", "unoxidized": u"未氧化",
    "exposed": u"斑驳", "weathered": u"锈蚀", "oxidized": u"氧化"
}
_tool_level_names = (u"木", u"石", u"铁", u"钻石", u"下界合金")
_barrel_liquid_names = {
    0: u"水", 1: u"熔岩", 2: u"葡萄汁", 3: u"甜浆果汁",
    4: u"发光浆果汁", 5: u"冰葡萄汁", 6: u"黄金葡萄汁",
    7: u"青提葡萄汁"
}
_barrel_quality_names = {
    0: u"发酵中", 1: u"难以下咽", 2: u"劣质", 3: u"普通",
    4: u"优质", 5: u"精酿", 6: u"典藏"
}
_barrel_output_names = {
    "beer": u"啤酒", "wine": u"葡萄酒", "champagne": u"香槟",
    "vodka": u"伏特加", "brandy": u"白兰地", "carignan": u"佳丽私酿",
    "sakura_wine": u"樱花葡萄酒", "plum_wine": u"梅酒",
    "whiskey": u"威士忌", "ice_wine": u"冰葡萄酒",
    "polaris_sweet_white": u"北极星甜白", "mother_snow": u"雪婆婆",
    "sherry": u"雪莉", "miners_star": u"矿工之星",
    "honey_wine": u"蜂蜜葡萄酒", "madame_shexiang": u"奢香夫人",
    "sunset_glow": u"落日余晖",
    "riesling_dry_white": u"雷司令干白",
    "sauvignon_blanc_dry_white": u"长相思干白",
    "sweet_berry_wine": u"甜浆果酒", "red_queen": u"红皇后",
    "luminous_bride": u"夜光新娘", "glowflower_brew": u"萤花酿",
    "rum": u"朗姆酒", "vinegar": u"醋", "molotov": u"燃烧瓶",
    "unknown": u"未知"
}
_barrel_brew_minutes = {0: 2, 1: 3, 2: 5, 3: 8, 4: 13, 5: 21}


def _at(values, index, default):
    try:
        return values[index]
    except (IndexError, KeyError, TypeError):
        return default


def _selected(values, index, default):
    return _at(values, index, default) if 0 <= index < len(values) else default


def _canonical_id(value):
    value = _value(value)
    if isinstance(value, (list, tuple)) and value:
        value = value[0]
    try:
        return int(value)
    except (TypeError, ValueError):
        return str(value)


class TargetInfoProbe(object):

    def __init__(self, level_id=None, factory=None):
        self.level_id = level_id
        if self.level_id is None:
            get_level_id = getattr(serverApi, "GetLevelId", None)
            self.level_id = get_level_id() if get_level_id else None
        get_factory = getattr(serverApi, "GetEngineCompFactory", None)
        self.factory = factory or (get_factory() if get_factory else None)
        self.block_info = (
            self.factory.CreateBlockInfo(self.level_id) if self.factory else None)
        self.block_state = (
            self.factory.CreateBlockState(self.level_id) if self.factory else None)
        self.item = (
            self.factory.CreateItem(self.level_id) if self.factory else None)
        self.game = (
            self.factory.CreateGame(self.level_id) if self.factory else None)
        self.last_request = {}
        self.player_names = {}
        self.tool_cache = {}

    def Inspect(self, player_id, request):
        if not isinstance(request, dict):
            return {
                "status": "invalid",
                "request_id": 0,
                "schema": 1
            }
        request_id = request.get("request_id", 0)
        kind = request.get("kind")
        if self.factory is None:
            return {
                "status": "error",
                "error": "server component factory unavailable",
                "request_id": request_id,
                "schema": 1
            }
        now = time.time()
        if now - self.last_request.get(player_id, 0.0) < 0.08:
            return {
                "status": "throttled",
                "request_id": request_id,
                "schema": 1
            }
        self.last_request[player_id] = now
        self._remember_online_players()
        try:
            if kind == "Block":
                result = self._inspect_block(player_id, request)
            elif kind == "Entity":
                result = self._inspect_entity(player_id, request)
            else:
                result = {"status": "invalid"}
        except Exception as error:
            result = {"status": "error", "error": str(error)}
        result["request_id"] = request_id
        result["schema"] = 1
        return result

    def Release(self, player_id):
        self.last_request.pop(player_id, None)

    def _player_position_and_dimension(self, player_id):
        position = self.factory.CreatePos(player_id).GetPos()
        dimension = self.factory.CreateDimension(player_id).GetEntityDimensionId()
        return position, dimension

    def _near(self, origin, target):
        return math.sqrt(sum((origin[i] - target[i]) ** 2 for i in range(3))) <= MAX_DISTANCE + 1.0

    def _item_label(self, item_dict):
        if not item_dict:
            return u"空气"
        name = item_dict.get("newItemName", "")
        basic = self.item.GetItemBasicInfo(
            name, item_dict.get("newAuxValue", 0)) or {}
        label = basic.get("itemName") or name
        count = item_dict.get("count", 1)
        return label if count <= 1 else u"{} ×{}".format(label, count)

    def _decorate_item(self, item):
        item = _item_from_dict(item)
        if not item:
            return None
        basic = self.item.GetItemBasicInfo(
            item["newItemName"], item.get("newAuxValue", 0)) or {}
        item["display"] = basic.get("itemName") or item["newItemName"]
        user_data = _as_dict(item.get("userData"))
        enchant_keys = (
            "enchantData", "modEnchantData", "Enchantments", "ench")
        item["enchanted"] = any(
            _container_value(item.get(key)) or
            _container_value(user_data.get(key))
            for key in enchant_keys)
        item["itemType"] = basic.get("itemType", "")
        item["itemTierLevel"] = basic.get("itemTierLevel", 0)
        return item

    def _decorate_items(self, items, sections=None):
        decorated = []
        for item in items:
            item = self._decorate_item(item)
            if item:
                decorated.append(item)
        for section in sections or []:
            section["items"] = [
                item for item in (
                    self._decorate_item(value)
                    for value in section.get("items") or [])
                if item]
        return decorated

    def _remember_online_players(self):
        get_players = getattr(serverApi, "GetPlayerList", None)
        if not callable(get_players):
            return
        try:
            players = get_players() or []
        except Exception:
            return
        for player_id in players:
            player_key = _canonical_id(player_id)
            if player_key in self.player_names:
                continue
            try:
                self.player_names[player_key] = (
                    self.factory.CreateName(player_id).GetName())
            except Exception:
                pass

    def _owner_name(self, owner_id):
        owner_key = _canonical_id(owner_id)
        owner_name = self.player_names.get(owner_key)
        if owner_name:
            return owner_name
        self._remember_online_players()
        owner_name = self.player_names.get(owner_key)
        if owner_name:
            return owner_name
        owner_id = str(owner_key)
        try:
            owner_name = self.factory.CreateName(owner_id).GetName()
        except Exception:
            owner_name = None
        if owner_name:
            self.player_names[owner_key] = owner_name
        return owner_name

    def _inspect_block(self, player_id, request):
        position = request.get("pos")
        if not isinstance(position, (list, tuple)) or len(position) != 3:
            return {"status": "invalid"}
        pos = tuple(_integer(value) for value in position)
        player_position, player_dimension = self._player_position_and_dimension(player_id)
        if not self._near(player_position, pos):
            return {"status": "denied"}
        block = self.block_info.GetBlockNew(pos, player_dimension)
        if not block or not block.get("name"):
            return {"status": "not_found"}
        identifier = block["name"]
        aux_value = _integer(block.get("aux"), 0)
        item_identifier, item_aux = self._display_block_item(
            identifier, aux_value)
        item_data = self.item.GetItemInfoByBlockName(
            item_identifier, item_aux, item_identifier.startswith("minecraft:"))
        item_data = _item_from_dict(item_data)
        if not item_data:
            item_data = {
                "newItemName": item_identifier,
                "newAuxValue": item_aux,
                "count": 1
            }
        item_data = self._decorate_item(item_data)
        states = self.block_state.GetBlockStates(pos, player_dimension) or {}
        if states.get("upper_block_bit") and states.get("open_bit"):
            states = self.block_state.GetBlockStates(
                (pos[0], pos[1] - 1, pos[2]), player_dimension) or states
        entity_pos = pos
        entity_identifier = identifier
        if identifier == (
                "kaleidoscope_tavern:kaleidoscope_tavern_side_barrel"):
            entity_pos, entity_identifier = self._redirect_kaleidoscope_barrel(
                pos, states)
        block_entity = self.block_info.GetBlockEntityData(
            player_dimension, entity_pos
        ) if self._may_have_block_entity(entity_identifier) else None
        entity_pos, block_entity = self._follow_source_block(
            player_dimension, entity_pos, block_entity)
        lines, items, sections = self._block_details(
            player_id, player_dimension, entity_pos, entity_identifier,
            states, block_entity)
        container = self._container_slots(
            player_id, player_dimension, entity_pos, identifier, block_entity)
        items = self._decorate_items(items, sections)
        all_merged_items = _merge_items(items, None)
        merged_items = all_merged_items[:MAX_CONTAINER_ITEMS]
        tools, required_level, held_suitable = self._block_tools(
            player_id, identifier)
        return {
            "status": "ok",
            "kind": "Block",
            "identifier": identifier,
            "pos": list(pos),
            "aux": aux_value,
            "item": item_data,
            "lines": lines,
            "items": merged_items,
            "item_count": _item_total(items),
            "item_groups": len(all_merged_items),
            "sections": sections,
            "container": container,
            "tools": tools,
            "required_level": required_level,
            "held_suitable": held_suitable,
            "destroy_time": self._destroy_time(identifier)
        }

    def _container_slots(self, player_id, dimension, pos, identifier, block_data):
        if not isinstance(block_data, dict):
            return None
        block_type = identifier.split(":", 1)[-1]
        if "shulker_box" in block_type or "chest" in block_type or block_type == "barrel":
            capacity = 27
        elif block_type in ("dropper", "dispenser"):
            capacity = 9
        elif block_type == "hopper":
            capacity = 5
        elif block_type in ("furnace", "lit_furnace", "blast_furnace",
                            "smoker", "brewing_stand"):
            capacity = 5 if block_type == "brewing_stand" else 3
        else:
            return None
        slots = []
        if block_type == "ender_chest":
            item_comp = self.factory.CreateItem(player_id)
            for index in range(capacity):
                item = self._decorate_item(
                    item_comp.GetEnderChestItem(player_id, index, True))
                if item:
                    slots.append({"slot": index, "item": item})
        else:
            data_sources = [block_data]
            if all(key in block_data for key in ("pairlead", "pairx", "pairz")):
                pair_pos = (_integer(block_data["pairx"]), pos[1],
                            _integer(block_data["pairz"]))
                pair_data = self.block_info.GetBlockEntityData(dimension, pair_pos)
                if isinstance(pair_data, dict):
                    data_sources.append(pair_data)
                    capacity = 54
            for offset, data in enumerate(data_sources):
                for raw_item in _item_values(data.get("Items")):
                    raw = _as_dict(raw_item)
                    index = _integer(raw.get("Slot"), -1)
                    if not 0 <= index < (27 if capacity == 54 else capacity):
                        continue
                    item = self._decorate_item(_item_from_nbt(raw_item))
                    if item:
                        slots.append({"slot": index + offset * 27, "item": item})
        return {"size": capacity, "slots": slots}

    def _display_block_item(self, identifier, aux_value):
        fixed = {
            "minecraft:lit_furnace": "minecraft:furnace",
            "minecraft:lit_pumpkin": "minecraft:jack_o_lantern",
            "minecraft:lit_redstone_ore": "minecraft:redstone_ore",
            "minecraft:unlit_redstone_torch": "minecraft:redstone_torch",
            "minecraft:powered_repeater": "minecraft:repeater",
            "minecraft:unpowered_repeater": "minecraft:repeater",
            "minecraft:powered_comparator": "minecraft:comparator",
            "minecraft:unpowered_comparator": "minecraft:comparator",
            "minecraft:standing_banner": "minecraft:banner",
            "minecraft:wall_banner": "minecraft:banner",
            "minecraft:redstone_wire": "minecraft:redstone"
        }
        identifier = fixed.get(identifier, identifier)
        if identifier.startswith("minecraft:lit_"):
            candidate = identifier.replace("minecraft:lit_", "minecraft:", 1)
            if self.item.GetItemBasicInfo(candidate):
                identifier = candidate
        if identifier.startswith("minecraft:double_"):
            candidate = identifier.replace(
                "minecraft:double_", "minecraft:", 1)
            if self.item.GetItemBasicInfo(candidate):
                identifier = candidate
                aux_value = 0
        if "hanging" not in identifier and (
                identifier.endswith("_standing_sign") or
                identifier.endswith("_wall_sign")):
            parts = identifier[10:].split("_")
            wood = parts[0] if parts and parts[0] else "oak"
            candidate = "minecraft:{}_sign".format(wood)
            if self.item.GetItemBasicInfo(candidate):
                identifier = candidate
                aux_value = 0
        return identifier, aux_value

    def _may_have_block_entity(self, identifier):
        if not isinstance(identifier, str):
            return False
        markers = (
            "chest", "barrel", "furnace", "smoker", "dropper", "dispenser", "hopper",
            "brewing", "cauldron", "campfire", "spawner", "vault", "flower_pot",
            "decorated_pot", "jukebox", "beehive", "bee_nest", "beacon",
            "command_block", "sign", "conduit", "ender_chest", "lectern",
            "note_block", "skull", "banner", "bed", "item_frame", "shulker"
        )
        if identifier.startswith("minecraft:"):
            return any(marker in identifier for marker in markers)
        return identifier.startswith((
            "tconstruct:", "kaleidoscope", "more_chest:", "more_furnace:",
            "more_barrel:", "sliver_x:", "ppautomat2:", "ss:ss", "rcm:"))

    def _redirect_kaleidoscope_barrel(self, pos, states):
        layer = _integer(states.get("kaleidoscope_tavern:layer"), 0)
        index = _integer(states.get("kaleidoscope_tavern:index"), 0)
        offset_x, offset_z = 0, 0
        if index <= 2:
            offset_z = 1
        elif 6 <= index <= 8:
            offset_z = -1
        if index in (0, 3, 6):
            offset_x = 1
        elif index in (2, 5, 8):
            offset_x = -1
        return (
            (pos[0] + offset_x, pos[1] - layer, pos[2] + offset_z),
            "kaleidoscope_tavern:kaleidoscope_tavern_barrel")

    def _follow_source_block(self, dimension, pos, block_data):
        current_pos = tuple(pos)
        current_data = block_data
        seen = set()
        for unused in range(3):
            data = _as_dict(current_data)
            ex_data = _as_dict(data.get("exData"))
            source_pos = None
            if "ys_fill_source_pos" in ex_data:
                source_pos = self._position_value(
                    ex_data.get("ys_fill_source_pos"))
            elif "ys_source_delta_pos" in ex_data:
                delta = self._position_value(
                    ex_data.get("ys_source_delta_pos"))
                if delta is not None:
                    source_pos = tuple(
                        current_pos[index] + delta[index]
                        for index in range(3))
            if source_pos is None or source_pos == current_pos:
                break
            if source_pos in seen:
                break
            seen.add(current_pos)
            source_data = self.block_info.GetBlockEntityData(
                dimension, source_pos)
            if not isinstance(source_data, dict):
                break
            current_pos = source_pos
            current_data = source_data
        return current_pos, current_data

    @staticmethod
    def _position_value(value):
        value = _container_value(value)
        if isinstance(value, dict):
            value = [
                value.get("x", value.get("X")),
                value.get("y", value.get("Y")),
                value.get("z", value.get("Z"))
            ]
        if not isinstance(value, (list, tuple)) or len(value) != 3:
            return None
        values = [_value(item) for item in value]
        if any(item is None for item in values):
            return None
        return tuple(_integer(item, 0) for item in values)

    def _destroy_time(self, identifier):
        try:
            basic = self.block_info.GetBlockBasicInfo(identifier) or {}
            return float(basic.get("destroyTime") or 0.0)
        except Exception:
            return 0.0

    def _block_tools(self, player_id, identifier):
        cached = self.tool_cache.get(identifier)
        if cached is not None:
            tools, required, _ = cached
        else:
            basic = self.block_info.GetBlockBasicInfo(identifier) or {}
            tier = _as_dict(basic.get("tier"))
            digger = _integer(tier.get("digger"), -1)
            required = _integer(tier.get("level"), 0)
            try:
                tags = set(self.block_info.GetBlockTags(identifier) or [])
            except Exception:
                tags = set()
            tag_text = " ".join(str(tag) for tag in tags).lower()
            tool_types = {
                0: "shovel", 1: "pickaxe", 2: "axe", 3: "hoe"}
            tool_type = tool_types.get(digger)
            special_tools = {
                "minecraft:cobweb": "shears",
                "minecraft:glow_lichen": "shears",
                "minecraft:vine": "shears",
            }
            if (identifier in special_tools or "leaves" in identifier or
                    "wool" in identifier):
                tool_type = special_tools.get(identifier, "shears")
            if tool_type is None:
                for candidate in ("pickaxe", "axe", "shovel", "hoe",
                                  "shears", "sword"):
                    if candidate in tag_text:
                        tool_type = candidate
                        break
            for tag_name, level in (
                    ("stone_tier_destructible", 1),
                    ("iron_tier_destructible", 2),
                    ("diamond_tier_destructible", 3),
                    ("netherite_tier_destructible", 4),
                    ("needs_stone_tool", 1),
                    ("needs_iron_tool", 2),
                    ("needs_diamond_tool", 3),
                    ("needs_netherite_tool", 4)):
                if tag_name in tag_text:
                    required = max(required, level)
            tools = []
            if tool_type == "shears":
                tools.append(self._tool_item("minecraft:shears"))
            elif tool_type == "sword":
                tools.append(self._tool_item("minecraft:wooden_sword"))
            elif tool_type is not None:
                for prefix, level in (
                        ("wooden", 0), ("stone", 1), ("iron", 2),
                        ("diamond", 3), ("netherite", 4)):
                    if level < required:
                        continue
                    tools.append(self._tool_item(
                        "minecraft:{}_{}".format(prefix, tool_type)))
            tools = [tool for tool in tools if tool]
            self.tool_cache[identifier] = (tools, required, tool_type)
        basic = self.block_info.GetBlockBasicInfo(identifier) or {}
        _, required, tool_type = cached or (tools, required, tool_type)
        carried = serverApi.GetMinecraftEnum().ItemPosType.CARRIED
        held = self.factory.CreateItem(player_id).GetEntityItem(
            carried, 0, True)
        held_name = held.get("newItemName", "") if held else ""
        held_basic = self.item.GetItemBasicInfo(held_name) or {}
        held_type = str(held_basic.get("itemType", "")).lower()
        if held_type == "hatchet":
            held_type = "axe"
        if not held_type:
            for candidate in ("pickaxe", "axe", "shovel", "hoe",
                              "shears", "sword"):
                if held_name.endswith("_" + candidate):
                    held_type = candidate
                    break
        held_level = max(
            _integer(held_basic.get("itemTierLevel"), -1),
            _integer(_as_dict(held.get("userData") if held else {}).get(
                "ModTierLevel"), -1))
        held_suitable = bool(
            tool_type is None or (
                held_type == tool_type and (
                    tool_type in ("shears", "sword") or
                    held_level >= required)))
        return tools, required, held_suitable

    def _tool_item(self, item_name):
        item_basic = self.item.GetItemBasicInfo(item_name) or {}
        return {
            "newItemName": item_name,
            "newAuxValue": 0,
            "count": 1,
            "display": item_basic.get("itemName") or item_name,
            "itemType": item_basic.get("itemType", ""),
            "itemTierLevel": item_basic.get("itemTierLevel", 0)
        }

    def _block_details(
            self, player_id, dimension, pos, identifier, states, block_data):
        lines = []
        items = []
        sections = []
        block_data = _as_dict(block_data)
        handled_state_keys = (
                "age", "growth", "kelp_age", "twisting_vines_age",
                "weeping_vines_age", "growing_plant_age", "propagule_stage",
                "composter_fill_level", "moisturized_amount",
                "respawn_anchor_charge", "height", "open_bit", "powered_bit",
                "button_pressed_bit", "toggle_bit", "rail_data_bit", "powered",
                "redstone_signal", "repeater_delay", "note", "lit",
                "sculk_sensor_phase", "brushed_progress", "brush_count",
                "fill_level", "cauldron_liquid", "ominous", "output_subtract_bit",
                "turtle_egg_count", "cracked_state", "trial_spawner_state",
                "vault_state", "honey_level", "extinguished", "update_bit",
                "hanging", "stability", "rehydration_level")
        for key in handled_state_keys:
            if key in states:
                line = self._block_state_line(identifier, key, states[key])
                if line:
                    lines.append(line)
        for key, value in sorted(states.items(), key=lambda entry: str(entry[0])):
            if key.endswith(":stage"):
                lines.append(u"成长阶段: {}/7".format(_integer(value)))
        generic_states = []
        for key, value in sorted(states.items(), key=lambda entry: str(entry[0])):
            if key in handled_state_keys or key.endswith(":stage"):
                continue
            value = _value(value)
            if isinstance(value, (dict, list, tuple)) or value in (
                    None, ""):
                continue
            if isinstance(value, bool):
                value = u"是" if value else u"否"
            generic_states.append(u"{}: {}".format(key, value))
        lines.extend(generic_states)
        if not isinstance(block_data, dict):
            return lines, items, sections

        entity_id = _value(block_data.get("id"), "")
        raw_items = block_data.get("Items") or []
        items.extend(_nbt_items(raw_items))
        if "pairlead" in block_data and "pairx" in block_data and "pairz" in block_data:
            pair_pos = (
                _integer(block_data.get("pairx")), pos[1],
                _integer(block_data.get("pairz")))
            pair_data = self.block_info.GetBlockEntityData(dimension, pair_pos)
            if isinstance(pair_data, dict):
                items.extend(_nbt_items(pair_data.get("Items")))

        if entity_id in ("Furnace", "Smoker", "BlastFurnace"):
            slots = {}
            for raw_item in raw_items:
                item = _item_from_nbt(raw_item)
                if item:
                    slots[_integer(raw_item.get("Slot"), 0)] = item
            items = [slots.get(index) for index in range(3)]
            cook = _number(block_data.get("CookTime"), 0)
            total = 200 if entity_id == "Furnace" else 100
            lines.append(u"烹饪进度: {}".format(_percent(cook, total)))
            for label, item in zip((u"输入", u"燃料", u"输出"), items):
                if item:
                    lines.append(u"{}: {}".format(
                        label, self._item_label(item)))
            sections.append({
                "title": {
                    "Furnace": u"熔炉", "Smoker": u"烟熏炉",
                    "BlastFurnace": u"高炉"}.get(entity_id, u"熔炉"),
                "items": [item for item in items if item]
            })

        if entity_id == "Cauldron":
            potion = _integer(block_data.get("PotionId"), 0)
            if potion > 0:
                potion_type = _integer(block_data.get("PotionType"), 0)
                lines.append(u"炼药锅药水: {} / {}".format(
                    _potion_names.get(potion, u"药水 {}".format(potion)),
                    (u"普通", u"喷溅", u"滞留", u"未知")[
                        min(3, max(0, potion_type))]))
            if "CustomColor" in block_data:
                lines.append(u"药水颜色: #{:06X}".format(
                    _integer(block_data.get("CustomColor")) & 0xFFFFFF))
        elif entity_id == "BrewingStand":
            lines.append(u"能量: {}".format(_percent(
                _number(block_data.get("FuelAmount")), 20)))
            cook_time = _number(block_data.get("CookTime"), 0)
            if cook_time > 0:
                lines.append(u"酿造进度: {}".format(_percent(
                    max(0, 400 - cook_time), 400)))
            if items:
                sections.append({
                    "title": u"酿造台", "items": _merge_items(items)})
        elif entity_id == "Campfire":
            camp_items = []
            for index in range(1, 5):
                item = _item_from_nbt(block_data.get("Item{}".format(index)))
                if item:
                    left = _number(block_data.get("ItemTime{}".format(index)), 0)
                    item["leftTime"] = left
                    camp_items.append(item)
            items = camp_items
            sections.append({"title": u"营火", "items": camp_items})
            for item in camp_items:
                lines.append(u"{} · 剩余 {}".format(
                    self._item_label(item),
                    _seconds(max(
                        0, 600 - item.get("leftTime", 0) - 20) / 20.0)))
        elif entity_id == "TrialSpawner":
            spawn = _as_dict(block_data.get("spawn_data"))
            entity_type = _value(spawn.get("TypeId"), "")
            if entity_type:
                lines.append(u"试炼生物: {}".format(entity_type))
            if _number(block_data.get("cooldown_end_at")):
                lines.append(u"试炼刷怪笼: 冷却中")
            ominous = _bool(_value(
                states.get("ominous", block_data.get("ominous"))))
            config = _as_dict(block_data.get(
                "ominous_config" if ominous else "normal_config"))
            simultaneous = _integer(config.get("simultaneous_mobs"), 0)
            total = _integer(config.get("total_mobs"), 0)
            interval = _number(config.get("ticks_between_spawn"), 0)
            if simultaneous > 0:
                lines.append(u"同时生成上限: {}".format(simultaneous))
            if total > 0:
                lines.append(u"本轮总量: {}".format(total))
            if interval > 0:
                lines.append(u"生成间隔: {}".format(
                    _seconds(interval / 20.0)))
            countdown = _number(
                block_data.get("spawn_delay",
                               block_data.get("SpawnDelay", 0)))
            if countdown > 0:
                lines.append(u"生成倒计时: {}".format(
                    _seconds(countdown / 20.0)))
            if "current_mobs" in block_data:
                lines.append(u"剩余生物: {}".format(
                    len(_as_list(block_data.get("current_mobs")))))
        elif entity_id == "Vault":
            rewarded = False
            data = _as_dict(block_data.get("data"))
            player_int = _integer(player_id, -1)
            for value in _as_list(data.get("rewarded_players")):
                if _integer(value) == player_int:
                    rewarded = True
                    break
            vault_state = str(_value(states.get("vault_state")) or "").lower()
            if rewarded:
                lines.append(u"宝库: 已领取")
            elif vault_state != "inactive":
                lines.append(u"宝库: 可领取")
        elif entity_id in ("Chest", "Dropper", "Dispenser", "Barrel",
                           "DecoratedPot") and "LootTable" in block_data:
            lines.append(u"随机战利品")
        elif entity_id == "FlowerPot":
            plant = block_data.get("PlantBlock") or {}
            if _value(plant.get("name")):
                items = [{
                    "newItemName": _value(plant.get("name")),
                    "newAuxValue": _integer(plant.get("val")),
                    "count": 1
                }]
        elif entity_id == "DecoratedPot":
            items = _nbt_items([block_data.get("item")])
        elif entity_id in ("Music", "Note"):
            lines.append(u"音高: {}".format(_integer(block_data.get("note"))))
        elif entity_id == "Lectern":
            self._lectern_details(block_data, lines, items, sections)
        elif entity_id == "Jukebox":
            items = _nbt_items([block_data.get("RecordItem")])
        elif entity_id in ("ItemFrame", "GlowItemFrame"):
            items = _nbt_items([block_data.get("Item")])
        elif entity_id == "Beehive":
            occupants = block_data.get("Occupants") or []
            honey = _integer(states.get("honey_level"), 0)
            lines.append(u"蜜蜂数量: {}".format(len(occupants)))
            if "honey_level" not in states:
                lines.append(u"储蜜量: {}/5".format(min(5, honey)))
        elif entity_id == "MobSpawner":
            spawner_type = _value(block_data.get("EntityIdentifier"), "")
            if spawner_type:
                lines.append(u"刷怪生物: {}".format(spawner_type))
                delay = _number(block_data.get("Delay"), 0)
                maximum = _integer(block_data.get("MaxNearbyEntities"), 6)
                if delay > 0:
                    lines.append(u"生成冷却: {}".format(_seconds(delay / 20.0)))
                else:
                    lines.append(u"生成状态: 等待触发")
                lines.append(u"附近实体上限: {}".format(maximum))
                spawn_range = _integer(block_data.get("SpawnRange"), 0)
                if spawn_range > 0:
                    lines.append(u"生成范围: {}格".format(spawn_range))
                player_range = _integer(
                    block_data.get("RequiredPlayerRange"), 0)
                if player_range > 0:
                    lines.append(u"玩家触发范围: {}格".format(player_range))
        elif entity_id == "Beacon":
            primary = _integer(block_data.get("primary"), 0)
            secondary = _integer(block_data.get("secondary"), -1)
            if primary > 0:
                lines.append(u"信标主效果: {} 副效果: {}".format(
                    _beacon_effects.get(primary, primary),
                    _beacon_effects.get(secondary, secondary)
                    if secondary > 0 else u"无"))
        elif entity_id == "CommandBlock":
            if self.game.GetPlayerGameType(player_id) == serverApi.GetMinecraftEnum().GameType.Creative:
                command = _value(block_data.get("Command"), "")
                if command:
                    lines.append(u"命令: {}".format(command))
        elif entity_id == "EnderChest":
            ender = []
            item_comp = self.factory.CreateItem(player_id)
            for slot in range(27):
                item = item_comp.GetEnderChestItem(player_id, slot, True)
                if item:
                    ender.append(item)
            items = ender
        if entity_id == "Sign" and _bool(block_data.get("IsWaxed")):
            lines.append(u"告示牌: 已涂蜡")
        if entity_id == "Conduit" and "Active" in block_data:
            lines.append(u"潮涌核心: {}".format(
                u"激活" if _bool(block_data.get("Active")) else u"未激活"))

        ex_data = _as_dict(_container_value(block_data.get("exData")))
        if ex_data:
            self._compat_block_data(identifier, ex_data, lines, items)
        if items and not sections:
            sections.append({"title": u"容器", "items": _merge_items(items)})
        return lines, items, sections

    def _block_state_line(self, identifier, key, value):
        integer = _integer(value, 0)
        if key.endswith(":stage"):
            return u"成长阶段: {}/7".format(integer)
        if key == "age":
            return self._growth_line(identifier, integer)
        if key == "growth":
            return u"成长阶段: {}".format(integer)
        if key in ("kelp_age", "twisting_vines_age", "weeping_vines_age",
                   "growing_plant_age"):
            return u"生长阶段: {}".format(
                u"已停止生长" if integer >= 25 else integer)
        if key == "propagule_stage":
            return u"红树胎生苗阶段: {}".format(integer)
        if key == "composter_fill_level":
            return u"堆肥进度: {}".format(_percent(integer, 8))
        if key == "moisturized_amount":
            return u"耕地湿度: {}".format(_percent(integer, 7))
        if key == "respawn_anchor_charge":
            return u"重生锚充能: {}/4".format(integer)
        if key == "height":
            return u"积雪厚度: {}".format(integer + 1)
        if key == "lit":
            return u"点亮: {}".format(u"是" if integer else u"否")
        if key in ("open_bit", "powered", "powered_bit", "rail_data_bit",
                   "button_pressed_bit", "extinguished", "hanging"):
            return u"{}: {}".format(
                {"open_bit": u"开关", "powered": u"激活",
                 "powered_bit": u"激活", "rail_data_bit": u"红石",
                 "button_pressed_bit": u"按钮", "extinguished": u"熄灭",
                 "hanging": u"悬挂"}[key],
                u"是" if integer else u"否")
        if key == "toggle_bit":
            return u"漏斗: {}".format(u"已禁用" if integer else u"启用")
        if key == "redstone_signal":
            return u"红石信号: {}".format(integer)
        if key == "repeater_delay":
            return u"中继器延迟: {}".format(integer + 1)
        if key == "note":
            return u"音符盒音高: {}".format(integer)
        if key == "sculk_sensor_phase":
            return u"幽匿感测体阶段: {}".format(integer)
        if key == "brushed_progress":
            return u"清刷进度: {}".format(_percent(integer, 4))
        if key == "brush_count":
            return u"清刷进度: {}/10".format(max(0, min(10, integer)))
        if key == "fill_level":
            return u"液体余量: {}".format(_percent(integer, 6))
        if key == "cauldron_liquid":
            return u"炼药锅液体: {}".format(
                {"water": u"水", "lava": u"熔岩",
                 "powder_snow": u"细雪"}.get(value, value))
        if key == "ominous":
            return u"不祥变种" if integer else ""
        if key == "output_subtract_bit":
            return u"比较器: {}".format(
                u"减法模式" if integer else u"比较模式")
        if key == "turtle_egg_count":
            count = {
                "one_egg": 1, "two_egg": 2, "three_egg": 3,
                "four_egg": 4
            }.get(value, integer)
            return u"海龟蛋: {}".format(count)
        if key == "cracked_state":
            return u"龟蛋开裂: {}".format({
                "no_cracks": u"未开裂", "cracked": u"轻微开裂",
                "max_cracked": u"即将出壳"}.get(value, value))
        if key == "trial_spawner_state":
            named = {
                "": u"可进行试炼", "active": u"试炼进行中",
                "waiting_for_players": u"等待玩家",
                "ejecting_reward": u"生成奖励中",
                "cooldown": u"冷却中"
            }
            numeric = {
                0: u"可进行试炼", 1: u"等待玩家",
                2: u"试炼进行中", 3: u"试炼已完成",
                4: u"生成奖励中", 5: u"冷却中"
            }
            state = named.get(value)
            if state is None:
                try:
                    state = numeric.get(int(value), value)
                except (TypeError, ValueError):
                    state = value
            return u"试炼状态: {}".format(state)
        if key == "vault_state":
            return u"宝库状态: {}".format(
                {"inactive": u"未激活", "active": u"可解锁",
                 "unlocking": u"已解锁",
                 "ejecting": u"生成奖励中"}.get(value, value))
        if key == "honey_level":
            return u"储蜜量: {}/5".format(min(5, max(0, integer)))
        if key == "update_bit":
            return u"内容: {}".format(u"有" if integer else u"无")
        if key == "stability":
            return u"脚手架稳定性: {}".format(integer)
        if key == "rehydration_level":
            return u"浸润进度: {}".format(integer)
        return ""

    def _growth_line(self, identifier, age):
        maximums = {
            "minecraft:wheat": 7, "minecraft:pumpkin_stem": 7,
            "minecraft:melon_stem": 7, "minecraft:beetroot": 7,
            "minecraft:potatoes": 7, "minecraft:carrots": 7,
            "minecraft:nether_wart": 3, "minecraft:reeds": 15,
            "minecraft:cactus": 15, "minecraft:cocoa": 2,
            "minecraft:torchflower_crop": 2, "minecraft:pitcher_crop": 4,
            "minecraft:sweet_berry_bush": 3
        }
        maximum = maximums.get(identifier, 7)
        return u"成长阶段: {}/{}".format(age, maximum)

    def _lectern_details(self, block_data, lines, items, sections):
        raw_book = block_data.get("Book")
        if raw_book is None:
            raw_book = block_data.get("book")
        book = _item_from_nbt(raw_book)
        if not book:
            book = _item_from_dict(raw_book)
        if not book:
            return
        items.append(book)
        user_data = _as_dict(book.get("userData"))
        pages = _as_list(user_data.get("pages"))
        page = _integer(block_data.get("Page", block_data.get("page")), 0)
        title = _value(
            user_data.get("title"),
            book.get("display") or book.get("newItemName"))
        if pages:
            page = max(0, min(len(pages) - 1, page))
            lines.append(u"讲台书: {} · 页码 {}/{}".format(
                title, page + 1, len(pages)))
            page_text = _value(pages[page])
            if page_text not in (None, ""):
                text = u"{}".format(page_text).replace(u"\n", u" ")
                if len(text) > 80:
                    text = text[:77] + u"..."
                lines.append(u"当前页: {}".format(text))
        else:
            lines.append(u"讲台书: {}".format(title))
        sections.append({"title": u"讲台", "items": [book]})

    def _compat_block_data(self, identifier, ex_data, lines, items):
        liquid = ex_data.get("liquid_data")
        liquid = _container_value(liquid)
        if isinstance(liquid, (list, tuple)):
            for entry in liquid:
                entry = _container_value(entry)
                if (isinstance(entry, (list, tuple)) and len(entry) >= 2):
                    lines.append(u"液体: {} ×{}".format(
                        _value(entry[0]), _value(entry[1])))
            liquid = {}
        liquid = _as_dict(liquid)
        if liquid:
            liquid_type = _value(
                liquid.get("liquid_type", liquid.get("type")))
            liquid_num = _value(
                liquid.get("liquid_num", liquid.get("amount")))
            if liquid_type not in (None, "", -1):
                lines.append(u"液体: {} ×{}".format(liquid_type, liquid_num))
            for key, value in liquid.items():
                if key not in ("liquid_type", "liquid_num", "type", "amount"):
                    lines.append(u"液体 {}: {}".format(key, _value(value)))
        for key in (
                "items", "item_data", "mold_input", "chest", "chest_items",
                "ingredients", "leftover_items", "outputs",
                "rcm_container_itemlist_chest_grid",
                "Ys_Engine_rcm_container_itemlist_chest",
                "ss_reward_chest", "_container_"):
            items.extend(_items_from_value(ex_data.get(key)))
        for key, value in ex_data.items():
            if key in ("item_data", "ingredients"):
                continue
            if not (key.startswith("item_data") or key.startswith("input")):
                continue
            items.extend(_items_from_value(value))
        for key in ("left_item", "right_item"):
            items.extend(_items_from_value(ex_data.get(key)))
        recipe_data = ex_data.get("recipe_data")
        recipe_data = _container_value(recipe_data)
        if recipe_data:
            self._compat_recipe_lines(recipe_data, lines)
        if (identifier.endswith("_barrel") or any(
                key in ex_data for key in (
                    "brew_day", "liquid_count", "output_type"))):
            self._compat_barrel_lines(ex_data, lines)

    def _compat_recipe_lines(self, recipe_data, lines):
        recipe = _as_dict(recipe_data) if isinstance(recipe_data, str) else (
            recipe_data if isinstance(recipe_data, dict) else {})
        if recipe:
            ingredients = _items_from_value(recipe.get("ingredients"))
            result = _item_from_dict(recipe.get("result"))
            if ingredients or result:
                cooking_type = _value(recipe.get("cooking_type"))
                lines.append(u"烹饪方式: {}".format(
                    u"炒锅" if cooking_type == "pot" else u"汤锅"))
                if ingredients:
                    lines.append(u"配方原料: {}".format(
                        u"、".join(self._item_label(item)
                                   for item in ingredients)))
                if result:
                    lines.append(u"配方成品: {}".format(
                        self._item_label(result)))
                return
        if isinstance(recipe_data, str) and recipe_data:
            lines.append(u"菜谱数据: {}".format(recipe_data[:160]))

    def _compat_barrel_lines(self, ex_data, lines):
        brew_day = _integer(ex_data.get("brew_day"), 0)
        liquid_count = _integer(ex_data.get("liquid_count"), 0)
        takeout_count = _integer(ex_data.get("takeout_count"), 0)
        minutes = _integer(ex_data.get("minutes_record"), 0)
        opened = _bool(ex_data.get("open"))
        if brew_day <= 0 and liquid_count <= 0:
            lines.append(u"酒桶: 空")
            return
        if brew_day <= 0:
            liquid_type = _integer(ex_data.get("liquid_type"), 0)
            lines.append(u"液体: {} ×{}桶".format(
                _barrel_liquid_names.get(liquid_type, u"未知液体"),
                liquid_count))
            lines.append(u"顶盖: {}".format(u"开启" if opened else u"关闭"))
            if not opened:
                remaining = max(0, 2 - minutes)
                lines.append(u"开始酿造还需: {}分钟".format(remaining))
            return
        quality = _barrel_quality_names.get(brew_day, u"未知品质")
        output_type = str(_value(ex_data.get("output_type")) or "unknown")
        output_name = _barrel_output_names.get(output_type, output_type)
        lines.append(u"酒桶: 酿造中 · 第{}天".format(brew_day))
        lines.append(u"当前: {}的{} ×{}瓶".format(
            quality, output_name, takeout_count))
        brew_minutes = _barrel_brew_minutes.get(brew_day)
        if brew_minutes is not None:
            remaining = max(0, brew_minutes - minutes + 1)
            next_quality = _barrel_quality_names.get(
                brew_day + 1, u"典藏")
            lines.append(u"距{}还需: {}分钟".format(
                next_quality, remaining))

    def _inspect_entity(self, player_id, request):
        entity_id = request.get("entity_id")
        if not isinstance(entity_id, str) or not entity_id or entity_id == player_id:
            return {"status": "invalid"}
        entity_position = self.factory.CreatePos(entity_id).GetFootPos()
        entity_dimension = self.factory.CreateDimension(entity_id).GetEntityDimensionId()
        player_position, player_dimension = self._player_position_and_dimension(player_id)
        if entity_dimension != player_dimension or not self._near(
                player_position, entity_position):
            return {"status": "denied"}
        if not self.game.IsEntityAlive(entity_id):
            return {"status": "not_found"}
        identifier = self.factory.CreateEngineType(entity_id).GetEngineTypeStr()
        if not identifier:
            return {"status": "not_found"}
        if identifier == "minecraft:item":
            dropped = self._decorate_item(
                self.item.GetDroppedItem(entity_id, True))
            if dropped:
                return {
                    "status": "ok",
                    "kind": "Entity",
                    "identifier": identifier,
                    "entity_id": entity_id,
                    "pos": list(entity_position),
                    "dropped_item": dropped,
                }
        nbt = self.factory.CreateEntityDefinitions(entity_id).GetEntityNBTTags()
        lines = []
        items = []
        trades = []
        sections = []
        if isinstance(nbt, dict):
            self._entity_common(player_id, entity_id, identifier, nbt, lines, items)
            self._entity_specific(
                player_id, entity_id, identifier, nbt, lines, items, trades)
        else:
            nbt = {}
        items = self._decorate_items(items, sections)
        if items and not sections:
            sections.append({"title": u"物品", "items": _merge_items(items)})
        all_merged_items = _merge_items(items, None)
        merged_items = all_merged_items[:MAX_CONTAINER_ITEMS]
        return {
            "status": "ok",
            "kind": "Entity",
            "identifier": identifier,
            "entity_id": entity_id,
            "pos": list(entity_position),
            "lines": lines,
            "items": merged_items,
            "item_count": _item_total(items),
            "item_groups": len(all_merged_items),
            "trades": trades,
            "sections": sections
        }

    def _entity_common(
            self, player_id, entity_id, identifier, nbt, lines, items):
        if _bool(nbt.get("IsBaby")) and "Age" in nbt:
            remaining = max(0, -_number(nbt.get("Age")) - 20)
            lines.append(u"成长剩余: {}".format(_seconds(remaining / 20.0)))
        target_id = _value(nbt.get("TargetID"))
        if target_id not in (None, "", "-1", -1):
            target_id = str(_canonical_id(target_id))
            target_name = None
            try:
                if self.game.IsEntityAlive(target_id):
                    entity_dimension = self.factory.CreateDimension(
                        target_id).GetEntityDimensionId()
                    owner_dimension = self.factory.CreateDimension(
                        entity_id).GetEntityDimensionId()
                    if entity_dimension == owner_dimension:
                        target_name = self.factory.CreateName(target_id).GetName()
            except Exception:
                pass
            if not target_name:
                try:
                    target_name = self.factory.CreateEngineType(
                        target_id).GetEngineTypeStr()
                except Exception:
                    target_name = str(target_id)
            if target_name:
                lines.append(u"仇恨目标: {}".format(target_name))
        if _bool(nbt.get("IsTamed")) and _value(nbt.get("OwnerNew"), -1) != -1:
            owner_key = _canonical_id(nbt.get("OwnerNew"))
            owner_name = self._owner_name(owner_key)
            lines.append(u"主人: {}".format(
                owner_name or u"主人已离线"))
        cooldown = _number(nbt.get("BreedCooldown"), 0)
        if cooldown > 0:
            lines.append(u"繁殖冷却: {}".format(
                _seconds(max(0, cooldown - 20) / 20.0)))
        chest_items = _nbt_items(nbt.get("ChestItems"))
        if chest_items:
            items.extend(chest_items)
            lines.append(u"骑乘容器: {} 件".format(_item_total(chest_items)))

    def _entity_specific(
            self, player_id, entity_id, identifier, nbt, lines, items, trades):
        variant = _integer(nbt.get("Variant"), -1)
        if identifier == "minecraft:cat":
            lines.append(u"猫品种: {}".format(_selected(
                _cat_names, variant, u"未知")))
        elif identifier in ("minecraft:fox", "minecraft:frog",
                            "minecraft:axolotl", "minecraft:parrot",
                            "minecraft:panda", "minecraft:rabbit",
                            "minecraft:llama", "minecraft:trader_llama"):
            maps = {
                "minecraft:fox": (_fox_names, u"品种"),
                "minecraft:frog": (_frog_names, u"品种"),
                "minecraft:axolotl": (_axolotl_names, u"品种"),
                "minecraft:parrot": (_parrot_names, u"品种"),
                "minecraft:panda": (_panda_names, u"类型"),
                "minecraft:rabbit": (_rabbit_names, u"品种"),
                "minecraft:llama": (_llama_names, u"品种"),
                "minecraft:trader_llama": (_llama_names, u"品种")
            }
            values, label = maps[identifier]
            lines.append(u"{}: {}".format(
                label, _selected(values, variant, u"未知")))
            if identifier in ("minecraft:llama", "minecraft:trader_llama"):
                lines.append(u"强度: {}".format(
                    _integer(nbt.get("Strength"), 0)))
        elif identifier == "minecraft:horse":
            self._horse_details(nbt, lines, items)
        elif identifier == "minecraft:wolf":
            lines.append(u"狼品种: {}".format(_selected(
                _wolf_names, variant, u"未知")))
            self._wolf_armor(nbt, lines, items)
        elif identifier == "minecraft:tropicalfish":
            color0 = _selected(_color_names, _integer(nbt.get("Color")), u"未知")
            color1 = _selected(_color_names, _integer(nbt.get("Color2")), u"未知")
            mark = _integer(nbt.get("MarkVariant"))
            if variant == 1:
                fish_type = _selected(_fish_shapes, mark, u"未知体型")
            else:
                fish_type = _selected(_fish_patterns, mark, u"未知花纹")
            lines.append(u"热带鱼: {} {} {}纹".format(
                color0, fish_type, color1))
        elif identifier == "minecraft:pufferfish":
            lines.append(u"河豚膨胀值: {}".format(_percent(variant, 2)))
        elif identifier == "minecraft:bee" and _integer(nbt.get("MarkVariant")):
            lines.append(u"蜜蜂: 即将死亡")
        elif identifier == "minecraft:sheep":
            color = _selected(_color_names, _integer(nbt.get("Color")), u"未知")
            lines.append(u"羊毛颜色: {}".format(color))
        elif identifier == "minecraft:turtle" and _bool(nbt.get("IsPregnant")):
            lines.append(u"海龟: 即将产蛋")
        elif identifier == "minecraft:goat":
            traits = []
            if variant == 1:
                traits.append(u"尖叫山羊")
            if not _bool(nbt.get("IsBaby")):
                if _integer(nbt.get("GoatHornCount"), 0) < 2:
                    traits.append(u"缺角")
            lines.append(u"山羊: {}".format(
                u"、".join(traits) if traits else u"普通"))
        elif identifier in ("minecraft:slime", "minecraft:magma_cube"):
            size = _integer(nbt.get("Size"), 0)
            size_name = u"小" if size <= 1 else u"中" if size == 2 else u"大"
            lines.append(u"体型: {} ({})".format(size_name, size))
        elif identifier == "minecraft:warden":
            anger = 0
            for nuisance in _as_list(nbt.get("Nuisances")):
                anger = max(anger, _integer(nuisance.get("Anger"), 0))
            lines.append(u"愤怒值: {}".format(_percent(anger, 150)))
        elif identifier == "minecraft:chicken":
            entries = _as_list(nbt.get("entries"))
            if entries:
                timer = _number(entries[0].get("SpawnTimer"), 0)
                if timer > 0:
                    lines.append(u"产蛋冷却: {}".format(_seconds(timer / 20.0)))
        elif identifier in ("minecraft:villager_v2",
                            "minecraft:wandering_trader"):
            self._villager_details(identifier, nbt, lines, trades)
        elif identifier == "minecraft:copper_golem":
            properties = _as_dict(nbt.get("properties"))
            oxidation = _value(properties.get("minecraft:oxidation_level"))
            if oxidation is not None:
                lines.append(u"铜傀儡氧化阶段: {}".format(
                    _copper_golem_oxidation.get(oxidation, oxidation)))
            if _bool(_value(properties.get("minecraft:is_waxed"))):
                lines.append(u"铜傀儡: 已打蜡")
            else:
                lines.append(u"铜傀儡: 未打蜡")
            held_items = _nbt_items(nbt.get("Mainhand"))
            if held_items:
                items.extend(held_items)
                lines.append(u"手持: {}".format(
                    self._item_label(held_items[0])))
        elif identifier in ("minecraft:armor_stand",):
            self._equipment_items(nbt, lines, items, u"盔甲架装备")
        elif identifier in (
                "minecraft:item_frame", "minecraft:glow_item_frame"):
            items.extend(_nbt_items([nbt.get("Item")]))
        elif identifier == "minecraft:item":
            item = _item_from_nbt(nbt.get("Item"))
            if item:
                items.append(item)
                lines.append(u"掉落物: {}".format(self._item_label(item)))
    def _horse_details(self, nbt, lines, items):
        move_speed = 0.0
        jump = 0.0
        has_speed = False
        has_jump = False
        for entry in _as_list(nbt.get("Attributes")):
            name = _value(entry.get("Name"))
            current = _number(entry.get("Current"), 0)
            if name == "minecraft:movement":
                # Bedrock horse movement is 0.1125..0.3375; 43 converts it
                # to the familiar blocks-per-second statistic.
                move_speed = current * 43.0
                has_speed = True
            elif name == "minecraft:horse.jump_strength":
                jump = (-0.1817584952 * current ** 3 +
                        3.689713992 * current ** 2 +
                        2.128599134 * current - 0.343930367)
                has_jump = True
        if has_speed:
            lines.append(u"马移动速度: {:.2f}".format(move_speed))
        if has_jump:
            lines.append(u"马跳跃高度: {:.2f}".format(jump))
        variant = _integer(nbt.get("Variant"), -1)
        mark = _integer(nbt.get("MarkVariant"), -1)
        color = variant % 256 if variant >= 0 else -1
        style = mark if mark >= 0 else (
            variant // 256 if variant >= 256 else -1)
        lines.append(u"马品种: {}{}".format(
            _selected(_horse_colors, color, u"未知"),
            _selected(_horse_styles, style, u"")))
        armor = self._first_named_equipment(nbt, "horse_armor")
        if armor:
            items.append(armor)
            lines.append(u"马铠: {}".format(self._item_label(armor)))

    def _wolf_armor(self, nbt, lines, items):
        armor = self._first_named_equipment(nbt, "wolf_armor")
        if armor:
            user_data = armor.get("userData") or {}
            damage = _integer(user_data.get("Damage"), 0)
            basic = self.item.GetItemBasicInfo(
                armor["newItemName"], armor.get("newAuxValue", 0)) or {}
            maximum = max(1, _integer(basic.get("maxDurability"), 64))
            items.append(armor)
            lines.append(u"狼铠耐久: {}/{}".format(
                max(0, maximum - damage), maximum))

    def _first_named_item(self, values, suffix):
        for item in _nbt_items(values):
            if item.get("newItemName", "").endswith(suffix):
                return item
        return None

    def _first_named_equipment(self, nbt, suffix):
        values = []
        for key in ("Armor", "ArmorItem", "BodyArmor", "body_armor_item"):
            values.extend(_item_values(nbt.get(key)))
        equipment = _as_dict(nbt.get("Equipment") or nbt.get("equipment"))
        for key in ("body", "chest", "Body", "Chest"):
            values.extend(_item_values(equipment.get(key)))
        return self._first_named_item(values, suffix)

    def _equipment_items(self, nbt, lines, items, title, identifier=None):
        entries = []
        seen = set()

        def add(raw_item, preferred_label=None):
            item = _item_from_nbt(raw_item)
            if not item:
                return
            label = preferred_label or self._equipment_slot_label(raw_item, item)
            signature = (
                label, item.get("newItemName"), item.get("newAuxValue", 0),
                repr(item.get("userData")))
            if signature in seen:
                return
            seen.add(signature)
            entries.append((label, item))

        for raw_item in _item_values(nbt.get("Armor")):
            add(raw_item)
        for key, label in (
                ("Mainhand", u"主手"), ("MainHand", u"主手"),
                ("mainhand", u"主手"), ("Offhand", u"副手"),
                ("OffHand", u"副手"), ("offhand", u"副手")):
            for raw_item in _item_values(nbt.get(key)):
                add(raw_item, label)
        equipment = _as_dict(nbt.get("Equipment") or nbt.get("equipment"))
        for keys, label in (
                (("head", "Head", "helmet", "Helmet"), u"头盔"),
                (("chest", "Chest", "chestplate", "Chestplate"), u"胸甲"),
                (("legs", "Legs", "leggings", "Leggings"), u"护腿"),
                (("feet", "Feet", "boots", "Boots"), u"靴子"),
                (("mainhand", "Mainhand", "MainHand"), u"主手"),
                (("offhand", "Offhand", "OffHand"), u"副手")):
            for key in keys:
                for raw_item in _item_values(equipment.get(key)):
                    add(raw_item, label)
        if entries:
            for label, item in entries:
                lines.append(u"{}: {}".format(label, self._item_label(item)))
                items.append(item)
        return [item for unused, item in entries]

    def _equipment_slot_label(self, raw_item, item):
        name = item.get("newItemName", "")
        if name.endswith(("helmet", "turtle_helmet", "_head", "pumpkin")):
            return u"头盔"
        if name.endswith(("chestplate", "elytra", "wolf_armor")):
            return u"胸甲"
        if name.endswith("leggings"):
            return u"护腿"
        if name.endswith("boots"):
            return u"靴子"
        slot = _integer(raw_item.get("Slot"), -1)
        return {
            0: u"头盔", 1: u"胸甲", 2: u"护腿", 3: u"靴子"
        }.get(slot, u"装备")

    def _villager_details(self, identifier, nbt, lines, trades):
        profession = _value(nbt.get("PreferredProfession"), "none")
        current_level = 0
        offers = nbt.get("Offers") or {}
        experience = _number(nbt.get("TradeExperience"), 0)
        requirements = _as_list(offers.get("TierExpRequirements"))
        for index, item in enumerate(requirements):
            item = _as_dict(item)
            requested = _integer(item.get(str(index), item), 0)
            if experience >= requested:
                current_level = index
        if _integer(nbt.get("Variant")) == 14:
            profession = "nitwit"
        if identifier == "minecraft:wandering_trader":
            lines.append(u"职业: 流浪商人 / {}".format(
                _selected(_villager_levels, current_level, u"新手")))
        else:
            lines.append(u"职业: {} / {}".format(
                _villager_jobs.get(profession, u"无职业"),
                _selected(_villager_levels, current_level, u"新手")))
        recipes = _as_list(offers.get("Recipes"))
        for recipe in recipes:
            if len(trades) >= MAX_TRADES:
                break
            trade_tier = max(0, _integer(recipe.get("tier"), 1) - 1)
            if trade_tier > current_level + 1:
                continue
            offers_items = []
            for key in ("buyA", "buyB", "sell"):
                item = _item_from_nbt(recipe.get(key))
                offers_items.append(item)
            count_keys = ("buyCountA", "buyCountB", "sellCount")
            for index, key in enumerate(count_keys):
                if offers_items[index] and key in recipe:
                    offers_items[index]["count"] = max(
                        1, _integer(recipe.get(key), 1))
            text_parts = [self._item_label(item) for item in offers_items if item]
            if not text_parts:
                continue
            max_uses = _integer(recipe.get("maxUses"), 0)
            uses = _integer(recipe.get("uses"), 0)
            exhausted = max_uses > 0 and uses >= max_uses
            next_level = (
                trade_tier > current_level or
                _bool(recipe.get("locked")))
            suffix = u" [已达上限]" if exhausted else (
                u" [下一等级解锁]" if next_level else u"")
            trades.append({
                "text": u" + ".join(text_parts) + suffix,
                "items": offers_items,
                "next_level": next_level,
                "exhausted": exhausted,
                "tier": trade_tier + 1,
                "uses": uses,
                "max_uses": max_uses
            })
