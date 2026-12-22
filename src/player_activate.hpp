#pragma once
#include "activate_probe.hpp"
#include "activation_block.hpp"
#include "player_play.hpp"
#include "saved_switch.hpp"

namespace bridge::probe::activate {
// Synchronous on the game thread. The request stands in for the engine's
// activation. The switch's attached private script never runs.
inline std::string live(Bytes events, Bytes open, Word quest, Word attempt, std::uintptr_t base,
                        void *player, Bytes code, udf::Instance &state, std::string &evidence) {
    auto game = play::approach(quest, base, player);
    require(!code.empty(), "missing gate search for activation");
    play::preflight(base, quest);
    auto cell = native::Search::fromGame(base, quest);
    SearchTrial finder(code, cell);
    auto result = run(events, open, quest, attempt, game, state, &finder);
    evidence = finder.trace();
    require(evidence.empty() == (attempt != 2), "missing or unexpected gate search");
    return result;
}

// The engine activated the switch and vouches for reach and line of sight.
// It calls from inside its script runner, as xOBSE's own events do.
inline std::string engine(Bytes events, Bytes open, Word quest, std::uintptr_t base, void *player,
                          void *ref, Bytes code, Lock lock, std::string &evidence) {
    require(native::actionRef(ref) == player, "activated by another reference");
    auto game = play::unused(quest, base, lock);
    require(!code.empty(), "missing gate search for activation");
    play::preflight(base, quest);
    auto cell = native::Search::fromGame(base, quest);
    SearchTrial finder(code, cell, lock);
    native::SavedSwitch latch(game.inventory, (quest & 0xff000000) | 0xf32);
    const bool before = latch.read();
    auto result = saved(events, open, quest, game, latch, &finder, lock);
    evidence = finder.trace();
    require(evidence.empty() == (before == latch.read()), "missing or unexpected gate search");
    // The attached private script had no effect during this activation either.
    play::unused(quest, base, lock);
    return result;
}
} // namespace bridge::probe::activate
