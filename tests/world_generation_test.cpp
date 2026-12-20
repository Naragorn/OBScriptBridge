#include "host_slots.hpp"
#include "world_generation.hpp"
#include <cassert>
#include <filesystem>
#include <fstream>

namespace {
using namespace bridge;
using namespace bridge::world;
using namespace std::filesystem;
using Buffer = std::vector<std::uint8_t>;

Buffer readFile(const path &file) {
    std::ifstream input(file, std::ios::binary);
    assert(input);
    return {std::istreambuf_iterator<char>(input), {}};
}

// Keep an independent record of the handles assigned to the native quest.
struct Probe final : QuestSlots {
    HostSlots host;
    std::array<Word, 3> assigned{};
    int writes = 0;
    bool complete = false, corrupt = false;
    Word id() const override { return host.id(); }
    double read(Word slot) const override {
        if (corrupt && complete && slot == 1694 && host.read(slot))
            return host.read(1465);
        return host.read(slot);
    }
    void write(Word slot, double value) override {
        ++writes;
        if (slot == 1483 && host.read(slot) && !value)
            complete = true;
        for (size_t i = 0; i < assigned.size(); ++i)
            if (slot == chain::slots[i] && value)
                assigned[i] = static_cast<Word>(value);
        host.write(slot, value);
    }
    void restored() const {
        for (Word id : rooms::slots)
            assert(host.read(id) == 0);
    }
};

template <class F> void reject(F attempt) {
    try {
        attempt();
        assert(false);
    } catch (const Error &) {
    }
}

Word digest(const Layout &layout) {
    Word result = 2166136261u;
    for (auto tile : layout.cells)
        for (int n : {tile.x, tile.y, tile.terrain, tile.height, tile.event})
            result = (result ^ static_cast<Word>(n)) * 16777619u;
    return result;
}

void successful(const Inputs &files, const Pair &pair) {
    Probe slots;
    struct Case {
        Word seed, rows;
        std::size_t cells, pieces;
        float archY;
    };
    constexpr Case first{1871, 0x8932bcaau, 53, 91, 3072};
    constexpr Case second{66468, 0x38e90305u, 53, 91, 2560};
    constexpr Case small{5934, 0xde91762fu, 31, 57, 1536};
    for (auto test : {first, second, small, first}) {
        slots.complete = false;
        slots.assigned.fill(0);
        auto layout = generate(files, pair, slots, test.seed);
        slots.restored();
        assert(slots.complete && slots.assigned == layout.roots);
        for (Word id : layout.roots)
            assert(id != 0);
        assert(layout.cells.size() == test.cells && layout.pieces.size() == test.pieces);
        // Full x/y/terrain/height/event rows independently derived by verify_rooms.Probe.
        assert(digest(layout) == test.rows);
        auto arch = std::find_if(layout.pieces.begin(), layout.pieces.end(),
                                 [](Piece p) { return p.base == 0x2d5d6; });
        assert(arch != layout.pieces.end() && arch->x == 1024 && arch->z == 2048);
        assert(arch->y == test.archY);
    }
}

void refusals(const Inputs &files, const Pair &pair) {
    Probe slots;
    reject([&] { generate(files, pair, slots, 0); });
    auto damaged = files;
    damaged.data.pop_back();
    reject([&] { generate(damaged, pair, slots, 1871); });
    slots.host.write(1905, 7);
    reject([&] { generate(files, pair, slots, 1871); });
    assert(slots.writes == 0 && slots.host.read(1905) == 7);
    slots.host.write(1905, 0);

    // Seed 1 terminates its original digger without creating a room.
    reject([&] { generate(files, pair, slots, 1); });
    assert(slots.complete && slots.writes > 90);
    slots.restored();

    // A valid keyed room with a four-way passage has no matching kit piece.
    slots.complete = false;
    reject([&] { generate(files, pair, slots, 33257); });
    assert(slots.complete);
    slots.restored();

    // Replace the events handle after the last digger finishes.
    slots.complete = false;
    slots.corrupt = true;
    reject([&] { generate(files, pair, slots, 1871); });
    assert(slots.complete);
    slots.restored();
}
} // namespace

int main(int argc, char **argv) {
    assert(argc == 2);
    const path dir = argv[1];
    auto raw = readFile(dir / "pair.bin");
    auto pair = parse(raw);
    const Inputs files{readFile(dir / "chain.bin"), readFile(dir / "tunnel.bin"),
                       readFile(dir / "events.bin"), readFile(dir / "generator.bin"),
                       readFile(dir / "rooms.bin")};
    successful(files, pair);
    refusals(files, pair);
}
