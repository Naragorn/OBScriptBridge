#include "encounter_trial.hpp"
#include <cassert>

using namespace bridge;
namespace {
constexpr Word prefix = 0xd000000;
struct Actors {
    Word boss, grunt;
    encounter::State read(Word id, Word base, Word item) const {
        const auto i = id - prefix - 0xf60;
        assert(base == (i == boss ? 0x1e5ecu : grunt));
        assert(item == (prefix | 0xf40));
        return {false, false, 1, true, true, 64, 256, 512, i == boss};
    }
    int count(Word id, Word item) const {
        if (id == 20) {
            assert(item == 0x98496);
            return 2;
        }
        assert(id >= prefix + 0xf60);
        if (item == 0x98496)
            return 3;
        assert(item == prefix + 0xf41);
        return 4;
    }
};
struct Gates {
    int variable(Word id, Word slot) const {
        assert(id == prefix + 0xf33 && slot == 8);
        return 5;
    }
};
void run(Word seed, Word n, Word boss, Word grunt) {
    auto entry = encounter::roster(seed);
    assert(entry.boss == boss && entry.count == n && entry.grunt == grunt);
    auto observed = encounter::snapshot(Actors{boss, grunt}, Gates{}, prefix | 0xed3, entry);
    std::string expected = " 2 5";
    for (Word i = 0; i < n; ++i)
        expected += std::string(" 0 0 1 4 3 1 1 ") + (i == boss ? "1" : "0") + " 64 256 512";
    assert(observed == expected);
}
} // namespace
int main() {
    constexpr auto gold = "dddd77b5920b9a45624339a7cd0bf58000ba168caf77cdd57a86c7d381ba5ed0";
    constexpr auto silver = "5287da9f7ff6273d8003baf36298f81414ef327805c1c73405e9e14d058e005a";
    assert(!encounter::fixture("unknown", 1871).count);
    for (auto digest : {gold, silver}) {
        const auto seed = std::string_view(digest) == gold ? 1871u : 66468u;
        assert(encounter::fixture(digest, seed).seed == seed);
        try {
            encounter::fixture(digest, seed == 1871 ? 66468 : 1871);
            assert(false);
        } catch (const Error &) {
        }
    }
    run(1871, 7, 5, 0x1e5ea);
    run(66468, 4, 1, 0x1e5f4);
    for (auto invalid : {0u, 42u, 99999u}) {
        try {
            encounter::roster(invalid);
            assert(false);
        } catch (const Error &) {
        }
    }
}
