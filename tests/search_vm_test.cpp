#include "search_vm.hpp"
#include <cassert>
#include <fstream>
#include <iterator>

using namespace bridge;
namespace {
constexpr Word button = 0xfe000120, door = 0xfe000121, duplicate = 0xfe000122;
struct Cell {
    Word role = 1720, match = 2, rows = 3, sizeCalls{}, index{}, starts{}, advances{};
    std::array<Word, 4> refs{button, door, duplicate, 0};

    Word size(Word slot) {
        assert(slot == 1706);
        ++sizeCalls;
        return rows;
    }
    Word at(Word slot, Word i) const {
        assert(i && i < rows);
        if (slot == 1706)
            return i == match ? 0x80000002 : 0x80000003;
        assert(slot == 1707 || (slot >= 1717 && slot <= 1720));
        return slot == role && i == match ? 0x80000001 : 0;
    }
    Word base(Word ref) const {
        assert(ref == button || ref == door || ref == duplicate);
        return ref == button ? 0x80000001 : 0x80000002;
    }
    Word first(Word type) {
        assert(type == 18);
        ++starts;
        return refs[index = 0];
    }
    Word next() {
        ++advances;
        return refs.at(++index);
    }
};
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe gate search");
}
void select(Bytes raw) {
    for (Word role : {1707, 1717, 1718, 1719, 1720}) {
        Cell game;
        game.role = role;
        assert(search::run(raw, button, game) == door);
        assert(game.sizeCalls == 1 && game.starts == 1 && game.advances == 1);
    }
    Cell game;
    game.match = 1;
    game.refs = {duplicate, door};
    assert(search::run(raw, button, game) == duplicate);
    assert(game.starts == 1 && !game.advances);
    game.refs = {button, 0};
    assert(!search::run(raw, button, game));
    assert(game.advances == 1);
    game.refs = {};
    assert(!search::run(raw, button, game));
    assert(game.advances == 1);
    // No mapping leaves the last button base in the original local.
    game.match = 0;
    game.refs = {door, button};
    assert(search::run(raw, button, game) == button);
    game.rows = 1;
    assert(!search::run(raw, button, game));
    game.rows = 0;
    assert(!search::run(raw, button, game));
}
void malformed(Bytes raw) {
    Cell game;
    reject([&] { search::run(raw, 0, game); });
    reject([&] { search::run(raw.first(raw.size() - 1), button, game); });
    game.rows = 65536;
    reject([&] { search::run(raw, button, game); });
    for (Word offset : {16, 23, 31, 57, 91, 104, 116, 121, 260, 288, 298, 348, 360, 388}) {
        Cell test;
        std::vector<std::uint8_t> data(raw.begin(), raw.end());
        data.at(data.size() - 392 + offset) = 0xff;
        reject([&] { search::run(data, button, test); });
    }
}
} // namespace
int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream in(argv[1], std::ios::binary);
    std::vector<std::uint8_t> raw{std::istreambuf_iterator<char>(in), {}};
    select(raw);
    malformed(raw);
}
