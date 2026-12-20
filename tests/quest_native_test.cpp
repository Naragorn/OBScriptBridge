#include "host_slots.hpp"
#include "quest_native.hpp"
#include <cassert>
#include <cstring>
#include <limits>
#include <sstream>

using namespace bridge;
namespace {
template <std::size_t N> struct Block {
    alignas(8) unsigned char bytes[N]{};
    void *ptr() { return bytes; }
    template <class T> void put(std::size_t off, T value) {
        assert(off + sizeof(value) <= N);
        std::memcpy(bytes + off, &value, sizeof(value));
    }
};

struct Memory {
    Block<0x1860> handler;
    Block<0x478> file;
    Block<0xd0> quest;
    Block<0x88> script;
    Block<0x28> locals, mapName, eventName;
    Block<0x10> defs, head, last;
    Block<0x18> map, event;
    Word code = 0x1d;
    int calls = 0;
    bool bad = false;

    Memory() {
        handler.put(0x1040, 3u);
        handler.put(0x1058, file.ptr());
        std::memcpy(file.bytes + 0x28, "OBScriptBridge.esp", 19);
        file.bytes[0x440] = 2;
        quest.bytes[8] = 0x3b;
        quest.put(0x10, 0x02000ed3u);
        quest.put(0x38, script.ptr());
        quest.put(0xb0, locals.ptr());
        quest.put(0xc0, "OBScriptBridgeQuest");
        script.bytes[8] = 0xd;
        script.put(0x10, 0x02000ed4u);
        script.put(0x38, 4u);
        script.put(0x3c, 1694u);
        script.bytes[0x40] = 1;
        script.put(0x50, &code);
        script.put(0x78, mapName.ptr());
        script.put(0x80, defs.ptr());
        defs.put(0, eventName.ptr());
        mapName.put(0, 1465u);
        mapName.put(0x18, "dungeonmap");
        eventName.put(0, 1694u);
        eventName.put(0x18, "dungeonmapevent");
        locals.put(0, script.ptr());
        locals.put(0x18, head.ptr());
        head.put(0, event.ptr());
        head.put(8, last.ptr());
        last.put(0, map.ptr());
        event.put(0, 1694u);
        map.put(0, 1465u);
    }
};
Memory *active;
void *lookup(Word id) {
    if (id == 0x02000ed3)
        return active->quest.ptr();
    return id == 0x02000ed4 ? active->script.ptr() : nullptr;
}
bool condition(void *owner, void *target, void *argument, double *out) {
    assert(!owner && target == active->quest.ptr());
    auto id = reinterpret_cast<std::uintptr_t>(argument);
    assert(id == 1465 || id == 1694);
    ++active->calls;
    auto &record = id == 1465 ? active->map : active->event;
    std::memcpy(out, record.bytes + 8, 8);
    if (active->bad)
        *out = 0;
    return true;
}
native::Binding bind(Memory &m) {
    active = &m;
    return native::Binding::discover(m.handler.ptr(), lookup, condition);
}
template <class F> void reject(F f) {
    try {
        f();
        assert(false);
    } catch (const Error &) {
    }
}
template <class F> void rejectLayout(F mutate) {
    Memory m;
    mutate(m);
    reject([&] { bind(m); });
    assert(m.calls == 0);
}
constexpr std::array<Word, 13> expected{1465, 1673, 1694, 1476, 1477, 1478, 1479,
                                        1480, 1481, 1819, 1735, 1736, 1737};
static_assert(chain::slots == expected);
constexpr std::array<Word, 63> generatorIds{
    1465, 1673, 1694, 1476, 1477, 1478, 1479, 1480, 1481, 1819, 1735, 1736, 1737, 1674, 1675, 1676,
    1706, 1677, 1678, 58,   1483, 1679, 1680, 1687, 1688, 1695, 1696, 1697, 1698, 1699, 1700, 1701,
    1708, 1709, 1710, 1711, 1714, 1715, 1716, 1721, 1722, 1723, 1724, 1725, 1726, 1731, 1732, 1733,
    1734, 1740, 1741, 1742, 1747, 1748, 1762, 1763, 1793, 1794, 1795, 1796, 1818, 1828, 1739};
static_assert(generator::slots == generatorIds);
constexpr std::array<Word, 27> roomExtras{1797, 1743, 1744, 1745, 1746, 1778, 1779, 1780, 1781,
                                          1782, 1783, 1784, 1785, 1786, 1787, 1788, 1789, 1790,
                                          1820, 1821, 1822, 1823, 1824, 1825, 1826, 1827, 1905};
constexpr Word slotId(std::size_t i) {
    return i < generatorIds.size() ? generatorIds[i] : roomExtras[i - generatorIds.size()];
}
static_assert(rooms::slots.size() == 90);
static_assert([] {
    for (std::size_t i = 0; i < rooms::slots.size(); ++i) {
        const bool array = i < 9 || (i >= 13 && i < 19) || i == 63;
        if (rooms::slots[i] != slotId(i) || rooms::isArray(slotId(i)) != array)
            return false;
    }
    return true;
}());
constexpr const char *names[]{"dungeonmap",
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
static_assert(std::size(names) == generatorIds.size() + roomExtras.size());

template <std::size_t N> struct SparseMemory : Memory {
    std::array<Block<0x28>, N> definitions;
    std::array<Block<0x18>, N> records;
    std::array<Block<0x10>, N> decl, live;
    SparseMemory() {
        constexpr Word highest = N == expected.size()       ? 1819u
                                 : N == generatorIds.size() ? 1828u
                                                            : 1905u;
        script.put(0x3c, highest);
        for (std::size_t i = 0; i < N; ++i) {
            definitions[i].put(0, slotId(i));
            definitions[i].put(0x18, names[i]);
            records[i].put(0, slotId(i));
            const bool scalar = (i >= 9 && i < 13) || (i >= 19 && i != 63);
            definitions[i].bytes[0x10] = records[i].bytes[0x10] = scalar;
            decl[i].put(0, definitions[i].ptr());
            live[i].put(0, records[i].ptr());
            if (i) {
                live[i].put(8, live[i - 1].ptr());
                decl[i - 1].put(8, decl[i].ptr());
            }
        }
        script.put(0x78, definitions[0].ptr());
        script.put(0x80, decl[1].ptr());
        locals.put(0x18, live.back().ptr());
    }
};
using ChainMemory = SparseMemory<expected.size()>;
using GeneratorMemory = SparseMemory<generatorIds.size()>;
using RoomsMemory = SparseMemory<std::size(names)>;

template <std::size_t N>
bool chainCondition(void *owner, void *target, void *argument, double *out) {
    auto &memory = *static_cast<SparseMemory<N> *>(active);
    assert(!owner && target == memory.quest.ptr());
    for (std::size_t i = 0; i < N; ++i) {
        if (slotId(i) == reinterpret_cast<std::uintptr_t>(argument)) {
            ++memory.calls;
            std::memcpy(out, memory.records[i].bytes + 8, 8);
            if (memory.bad)
                ++*out;
            return true;
        }
    }
    return false;
}
template <std::size_t N> native::Binding bind(SparseMemory<N> &m) {
    active = &m;
    return native::Binding::discover(m.handler.ptr(), lookup, chainCondition<N>);
}
template <class F> void rejectChain(F mutate) {
    ChainMemory m;
    mutate(m);
    reject([&] { bind(m); });
    assert(m.calls == 0);
}
void checkChain() {
    ChainMemory m;
    auto slots = bind(m);
    for (std::size_t i = 0; i < expected.size(); ++i) {
        assert(slots.read(expected[i]) == 0);
        slots.write(expected[i], i + 1);
    }
    for (std::size_t i = 0; i < expected.size(); ++i) {
        assert(slots.read(expected[i]) == i + 1);
        slots.write(expected[i], 0);
    }
    assert(m.calls == 26);
    reject([&] { slots.read(1475); });
    reject([&] { slots.read(1674); });
    reject([&] { slots.write(58, 1); });
    reject([&] { slots.write(1819, 0.1); });
    m.bad = true;
    reject([&] { slots.read(1737); });
    m.bad = false;
    m.live[10].put(0, m.definitions[10].ptr());
    reject([&] { slots.write(1735, 13); });
    rejectChain([](auto &v) { v.script.put(0x3c, 1694u); });
    rejectChain([](auto &v) { v.script.put(0x3c, 1828u); });
    rejectChain([](auto &v) { v.script.put(0x3c, 1818u); });
    rejectChain([](auto &v) { v.definitions[12].bytes[0x10] = 0; });
    rejectChain([](auto &v) { v.records[12].bytes[0x10] = 0; });
    rejectChain([](auto &v) { v.records[1].bytes[0x10] = 1; });
    rejectChain([](auto &v) { v.definitions[9].put(0x18, names[10]); });
    rejectChain([](auto &v) { v.live[2].put(8, v.live[0].ptr()); });
    rejectChain([](auto &v) { v.decl.back().put(8, v.decl[1].ptr()); });
    rejectChain([](auto &v) { v.live[3].put(0, v.definitions[3].ptr()); });
    rejectChain([](auto &v) { v.records[11].put(0, 1737u); });
    rejectChain([](auto &v) { v.records[11].put(0, 1738u); });
}
template <class F> void rejectGenerator(F mutate) {
    GeneratorMemory m;
    mutate(m);
    reject([&] { bind(m); });
    assert(m.calls == 0);
}
void checkGenerator() {
    GeneratorMemory m;
    auto slots = bind(m);
    for (auto id : generatorIds) {
        assert(slots.read(id) == 0);
        slots.write(id, id);
    }
    for (auto id : generatorIds) {
        assert(slots.read(id) == id);
        slots.write(id, 0);
    }
    assert(m.calls == 126);
    for (Word bad : {0u, 57u, 1482u, 1797u, 1829u, 0xffffffffu})
        reject([&] { slots.read(bad); });
    m.bad = true;
    reject([&] { slots.read(1828); });
    m.bad = false;
    m.live[19].put(0, m.definitions[19].ptr());
    reject([&] { slots.write(58, 1); });
    rejectGenerator([](auto &v) { v.script.put(0x3c, 1819u); });
    rejectGenerator([](auto &v) { v.script.put(0x3c, 1829u); });
    rejectGenerator([](auto &v) { v.script.put(0x3c, 1905u); });
    rejectGenerator([](auto &v) { v.definitions[16].bytes[0x10] = 1; });
    rejectGenerator([](auto &v) { v.records[13].bytes[0x10] = 1; });
    rejectGenerator([](auto &v) { v.records[19].bytes[0x10] = 0; });
    rejectGenerator([](auto &v) { v.definitions.back().put(0x18, "id_dungeon_actor"); });
    rejectGenerator([](auto &v) { v.live[18].put(8, v.live[16].ptr()); });
    rejectGenerator([](auto &v) { v.live[0].put(8, v.live[19].ptr()); });
    rejectGenerator([](auto &v) { v.live[13].put(0, v.definitions[13].ptr()); });
    rejectGenerator([](auto &v) { v.records[19].put(0, 1694u); });
    rejectGenerator([](auto &v) { v.records[19].put(0, 1797u); });
}
template <class F> void rejectRooms(F mutate) {
    RoomsMemory m;
    mutate(m);
    reject([&] { bind(m); });
    assert(m.calls == 0);
}
void checkRooms() {
    RoomsMemory m;
    auto slots = bind(m);
    HostSlots host;
    for (std::size_t i = 0; i < std::size(names); ++i) {
        auto id = slotId(i);
        assert(!host.read(id) && !slots.read(id));
        host.write(id, i + 1);
        slots.write(id, i + 1);
    }
    for (std::size_t i = 0; i < std::size(names); ++i) {
        assert(host.read(slotId(i)) == i + 1 && slots.read(slotId(i)) == i + 1);
        slots.write(slotId(i), 0);
    }
    assert(m.calls == 180);
    for (Word bad : {0u, 1777u, 1791u, 1798u, 1904u, 1906u, 0xffffffffu}) {
        reject([&] { slots.read(bad); });
        reject([&] { host.read(bad); });
    }
    for (Word id : {1797u, 1743u, 1905u}) {
        for (double invalid : {-1., 0.1, 4294967296., std::numeric_limits<double>::quiet_NaN()})
            reject([&] { slots.write(id, invalid); });
        assert(!slots.read(id));
    }
    m.bad = true;
    reject([&] { slots.read(1905); });
    m.bad = false;
    m.live[63].put(0, m.definitions[63].ptr());
    reject([&] { slots.write(1743, 1); });
    rejectRooms([](auto &v) { v.script.put(0x3c, 1828u); });
    rejectRooms([](auto &v) { v.script.put(0x3c, 1904u); });
    rejectRooms([](auto &v) { v.definitions[63].bytes[0x10] = 1; });
    rejectRooms([](auto &v) { v.records[63].bytes[0x10] = 1; });
    rejectRooms([](auto &v) { v.records[64].bytes[0x10] = 0; });
    rejectRooms([](auto &v) { v.definitions.back().put(0x18, names[63]); });
    rejectRooms([](auto &v) { v.live[64].put(8, v.live[62].ptr()); });
    rejectRooms([](auto &v) { v.decl.back().put(8, v.decl[63].ptr()); });
    rejectRooms([](auto &v) { v.live[64].put(0, v.definitions[64].ptr()); });
    rejectRooms([](auto &v) { v.records[63].put(0, 1706u); });
    rejectRooms([](auto &v) { v.records.back().put(0, 1904u); });
}
} // namespace

int main() {
    checkRooms();
    checkGenerator();
    checkChain();
    Memory m;
    auto slots = bind(m);
    assert(slots.id() == 0x02000ed3);
    reject([&] { slots.read(1673); });
    reject([&] { slots.write(1737, 14); });
    slots.write(1465, 4294967295.);
    slots.write(1694, 17.);
    assert(slots.read(1465) == 4294967295. && slots.read(1694) == 17.);
    assert(m.calls == 2);
    reject([&] { slots.write(5, 22.); });
    reject([&] { slots.read(1); });
    for (double invalid : {-1., 1.5, 4294967296., std::numeric_limits<double>::quiet_NaN()})
        reject([&] { slots.write(1465, invalid); });
    assert(slots.read(1465) == 4294967295.);
    m.bad = true;
    reject([&] { slots.read(1465); });
    m.bad = false;
    slots.write(1465, 0.);
    slots.write(1694, 0.);
    assert(slots.read(1465) == 0 && slots.read(1694) == 0);
    m.last.put(0, m.mapName.ptr());
    reject([&] { slots.write(1465, 9.); });
    m.last.put(0, m.map.ptr());
    m.quest.put(0xb0, nullptr);
    reject([&] { slots.write(1465, 9.); });
    rejectLayout([](auto &v) { v.file.bytes[0x28] = 'Z'; });
    rejectLayout([](auto &v) { v.file.bytes[0x440] = 3; });
    rejectLayout([](auto &v) { v.handler.put(0x1050, v.file.ptr()); });
    rejectLayout([](auto &v) { v.quest.put(0xc0, "OBScriptBridgeQuestExtra"); });
    rejectLayout([](auto &v) { v.quest.bytes[8] = 0xd; });
    rejectLayout([](auto &v) { v.script.put(0x10, 0x03000ed4u); });
    rejectLayout([](auto &v) { v.code = 0x42; });
    rejectLayout([](auto &v) { v.locals.put(0, nullptr); });
    rejectLayout([](auto &v) { v.quest.put(0xb0, nullptr); });
    rejectLayout([](auto &v) { v.mapName.put(0x18, "dungeonmapevent"); });
    rejectLayout([](auto &v) { v.map.bytes[0x10] = 1; });
    rejectLayout([](auto &v) { v.last.put(0, v.event.ptr()); });
    rejectLayout([](auto &v) { v.last.put(8, v.head.ptr()); });
    rejectLayout([](auto &v) { v.head.put(8, nullptr); });
    rejectLayout([](auto &v) { v.last.put(0, v.mapName.ptr()); });
}
