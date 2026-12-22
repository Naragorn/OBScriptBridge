#include "effect_probe.hpp"
#include <cassert>
#include <fstream>
#include <iterator>

using namespace bridge;
namespace {
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe trial command");
}
struct Fake {
    int quantities[3]{};
    bool discard{}, extra{};
    Word calls{};
    int count(Word key) const { return quantities[key - 0x0d000f40]; }
    std::string_view name(Word) const { return "Gold Key"; }
    void remove(Word owner, Word key, Word amount) {
        ++calls;
        assert(owner == 20 && key == 0x0d000f40 && amount == 1);
        if (!discard)
            --quantities[0];
        if (extra)
            --quantities[1];
    }
    void message(std::string_view text) {
        ++calls;
        assert(text == "You need a Gold Key to open this lock.");
    }
};
} // namespace
int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream in(argv[1], std::ios::binary);
    std::vector<std::uint8_t> data{std::istreambuf_iterator<char>(in), {}};
    Fake inventory;
    auto run = [&](unsigned step, std::string_view request, Word quest = 0x0d000ed3) {
        return probe::effects::run(data, quest, step, request, inventory);
    };
    for (auto invalid : {0, 3, 5, 8, 21, 22})
        reject([&] { run(invalid, "effect gold"); });
    reject([&] { run(4, "effect gold"); });
    reject([&] { run(7, "effect gold extra"); });
    reject([&] { run(7, "effect gold", 0xff000ed3); });
    reject([&] { run(7, "effect gold"); });
    reject([&] { run(10, "effect gold"); });
    assert(!inventory.calls);
    inventory.quantities[1] = 1;
    assert(run(7, "effect gold") == "7 effect gold 218107603 20 218107712 0 1 0 0 1 0 message You "
                                    "need a Gold Key to open this lock.");
    inventory.quantities[0] = 1;
    inventory.discard = true;
    reject([&] { run(10, "effect gold"); });
    assert(inventory.calls == 2);
    inventory.discard = false;
    assert(run(10, "effect gold") ==
           "10 effect gold 218107603 20 218107712 1 1 0 0 1 0 remove 1 stop227");
    reject([&] { run(10, "effect gold"); });
    assert(inventory.calls == 3);
    inventory.quantities[0] = 1;
    inventory.extra = true;
    reject([&] { run(10, "effect gold"); });
    assert(inventory.calls == 4);
    // Consuming needs at least one counted key.
    for (int owned : {0, 1, 2}) {
        Fake game;
        game.quantities[0] = owned;
        probe::effects::Trial trial(game, 0x0d000f40, owned);
        assert(trial.itemCount(0x14, 0x0d000f40) == owned);
        auto consume = [&] { trial.remove(0x14, 0x0d000f40, 1); };
        owned ? consume() : reject(consume);
        assert(game.calls == (owned ? 1u : 0u));
    }
}
