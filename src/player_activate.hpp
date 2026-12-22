#pragma once
#include "activate_probe.hpp"
#include "activation_block.hpp"
#include "player_play.hpp"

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
                          void *ref, Bytes code, udf::Instance &state, std::string &evidence) {
    require(native::actionRef(ref) == player, "activated by another reference");
    auto game = play::untouched(quest, base);
    require(!code.empty(), "missing gate search for activation");
    play::preflight(base, quest);
    auto cell = native::Search::fromGame(base, quest);
    SearchTrial finder(code, cell);
    const bool before = opened(state);
    auto result = press(events, open, quest, game, state, &finder);
    evidence = finder.trace();
    require(evidence.empty() == (before == opened(state)), "missing or unexpected gate search");
    // The attached private script stayed off for this activation as well.
    play::untouched(quest, base);
    return result;
}
} // namespace bridge::probe::activate
