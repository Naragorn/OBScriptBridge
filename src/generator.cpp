#include "generator.hpp"
#include "rooms.hpp"
#include <algorithm>
namespace bridge::generator {
namespace {
size_t scriptIndex(Word id) {
    auto it = std::find(order.begin(), order.end(), id);
    require(it != order.end(), "unsupported generator call");
    return it - order.begin();
}
Function segment(Function f, size_t start, size_t end) {
    require(start < end && end <= f.code.size(), "bad initialization bounds");
    f.code = f.code.subspan(start, end - start);
    return f;
}
Word mix(Word state, int input) {
    Word value = static_cast<Word>(input);
    for (int byte = 0; byte < 4; ++byte) {
        state = (state ^ (value & 255u)) * 16777619u;
        value >>= 8;
    }
    return state;
}
} // namespace
Word Script::target(Word ref) const {
    require(ref && ref <= references.size() / 4, "bad reference index");
    auto id = Reader{references.subspan((ref - 1) * 4)}.u32();
    require(id, "variable is not a form");
    return id;
}
Script &Program::entry(Word id) {
    return scripts[scriptIndex(id)];
}
const Function &Program::get(Word id) const {
    if (id == alcove)
        return base.alcove;
    return scripts[scriptIndex(id)].function;
}
Word Program::target(Word source, Word ref) const {
    auto id = scripts[scriptIndex(source)].target(ref);
    require(id != events && id != tiles, "initialization block is not callable");
    return id;
}
const Function &Program::lookup(Word source, Word ref) const {
    return get(target(source, ref));
}
Program decode(Bytes raw, Bytes chainData, const chain::Program &previous) {
    Program p;
    p.base = previous;
    Reader in{raw};
    require(in.u32() == 0x35474f4d && in.u32() == order.size(), "wrong generator header");
    for (Word id : order) {
        require(in.u32() == id, "wrong generator order");
        auto locals = in.u32(), count = in.u32(), size = in.u32();
        require(locals <= 16 && count && count <= 141 && size, "bad generator metadata");
        auto &script = p.entry(id);
        script.references = in.take(count * 4);
        auto quest = script.target(id == tiles ? 2 : 1);
        require(quest == 0x01000ed3, "wrong generator quest");
        script.function = {id, quest, locals, in.take(size)};
    }
    in.end();
    require(chainData.size() == 8419 && previous.init.code.data() == chainData.data() + 36 + 392,
            "different initializer");
    auto init = previous.init;
    init.code = chainData.subspan(36, 7608);
    p.gateCreate = segment(init, 7088, 7118);
    p.gateResize = segment(init, 7400, 7421);
    return p;
}

void Runtime::enter(Word script) {
    if (rooms)
        rooms->enter(script);
    switch (script) {
    case parent:
        ++counters.parent;
        break;
    case stairs:
        ++counters.stairs;
        break;
    case alcove:
        ++counters.alcove;
        break;
    case gate:
        ++counters.gate;
        break;
    case assign:
        ++counters.assign;
        break;
    case pick:
        ++counters.pick;
        break;
    case allowed:
        ++counters.allowed;
        break;
    case done:
        ++counters.done;
        break;
    case red:
        ++counters.red;
        break;
    }
}
Word nextDraw(Word &state) {
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}
int Runtime::percent(Word script, int index) {
    ++counters.draws;
    if (rooms)
        return rooms->percent(script, index);
    // For the mixed run all script frames consume one reproducible stream.
    // The pinned bytecode controls the order and number of draws.
    if (randomState)
        return static_cast<int>(nextDraw(randomState) % 100);
    switch (script) {
    case parent:
        return rolls.stairs;
    case gate:
        return rolls.gate;
    case alcove:
        return index ? rolls.secret : rolls.alcove;
    case scheduler:
    case pick:
        return 99;
    default:
        throw Error("unexpected generator random draw");
    }
}
void initialize(chain::Session &s, const Program &scripts, bool automatic) {
    auto setup = s.execute(scripts.base.init);
    require(setup.constructs == 99 && setup.resizes == 96, "invalid grid setup");
    s.inspect(true);
    s.execute(scripts.gateCreate);
    s.execute(scripts.gateResize);
    s.execute(segment(scripts.get(events), 17, 308));
    s.execute(segment(scripts.get(tiles), 2928, 6428));
    auto config = [&](Word id, int value) {
        s.host.write(id, value);
        require(s.host.read(id) == value, "generator setting readback");
    };
    config(1699, 25);
    config(1819, 20);
    config(1818, 15);
    // One active digger, no room or split work. The scheduler exits via
    // the original last-level edge path and the red teleporter script.
    config(1483, 1);
    const bool mixed = s.runtime && s.runtime->randomState;
    config(1679, mixed ? 50 : 1);
    config(1680, mixed ? 250 : 3);
    config(1695, mixed ? 5 : 100);
    config(1698, mixed ? 15 : 0);
    config(1700, mixed ? 1 : 0);
    config(1742, mixed ? 10 : 0);
    config(1740, 4);
    config(1741, 4);
    s.arrays.put(s.root(1476), 1, 10);
    s.arrays.put(s.root(1477), 1, automatic && !mixed ? 25 : 10);
    s.arrays.put(s.root(1478), 1, 1);
}
Word mapDigest(const chain::Session &s) {
    auto &ids = s.arrays.numeric(s.root(1674));
    auto &angles = s.arrays.numeric(s.root(1675));
    auto &heights = s.arrays.numeric(s.root(1676));
    require(ids.size() == 48 && ids.size() == angles.size() && ids.size() == heights.size(),
            "tile count");
    Word state = 2166136261u;
    for (auto [key, type] : ids) {
        require(angles.contains(key) && heights.contains(key), "tile metadata missing");
        for (int n : {key, type, angles.at(key), heights.at(key)})
            state = mix(state, n);
    }
    return state;
}
namespace {
struct Probe {
    std::string_view moves;
    Rolls rolls;
    Word seed{};
};
constexpr Rolls descend{24, 20, 33, 15}, lever{25, 20, 33, 14}, plain{25, 20, 33, 15},
    secret{25, 19, 32, 14};
// Empty routes delegate the entire run to the original scheduler.
constexpr Probe probes[] = {{"11", descend},  {"22", descend},
                            {"44", descend},  {"88", descend},
                            {"111", descend}, {"1142", descend},
                            {"111", lever},   {"222", lever},
                            {"444", lever},   {"888", lever},
                            {"11111", lever}, {"111", plain},
                            {"1142", secret}, {"222", {25, 19, 33, 14}},
                            {"1248", plain},  {"11248222", lever},
                            {"", lever},      {"", descend},
                            {"", secret},     {"", {}, 6}};

int integer(double n) {
    require(n >= -32768 && n <= 32767 && n == static_cast<int>(n), "invalid generator cell");
    return static_cast<int>(n);
}
struct Terrain {
    std::array<std::array<int, 900>, 3> grid{};
    Word digest = 2166136261u;
    explicit Terrain(const chain::Session &s) {
        for (size_t i = 0; i < 9; ++i) {
            Word root = s.root(chain::slots[i]);
            int rows = i < grid.size() ? 30 : 1;
            require(s.arrays.packedSize(root) == 30, "changed generator dimensions");
            for (int x = 0; x < rows; ++x) {
                Word row = rows == 1 ? root : s.arrays.row(root, x);
                require(s.arrays.packedSize(row) == 30, "changed generator row");
                for (int y = 0; y < 30; ++y) {
                    int n = integer(s.arrays.get(row, y));
                    if (i < grid.size())
                        grid[i][x * 30 + y] = n;
                    digest = mix(digest, n);
                }
            }
        }
    }
    void write(std::ostream &out) const {
        out << "cells";
        for (int index = 0; index < 900; ++index) {
            int tile = grid[0][index], height = grid[1][index], event = grid[2][index];
            if (tile || height || event)
                out << " " << index / 30 << "," << index % 30 << "," << tile << "," << height << ","
                    << event;
        }
        out << "\n";
    }
};

void report(const chain::Session &s, const Runtime &runtime, const Probe &probe,
            std::ostream &out) {
    Terrain terrain(s);
    auto &c = runtime.counters;
    auto r = runtime.rolls;
    bool automatic = probe.moves.empty();
    auto path = automatic ? std::string_view(runtime.route) : probe.moves;
    auto digger = [&](Word slot) { return integer(s.arrays.get(s.root(slot), 1)); };
    auto local = [&](Word slot) { return integer(s.host.read(slot)); };
    if (probe.seed)
        out << "seed " << path << " " << probe.seed;
    else
        out << (automatic ? "auto " : "case ") << path << " " << r.stairs << " " << r.alcove << " "
            << r.secret << " " << r.gate;
    out << " " << c.parent << " " << c.stairs << " " << c.alcove << " " << c.gate << " " << c.assign
        << " " << c.misses << " " << c.draws << " " << digger(1476) << " " << digger(1477) << " "
        << digger(1478) << " " << local(1716) << " " << local(1708) << " " << terrain.digest;
    if (automatic) {
        require(local(1483) == 0 && local(1687) == c.parent && c.red == 1 &&
                    s.cell(1694, digger(1476), digger(1477)) == local(1724),
                "incomplete tunnel");
        out << " " << c.pick << " " << c.allowed << " " << c.done << " " << c.red << " "
            << local(1483) << " " << local(1687);
    }
    out << "\n";
    terrain.write(out);
}
} // namespace

void writeCells(const chain::Session &s, std::ostream &out) {
    Terrain(s).write(out);
}
void exercise(const Program &program, const Pair &pair, QuestSlots &host, std::ostream &out) {
    bool first = true;
    for (auto probe : probes) {
        Runtime runtime(program, probe.rolls, probe.seed);
        chain::Session s(pair, host, &runtime);
        chain::transaction(
            host,
            [&] {
                initialize(s, program, probe.moves.empty());
                auto hash = mapDigest(s);
                auto capacity = s.arrays.packedSize(s.root(1706));
                require(hash == 475039447 && capacity == 16, "generator initialization failed");
                if (first) {
                    out << s.arrays.numeric(s.root(1674)).size() << " " << hash << " " << capacity
                        << "\n";
                    first = false;
                }
                if (probe.moves.empty())
                    s.execute(program.get(scheduler), {0});
                else
                    for (char d : probe.moves)
                        s.execute(program.get(parent), {1, d - '0'});
                report(s, runtime, probe, out);
            },
            slots);
    }
    out << "restored " << slots.size() << "\nPASS " << std::size(probes) << "\n";
}
} // namespace bridge::generator
