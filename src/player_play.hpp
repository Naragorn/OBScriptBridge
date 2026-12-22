#pragma once
#include "native_play.hpp"
#include "play_probe.hpp"
#include "player_effects.hpp"
#include "search_native.hpp"
#include <cmath>

namespace bridge::probe::play {
struct Player : effects::Player {
    native::PlayGroup groups;
    void check(Word ref) const { groups.check(ref); }
    Word parent(Word ref) const { return groups.parent(ref); }
    udf::Model model(Word ref) const { return groups.model(ref); }
    void play(Word owner, Word group, Word flags) const { groups.play(owner, group, flags); }
};

// A duplicate base before the keyed gate would make MOO choose a plate
// gate. Refuse that room before allowing an irreversible inventory change.
inline void preflight(std::uintptr_t base, Word quest) {
    auto cell = native::Search::fromGame(base, quest);
    auto prefix = quest & 0xff000000;
    require(cell.base(prefix | 0xf32) == 0x228b7, "wrong search switch");
    for (Word ref = cell.first(18); ref; ref = cell.next()) {
        if (cell.base(ref) == 0x1e7a5) {
            if (ref != (prefix | 0xf31))
                throw Error("first matching gate is " + std::to_string(ref));
            return;
        }
    }
    throw Error("missing keyed gate in cell");
}

// The private translated scripts of the switch and the gate changed nothing.
// The switch script counts an attempt before it can consume a key, show its
// message or set the latch. On an open latch it does nothing and leaves no
// trace. Then only ActivationBlock keeps it off.
inline Player unused(Word quest, std::uintptr_t base, Lock lock = {}) {
    Player game{{native::lookupForBuild(base), quest, gate::Reader::fromGame(base),
                 native::Removal::fromGame(base, quest, lock)},
                native::PlayGroup::fromGame(base, quest, 44, lock)};
    auto prefix = quest & 0xff000000;
    for (Word slot : {2, 3})
        require(!game.inventory.variable(prefix | 0xf32, slot), "switch already activated");
    require(!game.inventory.variable(prefix | 0xf31, 2), "gate already activated");
    return game;
}

inline Player untouched(Word quest, std::uintptr_t base) {
    auto game = unused(quest, base);
    require(!game.inventory.variable((quest & 0xff000000) | 0xf32, 1), "switch already activated");
    return game;
}

// A request also needs the player at the gold switch.
inline Player approach(Word quest, std::uintptr_t base, void *player) {
    // Same pinned seed and position fields as the gate plan and position reader.
    auto x = native::field<float>(player, 0x64), y = native::field<float>(player, 0x68),
         z = native::field<float>(player, 0x6c);
    require(std::hypot(x - 512, y - 4184) <= 160 && z >= 2040 && z <= 2100,
            "player away from keyhole");
    return untouched(quest, base);
}

inline std::string live(Bytes raw, Word quest, Word attempt, std::uintptr_t base, void *player,
                        Bytes code, std::string &evidence) {
    auto game = approach(quest, base, player);
    if (code.empty())
        return run(raw, quest, attempt, game);
    preflight(base, quest);
    auto cell = native::Search::fromGame(base, quest);
    SearchTrial finder(code, cell);
    auto result = run(raw, quest, attempt, game, &finder);
    evidence = finder.trace();
    require(evidence.empty() == (attempt != 2), "missing or premature search");
    return result;
}
} // namespace bridge::probe::play
