#pragma once
#include "effect_probe.hpp"
#include "key_name.hpp"
#include "native_remove.hpp"

namespace bridge::probe::effects {
struct Player {
    native::Lookup lookup;
    Word quest;
    gate::Reader inventory;
    native::Removal actions;
    int count(Word key) const { return inventory.count(key); }
    std::string_view name(Word key) const { return native::keyName(lookup, quest, key); }
    void message(std::string_view text) const { actions.message(text); }
    void remove(Word owner, Word item, Word amount) const { actions.remove(owner, item, amount); }
};

inline std::string live(Bytes raw, Word quest, Word step, std::string_view command,
                        std::uintptr_t base) {
    Player game{native::lookupForBuild(base), quest, gate::Reader::fromGame(base),
                native::Removal::fromGame(base, quest)};
    return run(raw, quest, step, command, game);
}
} // namespace bridge::probe::effects
