#include "rooms.hpp"
#include <algorithm>
namespace bridge::rooms {
namespace {
size_t index(Word id) {
    auto it = std::find(order.begin(), order.end(), id);
    require(it != order.end(), "unsupported room script");
    return it - order.begin();
}
} // namespace
generator::Script &Program::entry(Word id) {
    return scripts[index(id)];
}
const Function &Program::get(Word id) const {
    return scripts[index(id)].function;
}
const Function &Program::lookup(const generator::Program &base, Word source, Word ref) const {
    if (std::find(order.begin(), order.end(), source) != order.end())
        return get(scripts[index(source)].target(ref));
    Word id = base.target(source, ref);
    if (std::find(order.begin(), order.end(), id) != order.end())
        return get(id);
    return base.get(id);
}

Program decode(Bytes raw, Bytes chainData) {
    Reader in{raw};
    Program p;
    require(in.u32() == 0x36474f4d && in.u32() == order.size(), "wrong room header");
    for (Word id : order) {
        require(in.u32() == id, "wrong room script order");
        auto locals = in.u32(), count = in.u32(), size = in.u32();
        require(locals && locals <= 27 && count && count <= 5 && size, "invalid room metadata");
        auto &script = p.entry(id);
        script.references = in.take(count * 4);
        auto quest = script.target(id == position ? 2 : 1);
        require(quest == 0x01000ed3, "wrong room quest");
        script.function = {id, quest, locals, in.take(size)};
    }
    in.end();
    require(chainData.size() == 8419, "invalid room initializer");
    auto init = chainData.subspan(36, 7608);
    p.createLevels = {0x014bf478, 0x01000ed3, 1, init.subspan(7328, 30)};
    p.resizeLevels = {0x014bf478, 0x01000ed3, 1, init.subspan(7568, 21)};
    return p;
}
void Context::enter(Word id) {
    auto it = std::find(order.begin(), order.end(), id);
    if (it != order.end())
        ++calls[it - order.begin()];
}
int Context::count(Word id) const {
    return calls[index(id)];
}

// The harness supplies random inputs only. The scheduler decides which
// digger to advance, when to call the room and split helpers and when to exit.
int Context::percent(Word script, int draw) {
    if (randomState)
        return static_cast<int>(generator::nextDraw(randomState) % 100);
    switch (script) {
    case generator::scheduler:
        ++schedulerDraws;
        return schedulerDraws == 2 || schedulerDraws == 7 ? 0 : 99;
    case side:
        return draw == 0 ? 99 : 0;
    case split:
        if (mode == Mode::halfsplit)
            return draw == 0 ? 49 : 50;
        return mode == Mode::nosplit ? 49 : 99;
    case treasure:
        return treasureDraws++ == 0 ? 0 : 99;
    case generator::pick:
    case generator::parent:
    case generator::alcove:
    case generator::gate:
        return 99;
    default:
        throw Error("unexpected room percent draw");
    }
}
double Context::fraction(Word script) {
    constexpr std::array dimensions{0.5, 0.8, 0.9, 0.9};
    constexpr std::array keys{0., 0.1, 0.3, 0.8};
    constexpr std::array enemies{0., 0., 0., 0.5, 0.5, 0.9, 0.9};
    constexpr std::array loot{0.9, 0.};
    ++randomCalls;
    if (randomState)
        return generator::nextDraw(randomState) / 4294967296.0;
    switch (script) {
    case position: {
        auto n = dimensions.at(sizeDraws++);
        return mode == Mode::front || mode == Mode::blocked ? n : 0.;
    }
    case keyhole:
        return keys.at(static_cast<size_t>(mode));
    case actors:
        return enemies.at(actorDraws++);
    case treasure:
        return loot.at(lootDraws++);
    default:
        throw Error("unexpected room Rand");
    }
}

void initialize(chain::Session &s, const Context &ctx) {
    require(s.runtime && s.runtime->rooms == &ctx, "missing room runtime");
    generator::initialize(s, s.runtime->scripts, false);
    s.execute(ctx.program.createLevels);
    s.execute(ctx.program.resizeLevels);
    require(s.arrays.packedSize(s.root(1797)) == 16, "wrong difficulty length");
    auto set = [&](Word id, int n) {
        s.host.write(id, n);
        require(s.host.read(id) == n, "room setting readback");
    };
    set(1680, 250);
    const bool seeded = ctx.mode == Mode::seed1871;
    set(1695, seeded ? 4 : 0);
    set(1696, seeded ? 10 : 25);
    set(1697, seeded ? 5 : 25);
    if (seeded) {
        set(1699, 0);
        set(1819, 0);
    }
    set(1778, 1);
    set(1905, 50);
    Word slot = 1779;
    for (int value : {35, 50, 15, 0, 25, 25, 25, 25, 15, 0, 35, 50})
        set(slot++, value);
    slot = 1820;
    for (int value : {3, 5, 3, 6, 3, 7, 3, 8})
        set(slot++, value);

    int x = ctx.integrated() ? 15 : ctx.mode == Mode::border ? 28 : 10;
    int y = ctx.integrated() ? 23 : 10;
    int d = 2;
    if (ctx.integrated() || ctx.mode == Mode::pending || ctx.mode == Mode::plate ||
        ctx.mode == Mode::north)
        d = 1;
    if (ctx.mode == Mode::south)
        d = 4;
    if (ctx.mode == Mode::west)
        d = 8;
    s.arrays.put(s.root(1476), 1, x);
    s.arrays.put(s.root(1477), 1, y);
    s.arrays.put(s.root(1478), 1, d);
    if (ctx.integrated())
        return;
    // Direct refusal and orientation tests start from a single open end.
    s.arrays.set(s.root(1465), x, y, d < 4 ? d * 4 : d / 4);
    if (ctx.mode == Mode::front || ctx.mode == Mode::blocked)
        s.arrays.set(s.root(1673), x, y, -128);
    if (ctx.mode == Mode::blocked)
        s.arrays.set(s.root(1694), 14, 12, 15);
    if (ctx.mode == Mode::plate)
        s.arrays.set(s.root(1694), 9, 10, 15);
}
namespace {
int run(chain::Session &s, const Context &ctx) {
    if (ctx.integrated())
        return s.execute(s.runtime->scripts.get(generator::scheduler), {0}).result;
    auto call = [&](Word id) { return s.execute(ctx.program.get(id), {1}).result; };
    switch (ctx.mode) {
    case Mode::plate:
        return call(side);
    case Mode::pending:
        require(call(side) == 1, "side room setup failed");
        return call(split);
    case Mode::halfsplit:
    case Mode::nosplit:
        return call(split);
    default:
        return call(front);
    }
}
void report(const chain::Session &s, const Context &ctx, std::string_view name, int result,
            std::ostream &out) {
    auto &c = s.runtime->counters;
    auto remaining = s.host.read(1483);
    if (ctx.integrated())
        require(!remaining && c.red == ctx.peak && c.assign > 0 && ctx.count(keyhole) > 0,
                "incomplete digger or missing keyed gate");
    out << "case " << name << " " << result << " " << ctx.peak << " " << remaining << " "
        << s.host.read(1708) << " " << s.host.read(1716) << " " << s.arrays.get(s.root(1797), 1)
        << " " << c.parent;
    for (auto id :
         {split, side, front, position, fit, create, entrance, addKey, keyhole, actors, treasure})
        out << " " << ctx.count(id);
    out << " " << c.red << " " << c.draws << " " << ctx.randomCalls << "\nmoves";
    for (auto [id, d] : ctx.moves)
        out << " " << id << ":" << d;
    out << "\n";
    generator::writeCells(s, out);
    out << "diggers";
    auto x = s.root(1476), y = s.root(1477), dir = s.root(1478);
    for (int id = 1; id <= ctx.peak; ++id)
        out << " " << id << ":" << s.arrays.get(x, id) << "," << s.arrays.get(y, id) << ","
            << s.arrays.get(dir, id);
    out << "\n";
}
} // namespace
void exercise(const Program &program, const generator::Program &base, const Pair &pair,
              QuestSlots &host, std::ostream &out) {
    constexpr std::array names{"iron",    "bronze", "silver",  "gold",  "front",
                               "blocked", "border", "pending", "plate", "halfsplit",
                               "nosplit", "north",  "south",   "west",  "seed1871"};
    static_assert(names.size() == static_cast<size_t>(Mode::seed1871) + 1);
    for (size_t i = 0; i < names.size(); ++i) {
        Context context(program, static_cast<Mode>(i));
        generator::Runtime runtime(base, {});
        runtime.rooms = &context;
        chain::Session s(pair, host, &runtime);
        chain::transaction(
            host,
            [&] {
                initialize(s, context);
                if (!i)
                    out << s.arrays.packedSize(s.root(1797)) << "\n";
                int result = run(s, context);
                report(s, context, names[i], result, out);
            },
            slots);
    }
    out << "restored " << slots.size() << "\nPASS " << names.size() << "\n";
}
} // namespace bridge::rooms
