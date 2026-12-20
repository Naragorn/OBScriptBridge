#pragma once
#include "rooms.hpp"
#include "world_plan.hpp"

namespace bridge::world {
// The caller verifies the five fixture digests before retaining their bytes.
struct Inputs {
    std::vector<std::uint8_t> raw, tunnel, events, payload, data;
};
struct Layout {
    // Diagnostic IDs only. The session that owned these arrays ends before return.
    std::array<Word, 3> roots;
    std::vector<Tile> cells;
    std::vector<Piece> pieces;
};

namespace detail {
inline std::array<Word, 3> gridRoots(const chain::Session &s) {
    return {s.root(1465), s.root(1673), s.root(1694)};
}

inline int integral(double n) {
    require(n >= -32768 && n <= 32767 && n == static_cast<int>(n), "invalid world value");
    return static_cast<int>(n);
}

inline void readGrid(Layout &layout, const chain::Session &s, int red) {
    require(gridRoots(s) == layout.roots, "world array identity changed");
    for (Word root : layout.roots)
        require(s.arrays.size(root) == size, "wrong world grid size");
    const int key = integral(s.arrays.get(s.root(1797), 1));
    require(key >= 9 && key <= 12, "invalid key difficulty");
    int plates = 0, gates = 0, keyholes = 0, teleporters = 0;
    for (int x = 0; x < size; ++x) {
        std::array<Word, 3> rows;
        for (std::size_t i = 0; i < rows.size(); ++i) {
            rows[i] = s.arrays.row(layout.roots[i], x);
            require(s.arrays.packedSize(rows[i]) == size, "wrong world row size");
        }
        for (int y = 0; y < size; ++y) {
            auto value = [&](int i) { return integral(s.arrays.get(rows[i], y)); };
            const Tile tile{x, y, value(0), value(1), value(2)};
            if (!tile.terrain && !tile.height && !tile.event)
                continue;
            const int event = tile.event;
            require(!event || event == 4 || (event >= 16 && event <= 19) || event == 37 ||
                        event == 39 || event == 40 || event == 32 + key,
                    "unsupported world event");
            plates += event == 39;
            gates += event == 37;
            keyholes += event == 32 + key;
            teleporters += event == 4;
            layout.cells.push_back(tile);
        }
    }
    require(plates == 1 && gates == 1 && keyholes == 1 && teleporters == red,
            "incomplete keyed room events");
}
} // namespace detail

inline Layout generate(const Inputs &files, const Pair &pair, QuestSlots &host, Word seed) {
    require(seed != 0, "zero world seed");
    const auto previous = chain::decode(files.raw, files.tunnel, files.events, pair);
    const auto base = generator::decode(files.payload, files.raw, previous);
    const auto program = rooms::decode(files.data, files.raw);
    rooms::Context ctx(program, rooms::Mode::seed1871);
    ctx.randomState = seed; // Keep the seeded probe settings, vary only the shared draw stream.
    generator::Runtime runtime(base, {});
    runtime.rooms = &ctx;
    chain::Session s(pair, host, &runtime);
    Layout layout{};
    chain::transaction(
        host,
        [&] {
            rooms::initialize(s, ctx);
            layout.roots = detail::gridRoots(s);
            const auto result = s.execute(base.get(generator::scheduler), {0});
            require(result.result == 0 && !host.read(1483) && runtime.counters.red == ctx.peak,
                    "incomplete world scheduler");
            require(ctx.count(rooms::create) == 1 && ctx.count(rooms::keyhole) == 1 &&
                        runtime.counters.assign == 1 && host.read(1708) == 1 && !host.read(1716),
                    "missing or incomplete keyed room");
            detail::readGrid(layout, s, runtime.counters.red);
            layout.pieces = plan(layout.cells);
        },
        rooms::slots);
    return layout;
}
} // namespace bridge::world
