"""Quest slots used by the room, split, keyed gate and treasure scripts."""

import chain_fixture
import generator_fixture

SLOTS = generator_fixture.SLOTS + (
    (1797, b"dungeoneventdifficulties", 0),
    (1743, b"currentgateroomx", 1),
    (1744, b"currentgateroomy", 1),
    (1745, b"currentgateroomsizex", 1),
    (1746, b"currentgateroomsizey", 1),
    (1778, b"currentoutpostdifficulty", 1),
    (1779, b"ini_outpost_easy_bronze", 1),
    (1780, b"ini_outpost_easy_iron", 1),
    (1781, b"ini_outpost_easy_silver", 1),
    (1782, b"ini_outpost_easy_gold", 1),
    (1783, b"ini_outpost_normal_bronze", 1),
    (1784, b"ini_outpost_normal_iron", 1),
    (1785, b"ini_outpost_normal_silver", 1),
    (1786, b"ini_outpost_normal_gold", 1),
    (1787, b"ini_outpost_hard_bronze", 1),
    (1788, b"ini_outpost_hard_iron", 1),
    (1789, b"ini_outpost_hard_silver", 1),
    (1790, b"ini_outpost_hard_gold", 1),
    (1820, b"ini_outpost_iron_enemies_min", 1),
    (1821, b"ini_outpost_iron_enemies_max", 1),
    (1822, b"ini_outpost_bronze_enemies_min", 1),
    (1823, b"ini_outpost_bronze_enemies_max", 1),
    (1824, b"ini_outpost_silver_enemies_min", 1),
    (1825, b"ini_outpost_silver_enemies_max", 1),
    (1826, b"ini_outpost_gold_enemies_min", 1),
    (1827, b"ini_outpost_gold_enemies_max", 1),
    (1905, b"ini_outpost_deco_clutter_treasure", 1),
)


def check_slots(parts):
    chain_fixture.check_slots(parts, SLOTS)
