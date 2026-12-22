#pragma once
#include "activate_probe.hpp"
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
} // namespace bridge::probe::activate
