import importlib
import json
import sys
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "behavior_pack_eheMQ28N"))


def nbt_item(name, count=1, slot=None, tag=None):
    return {
        "Name": name,
        "Count": count,
        "Slot": slot,
        "tag": tag or {},
    }


class FakeFactory(object):
    """Small ModSDK component factory backed by Mock components."""

    def __init__(self):
        self.block_info = Mock()
        self.block_state = Mock()
        self.item = Mock()
        self.game = Mock()
        self.positions = {}
        self.dimensions = {}
        self.engine_types = {}
        self.names = {}
        self.create_name_calls = []
        self.entity_nbt = {}
        self.blocks = {}
        self.block_states = {}
        self.block_basics = {}
        self.block_tags = {}
        self.item_basics = {}
        self.block_item_info = None

        self.block_info.GetBlockNew.side_effect = (
            lambda pos, dimension: self.blocks.get(tuple(pos)))
        self.block_info.GetBlockEntityData.return_value = None
        self.block_info.GetBlockBasicInfo.side_effect = (
            lambda identifier: self.block_basics.get(identifier, {
                "destroyTime": 0.0,
                "tier": {},
            }))
        self.block_info.GetBlockTags.side_effect = (
            lambda identifier: self.block_tags.get(identifier, []))
        self.block_state.GetBlockStates.side_effect = (
            lambda pos, dimension: self.block_states.get(tuple(pos), {}))
        self.item.GetItemBasicInfo.side_effect = self._item_basic
        self.item.GetItemInfoByBlockName.side_effect = (
            lambda *args: self.block_item_info)
        self.item.GetEntityItem.return_value = None
        self.item.GetEnderChestItem.return_value = None
        self.game.IsEntityAlive.return_value = True
        self.game.GetPlayerGameType.return_value = 0
        self.game.GetChinese.side_effect = lambda key: key

    def _item_basic(self, name, *args):
        value = self.item_basics.get(name, {})
        result = {
            "itemName": value.get("itemName", name),
            "itemType": value.get("itemType", ""),
            "itemTierLevel": value.get("itemTierLevel", 0),
        }
        result.update(value)
        return result

    def CreateBlockInfo(self, level_id):
        return self.block_info

    def CreateBlockState(self, level_id):
        return self.block_state

    def CreateItem(self, entity_id):
        return self.item

    def CreateGame(self, level_id):
        return self.game

    def CreatePos(self, entity_id):
        position = self.positions.get(entity_id, (0, 64, 0))
        component = Mock()
        component.GetPos.return_value = position
        component.GetFootPos.return_value = position
        return component

    def CreateDimension(self, entity_id):
        component = Mock()
        component.GetEntityDimensionId.return_value = (
            self.dimensions.get(entity_id, 0))
        return component

    def CreateEngineType(self, entity_id):
        component = Mock()
        component.GetEngineTypeStr.return_value = (
            self.engine_types.get(entity_id, ""))
        return component

    def CreateName(self, entity_id):
        self.create_name_calls.append(entity_id)
        component = Mock()
        component.GetName.return_value = self.names.get(entity_id, "")
        return component

    def CreateEntityDefinitions(self, entity_id):
        component = Mock()
        component.GetEntityNBTTags.return_value = (
            self.entity_nbt.get(entity_id, {}))
        return component


class TargetInfoProbeTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        modules = {}
        for name in (
                "mod",
                "mod.client",
                "mod.server",
                "mod.client.extraClientApi",
                "mod.server.extraServerApi"):
            modules[name] = ModuleType(name)
        cls.server_api = modules["mod.server.extraServerApi"]
        cls.server_api.GetLevelId = lambda: "level"
        cls.server_api.GetEngineCompFactory = lambda: None
        cls.server_api.GetPlayerList = lambda: []
        enum = Mock()
        enum.GameType.Creative = 1
        cls.server_api.GetMinecraftEnum = lambda: enum
        cls.modules_patch = patch.dict(sys.modules, modules)
        cls.modules_patch.start()
        sys.modules.pop("DislandScript.server.target_info_probe", None)
        cls.module = importlib.import_module(
            "DislandScript.server.target_info_probe")
        cls.probe_class = cls.module.TargetInfoProbe

    @classmethod
    def tearDownClass(cls):
        cls.modules_patch.stop()

    def setUp(self):
        self.now = 100.0
        timer = Mock()
        timer.time.side_effect = lambda: self.now
        time_patch = patch.object(self.module, "time", timer)
        time_patch.start()
        self.addCleanup(time_patch.stop)

    def make_probe(self):
        factory = FakeFactory()
        return self.probe_class(level_id="level", factory=factory), factory

    def configure_entity(self, factory, identifier, nbt):
        entity_id = "entity"
        factory.positions["player"] = (0, 64, 0)
        factory.positions[entity_id] = (1, 64, 0)
        factory.dimensions[entity_id] = 0
        factory.engine_types[entity_id] = identifier
        factory.entity_nbt[entity_id] = nbt
        return entity_id

    def inspect_entity(self, identifier, nbt):
        probe, factory = self.make_probe()
        entity_id = self.configure_entity(factory, identifier, nbt)
        result = probe.Inspect("player", {
            "request_id": 9,
            "kind": "Entity",
            "entity_id": entity_id,
        })
        return result, probe, factory

    def test_dropped_item_returns_actual_stack_after_entity_validation(self):
        probe, factory = self.make_probe()
        entity_id = self.configure_entity(factory, "minecraft:item", {})
        factory.item.GetDroppedItem.return_value = {
            "newItemName": "minecraft:diamond",
            "newAuxValue": 0,
            "count": 3,
        }
        result = probe.Inspect("player", {
            "request_id": 9, "kind": "Entity", "entity_id": entity_id,
        })
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["identifier"], "minecraft:item")
        self.assertEqual(result["dropped_item"]["newItemName"], "minecraft:diamond")
        self.assertEqual(result["dropped_item"]["count"], 3)
        factory.item.GetDroppedItem.assert_called_once_with(entity_id, True)
        self.now += 1.0
        factory.positions[entity_id] = (100, 64, 0)
        denied = probe.Inspect("player", {
            "request_id": 10, "kind": "Entity", "entity_id": entity_id,
        })
        self.assertEqual(denied["status"], "denied")
        self.assertEqual(factory.item.GetDroppedItem.call_count, 1)

    def inspect_block(self, identifier, block_data=None):
        probe, factory = self.make_probe()
        pos = (1, 64, 2)
        factory.positions["player"] = pos
        factory.blocks[pos] = {"name": identifier, "aux": 0}
        factory.block_states[pos] = {}
        factory.block_info.GetBlockEntityData.return_value = block_data
        result = probe.Inspect("player", {
            "request_id": 11,
            "kind": "Block",
            "pos": list(pos),
        })
        return result, probe, factory, pos

    def test_protocol_wraps_request_id_schema_and_errors(self):
        probe, factory = self.make_probe()
        self.assertEqual(probe.Inspect("player", None), {
            "status": "invalid",
            "request_id": 0,
            "schema": 1,
        })

        unavailable = self.probe_class(level_id="level", factory=None)
        self.assertEqual(unavailable.Inspect("player", {
            "request_id": 31,
            "kind": "Block",
        }), {
            "status": "error",
            "error": "server component factory unavailable",
            "request_id": 31,
            "schema": 1,
        })

        invalid = probe.Inspect("player", {
            "request_id": 32,
            "kind": "Unknown",
        })
        self.assertEqual(invalid["status"], "invalid")
        self.assertEqual(invalid["request_id"], 32)
        self.assertEqual(invalid["schema"], 1)

        self.now = 101.0
        probe._inspect_entity = Mock(side_effect=ValueError("bad entity"))
        wrapped = probe.Inspect("player", {
            "request_id": 33,
            "kind": "Entity",
            "entity_id": "entity",
        })
        self.assertEqual(wrapped, {
            "status": "error",
            "error": "bad entity",
            "request_id": 33,
            "schema": 1,
        })

    def test_throttle_is_per_player_and_release_reopens_it(self):
        probe, factory = self.make_probe()
        first = probe.Inspect("player", {"request_id": 1, "kind": "Unknown"})
        self.now += 0.079
        throttled = probe.Inspect(
            "player", {"request_id": 2, "kind": "Unknown"})
        other_player = probe.Inspect(
            "other", {"request_id": 3, "kind": "Unknown"})
        self.assertEqual(first["status"], "invalid")
        self.assertEqual(throttled, {
            "status": "throttled",
            "request_id": 2,
            "schema": 1,
        })
        self.assertEqual(other_player["status"], "invalid")
        probe.Release("player")
        self.assertNotIn("player", probe.last_request)
        released = probe.Inspect(
            "player", {"request_id": 4, "kind": "Unknown"})
        self.assertEqual(released["status"], "invalid")

    def test_entity_common_relations_growth_breeding_owner_and_chest(self):
        probe, factory = self.make_probe()
        entity_id = self.configure_entity(factory, "minecraft:llama", {
                "IsTamed": {"__value__": 1},
                "OwnerNew": {"__value__": 123},
                "TargetID": {"__value__": 789},
                "IsBaby": 1,
                "Age": -41,
                "BreedCooldown": 41,
                "Variant": 1,
                "Strength": 4,
                "ChestItems": [
                    nbt_item("minecraft:chest", 2),
                ],
            })
        factory.names["123"] = u"owner-123"
        factory.names["789"] = u"骷髅"
        result = probe.Inspect("player", {
            "request_id": 8,
            "kind": "Entity",
            "entity_id": entity_id,
        })
        self.assertEqual(result["status"], "ok")
        self.assertIn(u"成长剩余: 2秒", result["lines"])
        self.assertIn(u"仇恨目标: 骷髅", result["lines"])
        self.assertIn(u"主人: owner-123", result["lines"])
        self.assertIn(u"繁殖冷却: 2秒", result["lines"])
        self.assertIn(u"骑乘容器: 2 件", result["lines"])
        self.assertIn(u"品种: 白色", result["lines"])
        self.assertIn(u"强度: 4", result["lines"])
        self.assertEqual(result["items"][0]["newItemName"], "minecraft:chest")
        self.assertEqual(result["items"][0]["count"], 2)

    def test_owner_name_unwraps_owner_id(self):
        probe, factory = self.make_probe()
        entity_id = self.configure_entity(factory, "minecraft:wolf", {
            "IsTamed": True,
            "OwnerNew": {"__value__": 456},
        })
        factory.names["456"] = u"owner-456"
        result = probe._inspect_entity("player", {
            "kind": "Entity",
            "entity_id": entity_id,
        })
        self.assertIn(u"主人: owner-456", result["lines"])
        self.assertIn("456", factory.create_name_calls)

    def test_entity_variants(self):
        cases = (
            ("minecraft:cat", {"Variant": 10}, u"猫品种: Jellie"),
            ("minecraft:frog", {"Variant": 2}, u"品种: 白色"),
            ("minecraft:fox", {"Variant": 1}, u"品种: 雪狐"),
            ("minecraft:axolotl", {"Variant": 4}, u"品种: 蓝色"),
            (
                "minecraft:tropicalfish",
                {"Variant": 1, "MarkVariant": 5, "Color": 14, "Color2": 11},
                u"热带鱼: 红 陶鱼 蓝纹",
            ),
            (
                "minecraft:tropicalfish",
                {"Variant": 5, "MarkVariant": 5, "Color": 14, "Color2": 11},
                u"热带鱼: 红 多斑 蓝纹",
            ),
            ("minecraft:parrot", {"Variant": 3}, u"品种: 黄色"),
            (
                "minecraft:llama",
                {"Variant": 1, "Strength": 4},
                u"强度: 4",
            ),
            (
                "minecraft:trader_llama",
                {"Variant": 2, "Strength": 5},
                u"品种: 褐色",
            ),
            ("minecraft:panda", {"Variant": 4}, u"类型: 棕色"),
            ("minecraft:rabbit", {"Variant": 5}, u"品种: 棕白色"),
            ("minecraft:wolf", {"Variant": 8}, u"狼品种: 森林狼"),
        )
        for identifier, nbt, expected in cases:
            with self.subTest(identifier=identifier):
                probe, factory = self.make_probe()
                lines = []
                items = []
                probe._entity_specific(
                    "player", "entity", identifier, nbt, lines, items, [])
                self.assertIn(expected, lines)

        probe, factory = self.make_probe()
        lines = []
        probe._entity_specific(
            "player", "entity", "minecraft:cat", {}, lines, [], [])
        self.assertIn(u"猫品种: 未知", lines)

    def test_special_entity_states(self):
        cases = (
            ("minecraft:pufferfish", {"Variant": 2}, u"河豚膨胀值: 100%"),
            ("minecraft:bee", {"MarkVariant": 1}, u"蜜蜂: 即将死亡"),
            ("minecraft:sheep", {"Color": 15}, u"羊毛颜色: 黑"),
            ("minecraft:turtle", {"IsPregnant": 1}, u"海龟: 即将产蛋"),
            (
                "minecraft:goat",
                {"Variant": 1, "GoatHornCount": 1},
                u"山羊: 尖叫山羊、缺角",
            ),
            ("minecraft:slime", {"Size": 2}, u"体型: 中 (2)"),
            ("minecraft:magma_cube", {"Size": 4}, u"体型: 大 (4)"),
            (
                "minecraft:warden",
                {"Nuisances": [{"Anger": {"__value__": 150}}]},
                u"愤怒值: 100%",
            ),
            (
                "minecraft:chicken",
                {"entries": [{"SpawnTimer": 40}]},
                u"产蛋冷却: 2秒",
            ),
        )
        for identifier, nbt, expected in cases:
            with self.subTest(identifier=identifier):
                probe, factory = self.make_probe()
                lines = []
                items = []
                probe._entity_specific(
                    "player", "entity", identifier, nbt, lines, items, [])
                self.assertIn(expected, lines)

    def test_horse_stats_variant_and_armor(self):
        probe, factory = self.make_probe()
        factory.item_basics["minecraft:diamond_horse_armor"] = {
            "itemName": u"钻石马铠",
        }
        lines = []
        items = []
        probe._entity_specific("player", "entity", "minecraft:horse", {
            "Variant": 6,
            "MarkVariant": 2,
            "Attributes": [
                {"Name": "minecraft:movement", "Current": 0.1669297963},
                {"Name": "minecraft:horse.jump_strength", "Current": 0.5},
            ],
            "Armor": [nbt_item("minecraft:diamond_horse_armor")],
        }, lines, items, [])
        self.assertIn(u"马移动速度: 7.18", lines)
        self.assertIn(u"马跳跃高度: 1.62", lines)
        self.assertIn(u"马品种: 深褐色白条纹", lines)
        self.assertIn(u"马铠: 钻石马铠", lines)
        self.assertEqual(items[0]["newItemName"],
                         "minecraft:diamond_horse_armor")

    def test_horse_and_wolf_armor_accept_bedrock_equipment_shapes(self):
        probe, factory = self.make_probe()
        factory.item_basics["minecraft:iron_horse_armor"] = {
            "itemName": u"铁马铠",
        }
        lines = []
        items = []
        probe._horse_details({
            "body_armor_item": nbt_item("minecraft:iron_horse_armor"),
        }, lines, items)
        self.assertIn(u"马铠: 铁马铠", lines)
        self.assertEqual(items[0]["newItemName"], "minecraft:iron_horse_armor")

        factory.item_basics["minecraft:wolf_armor"] = {
            "itemName": u"狼铠",
            "maxDurability": 64,
        }
        lines = []
        items = []
        probe._wolf_armor({
            "ArmorItem": nbt_item(
                "minecraft:wolf_armor", tag={"Damage": 8}),
        }, lines, items)
        self.assertIn(u"狼铠耐久: 56/64", lines)
        self.assertEqual(items[0]["newItemName"], "minecraft:wolf_armor")

    def test_wolf_armor_durability_uses_tag_damage(self):
        probe, factory = self.make_probe()
        factory.item_basics["minecraft:wolf_armor"] = {
            "itemName": u"狼铠",
            "maxDurability": 64,
        }
        lines = []
        items = []
        probe._entity_specific("player", "entity", "minecraft:wolf", {
            "Variant": 0,
            "Armor": [
                nbt_item(
                    "minecraft:wolf_armor",
                    tag={"Damage": {"__value__": 10}},
                ),
            ],
        }, lines, items, [])
        self.assertIn(u"狼铠耐久: 54/64", lines)
        self.assertEqual(items[0]["userData"]["Damage"]["__value__"], 10)

    def test_copper_golem_properties_and_held_item(self):
        probe, factory = self.make_probe()
        lines = []
        items = []
        probe._entity_specific(
            "player", "entity", "minecraft:copper_golem", {
                "properties": {
                    "__value__": {
                        "minecraft:oxidation_level": {
                            "__value__": "exposed",
                        },
                        "minecraft:is_waxed": {"__value__": 1},
                    },
                },
                "Mainhand": [
                    nbt_item("minecraft:poppy", 3),
                ],
            }, lines, items, [])
        self.assertIn(u"铜傀儡氧化阶段: 斑驳", lines)
        self.assertIn(u"铜傀儡: 已打蜡", lines)
        self.assertIn(u"手持: minecraft:poppy ×3", lines)
        self.assertEqual(items[0]["newItemName"], "minecraft:poppy")
        self.assertEqual(items[0]["count"], 3)

    def test_villager_trades_limit_flags_and_level_filter(self):
        probe, factory = self.make_probe()
        recipes = [
            {
                "tier": 2,
                "buyA": nbt_item("minecraft:emerald"),
                "sell": nbt_item("minecraft:torch", 8),
                "locked": 1,
            },
            {
                "tier": 1,
                "buyA": nbt_item("minecraft:wheat", 20),
                "sell": nbt_item("minecraft:emerald"),
                "uses": 3,
                "maxUses": 3,
            },
        ]
        for index in range(11):
            recipes.append({
                "tier": 1,
                "buyA": nbt_item("minecraft:emerald"),
                "sell": nbt_item("minecraft:carrot", index + 1),
            })
        recipes.append({
            "tier": 4,
            "buyA": nbt_item("minecraft:emerald"),
            "sell": nbt_item("minecraft:diamond"),
        })
        nbt = {
            "PreferredProfession": "farmer",
            "TradeExperience": 15,
            "Offers": {
                "TierExpRequirements": [
                    {"0": 0},
                    {"1": 10},
                    {"2": 50},
                ],
                "Recipes": recipes,
            },
        }
        lines = []
        trades = []
        probe._villager_details("minecraft:villager_v2", nbt, lines, trades)
        self.assertIn(u"职业: 农民 / 学徒", lines)
        self.assertEqual(len(trades), 10)
        self.assertTrue(trades[0]["next_level"])
        self.assertTrue(trades[1]["exhausted"])
        self.assertIn(u"[已达上限]", trades[1]["text"])
        self.assertEqual(trades[0]["tier"], 2)
        self.assertTrue(all(trade["tier"] <= 2 for trade in trades))

    def test_armor_stand_equipment_becomes_item_section(self):
        result, probe, factory = self.inspect_entity(
            "minecraft:armor_stand", {
                "Armor": [nbt_item("minecraft:diamond_helmet")],
                "Mainhand": [nbt_item("minecraft:stick")],
                "Offhand": [nbt_item("minecraft:shield")],
            })
        self.assertIn(u"头盔: minecraft:diamond_helmet", result["lines"])
        self.assertIn(u"主手: minecraft:stick", result["lines"])
        self.assertIn(u"副手: minecraft:shield", result["lines"])
        self.assertEqual(
            [item["newItemName"] for item in result["items"]],
            ["minecraft:diamond_helmet", "minecraft:stick",
             "minecraft:shield"])
        self.assertEqual(result["sections"][0]["title"], u"物品")

    def test_block_item_quality_is_preserved_and_block_entity_gate(self):
        probe, factory = self.make_probe()
        pos = (1, 64, 2)
        factory.positions["player"] = pos
        factory.blocks[pos] = {"name": "minecraft:smoker", "aux": 0}
        factory.block_states[pos] = {}
        factory.block_item_info = {
            "newItemName": "minecraft:smoker",
            "newAuxValue": 0,
            "count": 1,
            "quality": {"name": u"史诗", "color": [1, 0, 0, 1]},
        }
        factory.block_info.GetBlockEntityData.return_value = {
            "id": "Smoker",
            "CookTime": 50,
            "Items": [
                nbt_item("minecraft:beef", slot=0),
                nbt_item("minecraft:coal", slot=1),
            ],
        }
        result = probe.Inspect("player", {
            "request_id": 12,
            "kind": "Block",
            "pos": list(pos),
        })
        self.assertEqual(result["item"]["quality"],
                         {"name": u"史诗", "color": [1, 0, 0, 1]})
        factory.block_info.GetBlockEntityData.assert_called_once_with(0, pos)
        self.assertTrue(probe._may_have_block_entity("minecraft:smoker"))
        self.assertTrue(probe._may_have_block_entity("minecraft:item_frame"))
        self.assertTrue(probe._may_have_block_entity(
            "minecraft:undyed_shulker_box"))
        self.assertTrue(probe._may_have_block_entity("rcm:test_container"))
        self.assertTrue(probe._may_have_block_entity("tconstruct:smeltery"))
        self.assertFalse(probe._may_have_block_entity("minecraft:stone"))

    def test_shulker_box_reads_items_and_reports_stack_quantity(self):
        result, probe, factory, pos = self.inspect_block(
            "minecraft:undyed_shulker_box", {
                "id": "ShulkerBox",
                "Items": [
                    nbt_item("minecraft:diamond", 2, slot=0),
                    nbt_item("minecraft:diamond", 3, slot=1),
                ],
            })
        factory.block_info.GetBlockEntityData.assert_called_once_with(0, pos)
        self.assertEqual(result["items"][0]["count"], 5)
        self.assertEqual(result["item_count"], 5)
        self.assertEqual(result["item_groups"], 1)
        self.assertEqual(result["container"]["size"], 27)
        self.assertEqual(
            [entry["slot"] for entry in result["container"]["slots"]],
            [0, 1])

    def test_empty_chest_and_distinct_slots_are_preserved(self):
        empty, probe, factory, pos = self.inspect_block(
            "minecraft:chest", {"id": "Chest", "Items": []})
        self.assertEqual(empty["container"], {"size": 27, "slots": []})
        factory.block_info.GetBlockEntityData.return_value = {
            "id": "Chest",
            "Items": [
                nbt_item("minecraft:emerald", 1, slot=8),
                nbt_item("minecraft:emerald", 2, slot=17),
                nbt_item("minecraft:diamond", 1, slot=99),
            ],
        }
        self.now += 1.0
        filled = probe.Inspect("player", {
            "request_id": 12, "kind": "Block", "pos": list(pos)})
        self.assertEqual(
            [entry["slot"] for entry in filled["container"]["slots"]],
            [8, 17])
        self.assertEqual(filled["items"][0]["count"], 3)

    def test_double_chest_adds_second_half_without_merging_slots(self):
        probe, factory = self.make_probe()
        pos, pair = (1, 64, 2), (2, 64, 2)
        factory.positions["player"] = pos
        factory.blocks[pos] = {"name": "minecraft:chest", "aux": 0}
        factory.block_states[pos] = {}
        factory.block_info.GetBlockEntityData.side_effect = (
            lambda dimension, requested: {
                pos: {"id": "Chest", "pairlead": 1, "pairx": 2, "pairz": 2,
                      "Items": [nbt_item("minecraft:apple", slot=0)]},
                pair: {"id": "Chest", "Items": [
                    nbt_item("minecraft:apple", slot=0)]},
            }.get(requested))
        result = probe.Inspect("player", {
            "request_id": 13, "kind": "Block", "pos": list(pos)})
        self.assertEqual(result["container"]["size"], 54)
        self.assertEqual(
            [entry["slot"] for entry in result["container"]["slots"]],
            [0, 27])

    def test_non_container_block_has_no_container_grid(self):
        result, probe, factory, pos = self.inspect_block(
            "minecraft:grass_block")
        self.assertIsNone(result["container"])

    def test_wrapped_rcm_ex_data_reads_items_through_full_inspect(self):
        result, probe, factory, pos = self.inspect_block(
            "rcm:test_container", {
                "id": "Chest",
                "exData": {
                    "__value__": {
                        "rcm_container_itemlist_chest_grid": [
                            nbt_item("minecraft:redstone", 12),
                        ],
                    },
                },
            })
        factory.block_info.GetBlockEntityData.assert_called_once_with(0, pos)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["items"][0]["newItemName"],
                         "minecraft:redstone")
        self.assertEqual(result["items"][0]["count"], 12)
        self.assertEqual(result["item_count"], 12)
        self.assertEqual(result["item_groups"], 1)

    def test_wrapped_enchant_data_sets_renderer_glint(self):
        probe, factory = self.make_probe()
        decorated = probe._decorate_item({
            "newItemName": "minecraft:diamond_pickaxe",
            "newAuxValue": 0,
            "count": 1,
            "userData": {
                "__value__": {
                    "enchantData": {"__value__": [[9, 3]]},
                },
            },
        })
        self.assertTrue(decorated["enchanted"])
        empty = probe._decorate_item({
            "newItemName": "minecraft:diamond_pickaxe",
            "newAuxValue": 0,
            "count": 1,
            "enchantData": {"__value__": []},
        })
        self.assertFalse(empty["enchanted"])

    def test_key_block_states_are_formatted(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:comparator", {
                "open_bit": 1,
                "fill_level": 3,
                "cauldron_liquid": "lava",
                "ominous": 1,
                "output_subtract_bit": 1,
                "turtle_egg_count": "three_egg",
                "cracked_state": "max_cracked",
                "trial_spawner_state": "waiting_for_players",
                "vault_state": "ejecting",
                "honey_level": 5,
                "update_bit": 1,
                "stability": 2,
                "rehydration_level": 3,
                "minecraft:stage": 4,
                "custom:facing": "north",
            }, {"id": "Chest", "Items": []})
        expected = (
            u"开关: 是",
            u"液体余量: 50%",
            u"炼药锅液体: 熔岩",
            u"不祥变种",
            u"比较器: 减法模式",
            u"海龟蛋: 3",
            u"龟蛋开裂: 即将出壳",
            u"试炼状态: 等待玩家",
            u"宝库状态: 生成奖励中",
            u"储蜜量: 5/5",
            u"内容: 有",
            u"脚手架稳定性: 2",
            u"浸润进度: 3",
            u"成长阶段: 4/7",
            u"custom:facing: north",
        )
        for line in expected:
            self.assertIn(line, lines)
        self.assertEqual(items, [])
        self.assertEqual(sections, [])

    def test_generic_block_states_are_sorted_and_not_truncated(self):
        probe, factory = self.make_probe()
        states = {
            "custom:{:02}:state".format(index): index
            for index in reversed(range(20))
        }
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:test", states, None)
        expected = [
            u"custom:{:02}:state: {}".format(index, index)
            for index in range(20)
        ]
        self.assertEqual(lines, expected)

    def test_chest_and_large_chest_merge_both_halves(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:chest", {}, {
                "id": {"__value__": "Chest"},
                "Items": [nbt_item("minecraft:redstone", 3)],
            })
        factory.block_info.GetBlockEntityData.assert_not_called()

        second = {
            "id": "Chest",
            "Items": [nbt_item("minecraft:gold_ingot", 2)],
        }
        factory.block_info.GetBlockEntityData.return_value = second
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:chest", {}, {
                "id": "Chest",
                "pairlead": 1,
                "pairx": 2,
                "pairz": 2,
                "Items": [nbt_item("minecraft:redstone", 3)],
            })
        factory.block_info.GetBlockEntityData.assert_called_once_with(
            0, (2, 64, 2))
        self.assertEqual(
            [item["newItemName"] for item in items],
            ["minecraft:redstone", "minecraft:gold_ingot"])
        self.assertEqual(sections[0]["title"], u"容器")

    def test_furnace_smoker_and_blast_furnace_order_and_progress(self):
        cases = (
            ("Furnace", 100, u"熔炉", u"烹饪进度: 50%"),
            ("Smoker", 50, u"烟熏炉", u"烹饪进度: 50%"),
            ("BlastFurnace", 25, u"高炉", u"烹饪进度: 25%"),
        )
        for entity_id, cook_time, title, progress in cases:
            with self.subTest(entity_id=entity_id):
                probe, factory = self.make_probe()
                lines, items, sections = probe._block_details(
                    "player", 0, (1, 64, 2), "minecraft:furnace", {}, {
                        "id": entity_id,
                        "CookTime": cook_time,
                        "Items": [
                            nbt_item("minecraft:stone", slot=2),
                            nbt_item("minecraft:iron_ore", slot=0),
                            nbt_item("minecraft:coal", slot=1),
                        ],
                    })
                self.assertIn(progress, lines)
                self.assertEqual(
                    [item["newItemName"] for item in items],
                    ["minecraft:iron_ore", "minecraft:coal",
                     "minecraft:stone"])
                self.assertEqual(sections[0]["title"], title)

    def test_brewing_cauldron_and_campfire_details(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:brewing_stand", {}, {
                "__value__": {
                    "id": "BrewingStand",
                    "FuelAmount": 10,
                    "CookTime": 100,
                    "Items": [nbt_item("minecraft:potion", slot=0)],
                },
            })
        self.assertIn(u"能量: 50%", lines)
        self.assertIn(u"酿造进度: 75%", lines)
        self.assertEqual(sections[0]["title"], u"酿造台")

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:brewing_stand", {}, {
                "id": "BrewingStand",
                "FuelAmount": 0,
                "CookTime": 0,
                "Items": [],
            })
        self.assertIn(u"能量: 0%", lines)
        self.assertFalse(any(u"酿造进度" in line for line in lines))

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:cauldron", {
                "fill_level": 3,
                "cauldron_liquid": "water",
            }, {
                "id": "Cauldron",
                "PotionId": 28,
                "PotionType": 2,
                "CustomColor": {"__value__": 0xABCDEF},
            })
        self.assertIn(u"炼药锅药水: 再生 / 滞留", lines)
        self.assertIn(u"药水颜色: #ABCDEF", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:campfire", {}, {
                "id": "Campfire",
                "Item1": nbt_item("minecraft:porkchop"),
                "ItemTime1": 200,
            })
        self.assertIn(u"营火", [section["title"] for section in sections])
        self.assertIn(u"剩余 19秒", u"".join(lines))

    def test_trial_spawner_mob_spawner_and_vault_status(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "10", 0, (1, 64, 2), "minecraft:trial_spawner", {
                "trial_spawner_state": 0,
            }, None)
        self.assertIn(u"试炼状态: 可进行试炼", lines)

        lines, items, sections = probe._block_details(
            "10", 0, (1, 64, 2), "minecraft:trial_spawner", {
                "trial_spawner_state": "cooldown",
            }, {
                "id": "TrialSpawner",
                "spawn_data": {"TypeId": "minecraft:breeze"},
                "cooldown_end_at": 400,
                "current_mobs": ["one", "two"],
                "normal_config": {
                    "simultaneous_mobs": 3,
                    "total_mobs": 12,
                    "ticks_between_spawn": 40,
                },
                "spawn_delay": 60,
            })
        self.assertIn(u"试炼生物: minecraft:breeze", lines)
        self.assertIn(u"试炼刷怪笼: 冷却中", lines)
        self.assertIn(u"剩余生物: 2", lines)
        self.assertIn(u"同时生成上限: 3", lines)
        self.assertIn(u"本轮总量: 12", lines)
        self.assertIn(u"生成间隔: 2秒", lines)
        self.assertIn(u"生成倒计时: 3秒", lines)
        self.assertIn(u"试炼状态: 冷却中", lines)

        lines, items, sections = probe._block_details(
            "10", 0, (1, 64, 2), "minecraft:trial_spawner", {
                "ominous": 0,
            }, {
                "id": "TrialSpawner",
                "normal_config": {"simultaneous_mobs": 3},
                "ominous_config": {"simultaneous_mobs": 8},
            })
        self.assertIn(u"同时生成上限: 3", lines)
        self.assertNotIn(u"同时生成上限: 8", lines)

        lines, items, sections = probe._block_details(
            "10", 0, (1, 64, 2), "minecraft:trial_spawner", {
                "ominous": 1,
            }, {
                "id": "TrialSpawner",
                "normal_config": {"simultaneous_mobs": 3},
                "ominous_config": {"simultaneous_mobs": 8},
            })
        self.assertIn(u"同时生成上限: 8", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:mob_spawner", {}, {
                "id": "MobSpawner",
                "EntityIdentifier": "minecraft:zombie",
                "Delay": 40,
                "MaxNearbyEntities": 8,
                "SpawnRange": 4,
                "RequiredPlayerRange": 16,
            })
        self.assertIn(u"刷怪生物: minecraft:zombie", lines)
        self.assertIn(u"生成冷却: 2秒", lines)
        self.assertIn(u"附近实体上限: 8", lines)
        self.assertIn(u"生成范围: 4格", lines)
        self.assertIn(u"玩家触发范围: 16格", lines)

        lines, items, sections = probe._block_details(
            "10", 0, (1, 64, 2), "minecraft:vault", {}, {
                "id": "Vault",
                "data": {
                    "rewarded_players": [7, {"__value__": 10}],
                },
            })
        self.assertIn(u"宝库: 已领取", lines)

        lines, items, sections = probe._block_details(
            "10", 0, (1, 64, 2), "minecraft:vault", {
                "vault_state": "inactive",
            }, {
                "id": "Vault",
                "data": {"rewarded_players": []},
            })
        self.assertNotIn(u"宝库: 可领取", lines)

        lines, items, sections = probe._block_details(
            "10", 0, (1, 64, 2), "minecraft:vault", {
                "vault_state": "active",
            }, {
                "id": "Vault",
                "data": {"rewarded_players": []},
            })
        self.assertIn(u"宝库: 可领取", lines)

        lines, items, sections = probe._block_details(
            "10", 0, (1, 64, 2), "minecraft:vault", {}, {
                "id": "Vault",
                "data": {
                    "__value__": {
                        "rewarded_players": {
                            "__value__": [7, 10],
                        },
                    },
                },
            })
        self.assertIn(u"宝库: 已领取", lines)

    def test_lectern_exposes_book_title_current_page_and_item(self):
        result, probe, factory, pos = self.inspect_block(
            "minecraft:lectern", {
                "id": "Lectern",
                "Book": nbt_item("minecraft:written_book", tag={
                    "title": {"__value__": u"旅行日志"},
                    "pages": {"__value__": [u"第一页", u"第二页"]},
                }),
                "Page": 1,
            })
        factory.block_info.GetBlockEntityData.assert_called_once_with(0, pos)
        self.assertIn(u"讲台书: 旅行日志 · 页码 2/2", result["lines"])
        self.assertIn(u"当前页: 第二页", result["lines"])
        self.assertEqual(result["items"][0]["newItemName"],
                         "minecraft:written_book")
        self.assertEqual(result["sections"][0]["title"], u"讲台")

    def test_block_tools_cover_required_tier_tags_and_held_item(self):
        probe, factory = self.make_probe()
        identifier = "minecraft:test_ore"
        factory.block_basics[identifier] = {
            "destroyTime": 3.0,
            "tier": {"digger": 1, "level": 2},
        }
        factory.block_tags[identifier] = ["needs_diamond_tool"]
        factory.item.GetEntityItem.return_value = {
            "newItemName": "minecraft:diamond_pickaxe",
        }
        factory.item_basics["minecraft:diamond_pickaxe"] = {
            "itemType": "pickaxe",
            "itemTierLevel": 3,
        }
        tools, required, suitable = probe._block_tools("player", identifier)
        self.assertEqual(required, 3)
        self.assertEqual([item["newItemName"] for item in tools], [
            "minecraft:diamond_pickaxe",
            "minecraft:netherite_pickaxe",
        ])
        self.assertTrue(suitable)

        factory.item.GetEntityItem.return_value = {
            "newItemName": "minecraft:iron_pickaxe",
        }
        factory.item_basics["minecraft:iron_pickaxe"] = {
            "itemType": "pickaxe",
            "itemTierLevel": 2,
        }
        tools, required, suitable = probe._block_tools("player", identifier)
        self.assertEqual(required, 3)
        self.assertFalse(suitable)

        factory.block_basics["minecraft:oak_leaves"] = {
            "destroyTime": 0.2,
            "tier": {},
        }
        factory.item.GetEntityItem.return_value = {
            "newItemName": "minecraft:shears",
        }
        factory.item_basics["minecraft:shears"] = {
            "itemType": "shears",
            "itemTierLevel": 0,
        }
        tools, required, suitable = probe._block_tools(
            "player", "minecraft:oak_leaves")
        self.assertEqual(
            [item["newItemName"] for item in tools], ["minecraft:shears"])
        self.assertTrue(suitable)

    def test_block_tools_use_real_bedrock_tier_destructible_tags(self):
        cases = (
            ("minecraft:coal_ore", 0, (
                "minecraft:is_pickaxe_item_destructible",
                "iron_pick_diggable", "diamond_pick_diggable"),
             ["minecraft:wooden_pickaxe", "minecraft:stone_pickaxe",
              "minecraft:iron_pickaxe", "minecraft:diamond_pickaxe",
              "minecraft:netherite_pickaxe"]),
            ("minecraft:iron_ore", 1, (
                "minecraft:is_pickaxe_item_destructible",
                "minecraft:stone_tier_destructible"),
             ["minecraft:stone_pickaxe", "minecraft:iron_pickaxe",
              "minecraft:diamond_pickaxe", "minecraft:netherite_pickaxe"]),
            ("minecraft:diamond_ore", 2, (
                "minecraft:is_pickaxe_item_destructible",
                "minecraft:iron_tier_destructible"),
             ["minecraft:iron_pickaxe", "minecraft:diamond_pickaxe",
              "minecraft:netherite_pickaxe"]),
            ("minecraft:obsidian", 3, (
                "minecraft:is_pickaxe_item_destructible",
                "minecraft:diamond_tier_destructible"),
             ["minecraft:diamond_pickaxe",
              "minecraft:netherite_pickaxe"]),
        )
        for identifier, required, tags, expected_tools in cases:
            with self.subTest(identifier=identifier):
                probe, factory = self.make_probe()
                factory.block_basics[identifier] = {
                    "destroyTime": 3.0,
                    "tier": None,
                }
                factory.block_tags[identifier] = list(tags)
                factory.item.GetEntityItem.return_value = {
                    "newItemName": "minecraft:diamond_pickaxe",
                }
                factory.item_basics["minecraft:diamond_pickaxe"] = {
                    "itemType": "pickaxe",
                    "itemTierLevel": 3,
                }
                tools, actual_required, suitable = probe._block_tools(
                    "player", identifier)
                self.assertEqual(actual_required, required)
                self.assertEqual(
                    [item["newItemName"] for item in tools],
                    expected_tools)
                self.assertTrue(suitable)

    def test_block_tools_cover_axe_shovel_hoe_sword_and_no_tool(self):
        cases = (
            (
                "minecraft:test_shovel", {"digger": 0, "level": 0}, [],
                "minecraft:stone_shovel", "shovel", 1,
                ["minecraft:wooden_shovel", "minecraft:stone_shovel",
                 "minecraft:iron_shovel", "minecraft:diamond_shovel",
                 "minecraft:netherite_shovel"],
            ),
            (
                "minecraft:test_axe", {"digger": 2, "level": 0}, [],
                "minecraft:stone_axe", "axe", 1,
                ["minecraft:wooden_axe", "minecraft:stone_axe",
                 "minecraft:iron_axe", "minecraft:diamond_axe",
                 "minecraft:netherite_axe"],
            ),
            (
                "minecraft:test_hoe", {"digger": 3, "level": 0}, [],
                "minecraft:stone_hoe", "hoe", 1,
                ["minecraft:wooden_hoe", "minecraft:stone_hoe",
                 "minecraft:iron_hoe", "minecraft:diamond_hoe",
                 "minecraft:netherite_hoe"],
            ),
            (
                "minecraft:test_sword", {}, [
                    "minecraft:is_sword_item_destructible"],
                "minecraft:wooden_sword", "sword", 0,
                ["minecraft:wooden_sword"],
            ),
        )
        for (identifier, tier, tags, held_name, held_type, held_level,
             expected_tools) in cases:
            with self.subTest(identifier=identifier):
                probe, factory = self.make_probe()
                factory.block_basics[identifier] = {
                    "destroyTime": 1.0,
                    "tier": tier,
                }
                factory.block_tags[identifier] = list(tags)
                factory.item.GetEntityItem.return_value = {
                    "newItemName": held_name,
                }
                factory.item_basics[held_name] = {
                    "itemType": held_type,
                    "itemTierLevel": held_level,
                }

                tools, required, suitable = probe._block_tools(
                    "player", identifier)
                self.assertEqual(required, 0)
                self.assertEqual(
                    [item["newItemName"] for item in tools],
                    expected_tools)
                self.assertTrue(suitable)

                factory.item.GetEntityItem.return_value = {
                    "newItemName": "minecraft:stone_pickaxe",
                }
                factory.item_basics["minecraft:stone_pickaxe"] = {
                    "itemType": "pickaxe",
                    "itemTierLevel": 1,
                }
                tools, required, suitable = probe._block_tools(
                    "player", identifier)
                self.assertEqual(
                    [item["newItemName"] for item in tools],
                    expected_tools)
                self.assertFalse(suitable)

        probe, factory = self.make_probe()
        identifier = "minecraft:test_no_tool"
        factory.block_basics[identifier] = {
            "destroyTime": 1.0,
            "tier": {},
        }
        factory.block_tags[identifier] = []
        factory.item.GetEntityItem.return_value = None
        tools, required, suitable = probe._block_tools(
            "player", identifier)
        self.assertEqual(tools, [])
        self.assertEqual(required, 0)
        self.assertTrue(suitable)

    def test_flower_pot_decorated_pot_item_frame_and_jukebox(self):
        cases = (
            ("FlowerPot", {
                "PlantBlock": {"name": "minecraft:oak_sapling", "val": 2},
            }, "minecraft:oak_sapling"),
            ("DecoratedPot", {
                "item": {"__value__": nbt_item("minecraft:brick", 2)},
            }, "minecraft:brick"),
            ("ItemFrame", {
                "Item": nbt_item("minecraft:painting"),
            }, "minecraft:painting"),
            ("GlowItemFrame", {
                "Item": nbt_item("minecraft:glow_ink_sac"),
            }, "minecraft:glow_ink_sac"),
            ("Jukebox", {
                "RecordItem": nbt_item("minecraft:music_disc_cat"),
            }, "minecraft:music_disc_cat"),
        )
        for entity_id, body, item_name in cases:
            with self.subTest(entity_id=entity_id):
                probe, factory = self.make_probe()
                body["id"] = entity_id
                lines, items, sections = probe._block_details(
                    "player", 0, (1, 64, 2), "minecraft:test", {}, body)
                self.assertEqual(items[0]["newItemName"], item_name)
                self.assertEqual(sections[0]["title"], u"容器")

    def test_beehive_beacon_command_block_sign_and_conduit(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:beehive", {
                "honey_level": 3,
            }, {
                "id": "Beehive",
                "Occupants": ["bee1", "bee2"],
            })
        self.assertIn(u"蜜蜂数量: 2", lines)
        self.assertIn(u"储蜜量: 3/5", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:beacon", {}, {
                "id": "Beacon",
                "primary": 1,
                "secondary": 10,
            })
        self.assertIn(u"信标主效果: 速度 副效果: 生命恢复", lines)

        factory.game.GetPlayerGameType.return_value = 1
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:command_block", {}, {
                "id": "CommandBlock",
                "Command": "say private",
            })
        self.assertIn(u"命令: say private", lines)
        factory.game.GetPlayerGameType.return_value = 0
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:command_block", {}, {
                "id": "CommandBlock",
                "Command": "say private",
            })
        self.assertNotIn(u"命令: say private", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:oak_sign", {}, {
                "id": "Sign",
                "IsWaxed": 1,
            })
        self.assertIn(u"告示牌: 已涂蜡", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "minecraft:conduit", {}, {
                "id": "Conduit",
                "Active": 0,
            })
        self.assertIn(u"潮涌核心: 未激活", lines)

    def test_tinkers_compatibility_inputs_are_exposed(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "tconstruct:smeltery_controller", {}, {
                "id": "TinkersController",
                "exData": {
                    "liquid_data": {
                        "__value__": {
                            "liquid_type": u"熔融铁",
                            "liquid_num": {"__value__": 144},
                            "temperature": 800,
                        },
                    },
                    "mold_input": [nbt_item("minecraft:clay_ball", 2)],
                    "chest_items": [
                        {"newItemName": "minecraft:iron_ingot", "count": 3},
                    ],
                    "input_main": [nbt_item("minecraft:sand", 2)],
                },
            })
        self.assertIn(u"液体: 熔融铁 ×144", lines)
        self.assertIn(u"液体 temperature: 800", lines)
        self.assertEqual(
            [item["newItemName"] for item in items],
            ["minecraft:clay_ball", "minecraft:iron_ingot",
             "minecraft:sand"])

    def test_tinkers_single_item_and_more_chest_wrapped_items(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "tconstruct:casting_table", {}, {
                "id": "TinkersTable",
                "exData": {
                    "item_data_metal": {
                        "Name": {"__value__": "tconstruct:iron_ingot"},
                        "Count": {"__value__": 2},
                        "Damage": {"__value__": 3},
                    },
                    "items": [{
                        "item": {"__value__": "minecraft:diamond"},
                        "count": {"__value__": 64},
                        "data": {"__value__": 0},
                        "tag": None,
                    }],
                },
            })
        self.assertEqual(
            [(item["newItemName"], item.get("newAuxValue"), item["count"])
             for item in items],
            [("minecraft:diamond", 0, 64),
             ("tconstruct:iron_ingot", 3, 2)])

    def test_full_inspect_unwraps_compat_ex_data_container(self):
        cases = (
            ("tconstruct:casting_table", 1),
            ("rcm:test_container", 1),
            ("ss:ss_reward_chest", 1),
            ("sliver_x:test_container", 1),
            ("kaleidoscope_tavern:kaleidoscope_tavern_barrel", 2),
            ("more_chest:test", 1),
        )
        for identifier, count in cases:
            with self.subTest(identifier=identifier):
                result, probe, factory, pos = self.inspect_block(
                    identifier, {
                        "id": "Chest",
                        "exData": {
                            "__value__": {
                                "items": [{
                                    "item": {
                                        "__value__": "minecraft:diamond"},
                                    "count": {"__value__": count},
                                    "data": {"__value__": 0},
                                    "tag": None,
                                }],
                            },
                        },
                    })
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["item_count"], count)
                self.assertEqual(result["item_groups"], 1)
                self.assertEqual(
                    result["items"][0]["newItemName"], "minecraft:diamond")
                factory.block_info.GetBlockEntityData.assert_called_once_with(
                    0, pos)

    def test_common_mod_container_shapes_are_normalized(self):
        cases = (
            ({
                "rcm_container_itemlist_chest_grid": [{
                    "__type__": 8,
                    "__value__": json.dumps([{
                        "newItemName": "minecraft:redstone",
                        "newAuxValue": 0,
                        "count": 12,
                    }]),
                }],
            }, "minecraft:redstone", 12),
            ({
                "ss_reward_chest": {
                    "__value__": (
                        "[{'newItemName': 'minecraft:emerald', "
                        "'newAuxValue': 0, 'count': 3}]"),
                },
            }, "minecraft:emerald", 3),
            ({
                "_container_": {
                    "slots": {
                        "10": {"__value__": {
                            "newItemName": "minecraft:gold_ingot",
                            "count": 4,
                        }},
                        "0": {"__value__": {
                            "newItemName": "minecraft:apple",
                            "count": 2,
                        }},
                        "1": {"__value__": {"newItemName": "minecraft:air"}},
                    },
                },
            }, "minecraft:apple", 2, "minecraft:gold_ingot"),
            ({
                "items": [{
                    "item": {"__value__": "minecraft:coal"},
                    "count": {"__value__": 64},
                    "data": {"__value__": 0},
                    "tag": None,
                }],
            }, "minecraft:coal", 64),
        )
        for case in cases:
            ex_data = case[0]
            with self.subTest(ex_data=ex_data):
                probe, factory = self.make_probe()
                lines, items, sections = probe._block_details(
                    "player", 0, (1, 64, 2), "more_chest:test", {}, {
                        "id": "Chest",
                        "exData": ex_data,
                    })
                names = [item["newItemName"] for item in items]
                self.assertIn(case[1], names)
                first = next(item for item in items
                             if item["newItemName"] == case[1])
                self.assertEqual(first["count"], case[2])
                if len(case) > 3:
                    self.assertLess(names.index("minecraft:apple"),
                                    names.index(case[3]))
                self.assertNotIn("minecraft:air", names)

    def test_source_block_redirect_follows_absolute_then_relative_position(self):
        probe, factory = self.make_probe()
        second = {
            "id": "Container",
            "exData": {
                "ys_source_delta_pos": [
                    {"__value__": 1},
                    {"__value__": 0},
                    {"__value__": 0},
                ],
            },
        }
        final = {
            "id": "Container",
            "Items": [nbt_item("minecraft:emerald", 3)],
        }
        factory.block_info.GetBlockEntityData.side_effect = [second, final]
        position, data = probe._follow_source_block(0, (1, 64, 2), {
            "id": "Shell",
            "exData": {
                "ys_fill_source_pos": [
                    {"__value__": 2},
                    {"__value__": 64},
                    {"__value__": 2},
                ],
            },
        })
        self.assertEqual(position, (3, 64, 2))
        self.assertEqual(data, final)
        self.assertEqual(
            factory.block_info.GetBlockEntityData.call_args_list,
            [((0, (2, 64, 2)),), ((0, (3, 64, 2)),)])

    def test_full_inspect_redirects_supported_shell_to_source_container(self):
        probe, factory = self.make_probe()
        pos = (1, 64, 2)
        source_pos = (2, 64, 2)
        factory.positions["player"] = pos
        factory.blocks[pos] = {"name": "ppautomat2:shell", "aux": 0}
        factory.block_states[pos] = {}

        def block_entity(dimension, requested_pos):
            if requested_pos == pos:
                return {
                    "id": "Chest",
                    "exData": {
                        "ys_fill_source_pos": [
                            {"__value__": 2},
                            {"__value__": 64},
                            {"__value__": 2},
                        ],
                    },
                }
            if requested_pos == source_pos:
                return {
                    "id": "Chest",
                    "Items": [nbt_item("minecraft:diamond", 5)],
                }
            return None

        factory.block_info.GetBlockEntityData.side_effect = block_entity
        result = probe.Inspect("player", {
            "request_id": 14,
            "kind": "Block",
            "pos": list(pos),
        })
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["items"][0]["newItemName"], "minecraft:diamond")
        self.assertEqual(result["items"][0]["count"], 5)
        self.assertEqual(
            [call.args for call in
             factory.block_info.GetBlockEntityData.call_args_list],
            [(0, pos), (0, source_pos)])

    def test_tinkers_wrapped_plain_recipe_string_is_not_lost(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2), "tconstruct:smeltery_controller", {}, {
                "id": "TinkersController",
                "exData": {
                    "recipe_data": {"__value__": "casting_basin"},
                },
            })
        self.assertIn(u"菜谱数据: casting_basin", lines)

    def test_kaleidoscope_recipe_and_barrel_stages_are_formatted(self):
        probe, factory = self.make_probe()
        recipe = {
            "cooking_type": "pot",
            "ingredients": [
                {"__value__": {
                    "newItemName": "minecraft:carrot",
                    "newAuxValue": 0,
                    "count": 2,
                }},
            ],
            "result": {
                "item": {"__value__": "minecraft:mushroom_stew"},
                "count": {"__value__": 1},
            },
        }
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2),
            "kaleidoscope_cookery:recipe_item_has_recipe", {}, {
                "id": "RecipeBlock",
                "exData": {"recipe_data": {"__value__": recipe}},
            })
        self.assertIn(u"烹饪方式: 炒锅", lines)
        self.assertIn(u"配方原料: minecraft:carrot ×2", lines)
        self.assertIn(u"配方成品: minecraft:mushroom_stew", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2),
            "kaleidoscope_cookery:recipe_item_has_recipe", {}, {
                "id": "RecipeBlock",
                "exData": {"recipe_data": {
                    "__value__": json.dumps(recipe),
                }},
            })
        self.assertIn(u"烹饪方式: 炒锅", lines)
        self.assertIn(u"配方原料: minecraft:carrot ×2", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2),
            "kaleidoscope_tavern:kaleidoscope_tavern_barrel", {}, {
                "id": "Chest",
                "exData": {
                    "brew_day": {"__value__": 0},
                    "liquid_type": {"__value__": 2},
                    "liquid_count": {"__value__": 8},
                    "takeout_count": {"__value__": 0},
                    "minutes_record": {"__value__": 1},
                    "open": {"__value__": 0},
                },
            })
        self.assertIn(u"液体: 葡萄汁 ×8桶", lines)
        self.assertIn(u"顶盖: 关闭", lines)
        self.assertIn(u"开始酿造还需: 1分钟", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2),
            "kaleidoscope_tavern:kaleidoscope_tavern_barrel", {}, {
                "id": "Chest",
                "exData": {
                    "brew_day": {"__value__": 2},
                    "liquid_count": {"__value__": 8},
                    "takeout_count": {"__value__": 1},
                    "minutes_record": {"__value__": 4},
                    "output_type": {"__value__": "wine"},
                    "open": {"__value__": 1},
                },
            })
        self.assertIn(u"酒桶: 酿造中 · 第2天", lines)
        self.assertIn(u"当前: 劣质的葡萄酒 ×1瓶", lines)
        self.assertIn(u"距普通还需: 2分钟", lines)

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2),
            "kaleidoscope_tavern:kaleidoscope_tavern_barrel", {}, {
                "id": "Chest",
                "exData": {
                    "brew_day": 0,
                    "liquid_count": 0,
                },
            })
        self.assertEqual(lines, [u"酒桶: 空"])

        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2),
            "kaleidoscope_tavern:kaleidoscope_tavern_barrel", {}, {
                "id": "Chest",
                "exData": {
                    "brew_day": 6,
                    "output_type": "wine",
                    "takeout_count": 4,
                },
            })
        self.assertIn(u"当前: 典藏的葡萄酒 ×4瓶", lines)
        self.assertFalse(any(line.startswith(u"距") for line in lines))

    def test_kaleidoscope_compatibility_and_side_barrel_redirect(self):
        probe, factory = self.make_probe()
        lines, items, sections = probe._block_details(
            "player", 0, (1, 64, 2),
            "kaleidoscope_tavern:kaleidoscope_tavern_side_barrel", {}, {
                "id": "Chest",
                "exData": {
                    "brew_day": 2,
                    "liquid_count": 8,
                    "takeout_count": 1,
                    "minutes_record": 120,
                    "open": {"__value__": 1},
                },
            })
        self.assertIn(u"酒桶: 酿造中 · 第2天", lines)
        self.assertIn(u"当前: 劣质的未知 ×1瓶", lines)

        position, identifier = probe._redirect_kaleidoscope_barrel(
            (10, 70, 5), {
                "kaleidoscope_tavern:layer": 2,
                "kaleidoscope_tavern:index": 8,
            })
        self.assertEqual(position, (9, 68, 4))
        self.assertEqual(
            identifier,
            "kaleidoscope_tavern:kaleidoscope_tavern_barrel")


if __name__ == "__main__":
    unittest.main(verbosity=2)
