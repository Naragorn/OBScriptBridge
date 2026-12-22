#include "search_probe.hpp"
#include <cassert>
#include <fstream>
#include <iterator>

using namespace bridge;
namespace {
constexpr Word button = 0xd000f32, gateId = button - 1;
struct Cell {
    Word firstId = button, secondId = gateId, index{};
    Word base(Word ref) const { return ref == button ? 0x228b7 : 0x1e7a5; }
    Word first(Word type) {
        assert(type == 18);
        index = 0;
        return firstId;
    }
    Word next() { return ++index == 1 ? secondId : 0; }
};
} // namespace
int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream in(argv[1], std::ios::binary);
    std::vector<std::uint8_t> data{std::istreambuf_iterator<char>(in), {}};
    Cell cell;
    probe::SearchTrial trial(data, cell);
    assert(trial.find(button) == gateId);
    assert(trial.trace() == "218107698 141495 218107698 141495 218107697 124837");
    cell.firstId = gateId + 3;
    probe::SearchTrial duplicate(data, cell);
    assert(duplicate.find(button) == gateId + 3);
    for (Word kind = 1; kind < 4; ++kind) {
        cell.firstId = button;
        probe::SearchTrial other(data, cell, {kind, 4});
        for (Word slot = 1717; slot <= 1720; ++slot)
            assert(other.at(slot, 1) == (slot == 1720 - kind ? 0x228b7u : 0u));
        assert(other.find(button) == gateId);
    }
    cell.firstId = button;
    cell.secondId = 0;
    probe::SearchTrial missing(data, cell);
    assert(!missing.find(button));
}
