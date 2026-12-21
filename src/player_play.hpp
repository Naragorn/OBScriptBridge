#pragma once
#include "native_play.hpp"
#include "play_probe.hpp"
#include "player_effects.hpp"
#include <cmath>

namespace bridge::probe::play {
struct Player : effects::Player {
    native::PlayGroup groups;
    void check(Word ref) const { groups.check(ref); }
    Word parent(Word ref) const { return groups.parent(ref); }
    void play(Word owner, Word group, Word flags) const { groups.play(owner, group, flags); }
};

inline std::string live(Bytes raw, Word quest, Word attempt, std::uintptr_t base, void *player) {
    // Same pinned seed and position fields as the gate plan and position reader.
    auto x = native::field<float>(player, 0x64), y = native::field<float>(player, 0x68),
         z = native::field<float>(player, 0x6c);
    require(std::hypot(x - 512, y - 4184) <= 160 && z >= 2040 && z <= 2100,
            "player away from keyhole");
    Player game{{native::lookupForBuild(base), quest, gate::Reader::fromGame(base),
                 native::Removal::fromGame(base, quest)},
                native::PlayGroup::fromGame(base, quest)};
    auto prefix = quest & 0xff000000;
    for (Word slot : {1, 2, 3})
        require(!game.inventory.variable(prefix | 0xf32, slot), "switch already activated");
    require(!game.inventory.variable(prefix | 0xf31, 2), "gate already activated");
    return run(raw, quest, attempt, game);
}
} // namespace bridge::probe::play
