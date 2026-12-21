#include "play_probe.hpp"
#include <cassert>
#include <fstream>
#include <iterator>

using namespace bridge;
namespace {
constexpr Word quest = 0x0d000ed3, button = 0x0d000f32, gateId = 0x0d000f31;
struct Game {
    int inventory[3]{};
    Word parentId = gateId;
    bool stale{}, ignored{};
    std::string events;
    int count(Word key) const { return inventory[key - 0x0d000f40]; }
    std::string_view name(Word id) const {
        assert(id == 0x0d000f40);
        return "Gold Key";
    }
    void message(std::string_view text) {
        assert(text == "You need a Gold Key to open this lock.");
        events += 'M';
    }
    void remove(Word owner, Word key, Word amount) {
        assert(owner == 20 && key == 0x0d000f40 && amount == 1);
        events += 'R';
        if (!ignored)
            --inventory[0];
    }
    void check(Word ref) const {
        require((ref == gateId && !stale) || ref == button, "invalid target");
    }
    Word parent(Word ref) const {
        assert(ref == button);
        return parentId;
    }
    void play(Word owner, Word group, Word flags) {
        assert(group == 3 && flags == 1 && (owner == button || owner == gateId));
        assert(inventory[0] == 0 && inventory[1] == 1);
        events += owner == button ? 'S' : 'G';
    }
};
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe play accepted");
}
void trials(Bytes raw) {
    Game game;
    auto run = [&](Word i, Word owner = quest) { return probe::play::run(raw, owner, i, game); };
    reject([&] { run(0, 0x0d000ed4); });
    reject([&] { run(1); });
    reject([&] { run(3); });
    assert(run(0) == "unlock gold 218107603 20 218107698 218107697 0 0 0 0 0");
    game.inventory[1] = 1;
    assert(run(1) == "unlock gold 218107603 20 218107698 218107697 0 1 0 0 0");
    assert(game.events == "MM");
    game.inventory[0] = 1;
    game.parentId = 0x0d000f34;
    reject([&] { run(2); });
    game.parentId = gateId;
    game.stale = true;
    reject([&] { run(2); });
    assert(game.events == "MM" && game.inventory[0] == 1);
    game.stale = false;
    assert(run(2) == "unlock gold 218107603 20 218107698 218107697 1 1 0 1 2");
    assert(game.events == "MMRSG" && game.inventory[0] == 0 && game.inventory[1] == 1);
    reject([&] { run(2); });
    game.ignored = true;
    game.inventory[0] = 1;
    reject([&] { run(2); });
    assert(game.events == "MMRSGR");
}
void malformed(Bytes raw) {
    auto bad = [&](Word pos, std::uint8_t value, std::string_view events) {
        std::vector<std::uint8_t> data(raw.begin(), raw.end());
        auto &byte = data.at(data.size() - 362 + pos);
        assert(byte != value);
        byte = value;
        Game game;
        game.inventory[0] = game.inventory[1] = 1;
        reject([&] { probe::play::run(data, quest, 2, game); });
        assert(game.events == events);
    };
    for (auto pos : {231, 233, 235, 236, 239})
        bad(pos, 4, "R");
    bad(259, 9, "RS");  // Unbound function ID.
    bad(268, 4, "RS");  // Wrong argument to GetGate.
    bad(284, 3, "RS");  // Switch instead of gate.
    bad(292, 0, "RS");  // Wrong explicit animation.
    bad(295, 0, "RS");  // Wrong flag.
    bad(313, 7, "RSG"); // Wrong quest.
    bad(316, 0, "RSG"); // Unknown quest variable.
}
} // namespace
int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream in(argv[1], std::ios::binary);
    std::vector<std::uint8_t> data{std::istreambuf_iterator<char>(in), {}};
    trials(data);
    malformed(data);
}
