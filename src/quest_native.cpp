#include "quest_native.hpp"
#include "native_fields.hpp"
#include <cstring>
#include <ostream>

namespace bridge::native {
namespace {
static_assert(sizeof(void *) == 8 && sizeof(double) == 8);
constexpr Word mapSlot = chain::slots[0], eventSlot = chain::slots[2];
constexpr Word chainMax = 1819, generatorMax = 1828, roomsMax = 1905;
constexpr std::array slotNames{"dungeonmap",
                               "dungeonmapheight",
                               "dungeonmapevent",
                               "tunnelx",
                               "tunnely",
                               "tunneldirection",
                               "roomx",
                               "roomy",
                               "roomdirection",
                               "ini_outpost_tunnel_alcove",
                               "id_dungeon_alcove",
                               "id_dungeon_empty",
                               "id_dungeon_alcove_secret",
                               "outposttileid",
                               "outposttileangle",
                               "outposttileheight",
                               "dungeongates",
                               "outpoststatic",
                               "outpoststaticchance",
                               "ini_debug",
                               "tunneldiggers",
                               "ini_outpost_tiles_total_min",
                               "ini_outpost_tiles_total_max",
                               "currenttilestotal",
                               "currenttilesnoroom",
                               "ini_outpost_tunnel_default_min",
                               "ini_outpost_tunnel_room",
                               "ini_outpost_tunnel_split",
                               "ini_outpost_tunnel_corner",
                               "ini_outpost_tunnel_stairs",
                               "ini_outpost_tunnel_distance",
                               "ini_outpost_tunnel_end_room",
                               "currentdungeongate",
                               "currentgatedigger",
                               "currentgatex",
                               "currentgatey",
                               "currentgateactivatorx",
                               "currentgateactivatory",
                               "currentgatestatus",
                               "id_dungeon_door",
                               "id_dungeon_teleporter_blue",
                               "id_dungeon_teleporter_marker",
                               "id_dungeon_teleporter_red",
                               "id_dungeon_gate",
                               "id_dungeon_lever",
                               "id_dungeon_keyhole_bronze",
                               "id_dungeon_keyhole_iron",
                               "id_dungeon_keyhole_silver",
                               "id_dungeon_keyhole_gold",
                               "ini_outpost_levels_max",
                               "currentdungeonlevel",
                               "ini_outpost_tunnel_new_extended",
                               "currentgateplatex",
                               "currentgateplatey",
                               "id_dungeon_plate",
                               "id_dungeon_actor",
                               "id_dungeon_treasure_bronze",
                               "id_dungeon_treasure_iron",
                               "id_dungeon_treasure_silver",
                               "id_dungeon_treasure_gold",
                               "ini_outpost_tunnel_gate",
                               "id_dungeon_reserved",
                               "dungeondoorwaystotal",
                               "dungeoneventdifficulties",
                               "currentgateroomx",
                               "currentgateroomy",
                               "currentgateroomsizex",
                               "currentgateroomsizey",
                               "currentoutpostdifficulty",
                               "ini_outpost_easy_bronze",
                               "ini_outpost_easy_iron",
                               "ini_outpost_easy_silver",
                               "ini_outpost_easy_gold",
                               "ini_outpost_normal_bronze",
                               "ini_outpost_normal_iron",
                               "ini_outpost_normal_silver",
                               "ini_outpost_normal_gold",
                               "ini_outpost_hard_bronze",
                               "ini_outpost_hard_iron",
                               "ini_outpost_hard_silver",
                               "ini_outpost_hard_gold",
                               "ini_outpost_iron_enemies_min",
                               "ini_outpost_iron_enemies_max",
                               "ini_outpost_bronze_enemies_min",
                               "ini_outpost_bronze_enemies_max",
                               "ini_outpost_silver_enemies_min",
                               "ini_outpost_silver_enemies_max",
                               "ini_outpost_gold_enemies_min",
                               "ini_outpost_gold_enemies_max",
                               "ini_outpost_deco_clutter_treasure"};
static_assert(slotNames.size() == rooms::slots.size());
using Records = std::array<void *, rooms::slots.size()>;
constexpr char fileName[] = "OBScriptBridge.esp";
constexpr char questName[] = "OBScriptBridgeQuest";

// The plugin verifies the executable digest before registration. All offsets
// and their independent checks are documented in QUEST_NATIVE.md.
std::size_t schemaSize(Word highest) {
    switch (highest) {
    case eventSlot:
        return 2;
    case chainMax:
        return chain::slots.size();
    case generatorMax:
        return generator::slots.size();
    case roomsMax:
        return rooms::slots.size();
    default:
        throw Error("unexpected native quest maximum slot");
    }
}

std::size_t slotIndex(Word slot, std::size_t count) {
    if (count == 2) {
        require(slot == mapSlot || slot == eventSlot, "unexpected native quest slot");
        return slot == mapSlot ? 0 : 2;
    }
    // Lookup is constant-time even when revalidating all links on every read.
    static constexpr auto indices = [] {
        static_assert(rooms::slots.size() <= 255);
        std::array<std::uint8_t, roomsMax + 1> result{};
        for (std::size_t i = 0; i < rooms::slots.size(); ++i)
            result[rooms::slots[i]] = static_cast<std::uint8_t>(i + 1);
        return result;
    }();
    require(slot < indices.size() && indices[slot] && indices[slot] <= count,
            "unexpected native quest slot");
    return indices[slot] - 1;
}

Word loadPrefix(void *handler) {
    const auto count = field<Word>(handler, 0x1040);
    require(count > 1 && count <= 255, "invalid loaded file count");
    Word index = 0;
    for (Word i = 1; i < count; ++i) {
        const auto *file = static_cast<const char *>(pointer(handler, 0x1048 + 8 * i));
        if (!file || std::memcmp(file + 0x28, fileName, sizeof(fileName)) != 0)
            continue;
        require(index == 0 && field<unsigned char>(file, 0x440) == i, "ambiguous test plugin");
        index = i;
    }
    require(index != 0, "test plugin not loaded");
    return index << 24;
}

Records records(void *node, bool definitions, std::size_t count) {
    Records result{};
    for (std::size_t i = 0; i < count; ++i) {
        auto *item = pointer(node, 0);
        const auto slot = field<Word>(item, 0);
        const auto index = slotIndex(slot, count);
        require(!result[index] &&
                    field<unsigned char>(item, 0x10) == (rooms::isArray(slot) ? 0 : 1),
                "duplicate or mistyped quest variable");
        if (definitions)
            require(named(pointer(item, 0x18), slotNames[index]), "wrong native slot name");
        result[index] = item;
        node = pointer(node, 8);
    }
    require(!node, "unexpected extra quest variables");
    return result;
}

Binding resolve(std::uintptr_t base) {
    require(base != 0, "missing executable");
    const auto *table = reinterpret_cast<const char *>(base + 0x08fba4a0);
    const auto *command = table + 0x4f * 0x50;
    auto condition = field<Condition>(command, 0x40);
    require(field<Word>(command, 0x10) == 0x104f &&
                named(pointer(command, 0), "GetQuestVariable") &&
                condition == field<Condition>(table + 0x35 * 0x50, 0x40) &&
                reinterpret_cast<std::uintptr_t>(condition) == base + 0x068cb120,
            "unexpected native quest condition");
    return Binding::discover(pointer(reinterpret_cast<void *>(base + 0x09480018), 0),
                             reinterpret_cast<Lookup>(base + 0x066114b0), condition);
}
} // namespace

Binding Binding::discover(void *handler, Lookup lookup, Condition readVariable) {
    require(lookup && readVariable, "missing native callbacks");
    Binding out;
    const auto prefix = loadPrefix(handler);
    out.form = prefix | 0xed3;
    out.quest = lookup(out.form);
    checkForm(out.quest, out.form, 0x3b);
    require(named(pointer(out.quest, 0xc0), questName), "wrong native quest EDID");
    out.script = lookup(prefix | 0xed4);
    checkForm(out.script, prefix | 0xed4, 0x0d);
    require(pointer(out.quest, 0x38) == out.script, "wrong attached quest script");
    out.count = schemaSize(field<Word>(out.script, 0x3c));
    require(field<Word>(out.script, 0x34) == 0 && field<Word>(out.script, 0x38) == 4 &&
                field<unsigned char>(out.script, 0x40) == 1 &&
                field<Word>(pointer(out.script, 0x50), 0) == 0x1d,
            "unexpected native quest script body");
    const auto definitions = records(static_cast<char *>(out.script) + 0x78, true, out.count);
    out.locals = pointer(out.quest, 0xb0);
    require(out.locals && pointer(out.locals, 0) == out.script, "missing attached quest locals");
    out.head = pointer(out.locals, 0x18);
    out.slots = records(out.head, false, out.count);
    // Each list has a unique record per ID, so any shared pointer must have the same index.
    for (std::size_t i = 0; i < out.slots.size(); ++i)
        require(!out.slots[i] || out.slots[i] != definitions[i], "template used as live variable");
    out.condition = readVariable;
    return out;
}

void *Binding::record(Word slot) const {
    auto *item = slots[slotIndex(slot, count)];
    require(pointer(quest, 0xb0) == locals && pointer(quest, 0x38) == script &&
                pointer(locals, 0) == script && pointer(locals, 0x18) == head &&
                records(head, false, count) == slots,
            "native quest binding changed");
    return item;
}

double Binding::read(Word slot) const {
    const auto *item = record(slot);
    double result = -1;
    auto *argument = reinterpret_cast<void *>(static_cast<std::uintptr_t>(slot));
    require(condition(nullptr, quest, argument, &result) && result == field<double>(item, 8),
            "GetQuestVariable disagrees with live slot");
    return result;
}
void Binding::write(Word slot, double value) {
    require(value >= 0 && value <= 0xffffffffu && value == static_cast<Word>(value),
            "invalid native quest value");
    auto *item = static_cast<char *>(record(slot));
    std::memcpy(item + 8, &value, sizeof(value));
}
} // namespace bridge::native

namespace bridge {
NativeQuest::NativeQuest(std::uintptr_t base, std::ostream &log) : binding(native::resolve(base)) {
    log << std::dec << "NATIVE " << id() << ' ' << id() + 1 << ' ' << native::fileName << ' '
        << native::questName << ' ' << native::mapSlot << ' ' << native::eventSlot << '\n';
    require(log.good(), "native log failed");
}
} // namespace bridge
