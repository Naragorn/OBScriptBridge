#pragma once
#include "play_probe.hpp"

namespace bridge::probe::activate {
constexpr Word selector = 0x01517a98, opener = 0x01521173, script = 0x0151aa8c, onActivate = 2;
constexpr Word keySlot = 2, openSlot = 5;
// The fourth activation repeats the event on the opened switch.
constexpr effects::Counts inventory[]{{0, 0, 0}, {0, 1, 0}, {1, 1, 0}, {0, 1, 0}};

// One live model string per event. The script alone maps it to a key.
template <class Backend> class Model final : public udf::ObjectSource {
    const Backend &game;
    Word target;
    mutable std::string path;

  public:
    mutable Word base{}, queries{};
    Model(const Backend &backend, Word ref) : game(backend), target(ref) {}
    udf::Model model(Word loaded) const override {
        require(loaded == target, "unexpected model receiver");
        auto result = game.model(loaded);
        if (!queries++) {
            base = result.base;
            path = result.path;
        }
        require(result.base == base && result.path == path, "changed switch model");
        return {base, path};
    }
    std::string trace() const {
        require(queries && !path.empty(), "missing model comparison");
        std::ostringstream out;
        out << base << ' ' << queries << ' ';
        constexpr char hex[] = "0123456789abcdef";
        for (unsigned char c : path)
            out << hex[c >> 4] << hex[c & 15];
        return out.str();
    }
};

inline bool opened(const udf::Instance &state) {
    if (state.empty())
        return false;
    const auto value = state.number(openSlot);
    require(value == 0 || value == 1, "unexpected switch latch");
    return value == 1;
}

// Run the uncut OnActivate body with the player as the activating reference.
// The lock's key never enters as an argument. It only bounds the effects that
// the native adapter may perform if the scripts select it.
// Any inventory and any number of activations are valid. The latch and the key
// count alone decide which effects this activation may have.
template <class Backend>
std::string press(Bytes events, Bytes open, Word quest, Backend &game, udf::Instance &state,
                  GateFinder *finder = nullptr, Lock lock = {}) {
    lock.check();
    auto prefix = quest & 0xff000000;
    require(prefix && prefix != 0xff000000 && quest == (prefix | 0xed3), "wrong event quest");
    const auto before = effects::counts(game, prefix, lock.keys);
    const bool repeat = opened(state), unlock = !repeat && before[lock.kind] > 0;
    auto left = before;
    left[lock.kind] -= unlock;
    Word button = prefix | 0xf32, gate = prefix | 0xf31, key = lock.key(prefix);
    game.check(button);
    game.check(gate);
    require(game.parent(button) == gate, "missing gate link");
    // Without a bronze key in the overlay a stock model stops right there.
    const udf::Mapping links[]{{0x14, 0x14},
                               {1, button},
                               {2, gate},
                               {0x01000ed3, quest},
                               {effects::keys[0], prefix | 0xf40},
                               {effects::keys[1], prefix | 0xf41},
                               {effects::keys[2], prefix | 0xf42},
                               {effects::keys[3], prefix | 0xf43}};
    effects::Trial trial(game, key, before[lock.kind]);
    play::Scene scene(game, trial, quest, finder, true, left, lock.keys);
    // Publish the switch locals only after every check of this activation.
    auto next = state;
    Model model(game, button);
    withScript(events, 2, selector, [&](const udf::Script &select) {
        withScript(open, 1, opener, [&](const udf::Script &unlocking) {
            withScript(events, 2, script, [&](const udf::Script &activation) {
                const udf::Script functions[]{select, unlocking};
                udf::Environment env(std::span<const udf::Mapping>(links).first(4 + lock.keys),
                                     functions, &model, &trial, &trial, &scene);
                udf::event(env, activation, next, onActivate);
            });
        });
    });
    require(next.form(keySlot) == key, "wrong key selected");
    const bool unlocked = opened(next);
    require(unlocked == (unlock || repeat) && scene.plays == (unlock ? 2u : 0u),
            "incomplete activation");
    require(repeat ? trial.idle()
                   : trial.result() == (unlock ? "remove 1" : "message " + lock.refusal()),
            "unexpected activation effect");
    auto after = effects::counts(game, prefix, lock.keys);
    require(after == left, "wrong inventory after activation");
    std::ostringstream line;
    line << "activate " << quest << " 20 " << button << ' ' << gate << ' ' << next.form(keySlot)
         << ' ' << model.trace();
    for (auto balance : {before, after})
        for (int n : std::span(balance).first(lock.keys == 4 ? 4 : 2))
            line << ' ' << n;
    line << ' ' << repeat << ' ' << unlocked << ' ' << scene.plays << ' '
         << (repeat   ? "idle"
             : unlock ? "remove"
                      : "message");
    state = std::move(next);
    return line.str();
}

// One activation whose latch belongs to the save. The script derives `mykey`
// from the model on every activation, so `open` is its only lasting state.
template <class Backend, class Latch>
std::string saved(Bytes events, Bytes open, Word quest, Backend &game, Latch &latch,
                  GateFinder *finder = nullptr, Lock lock = {}) {
    const bool before = latch.read();
    udf::Instance state;
    if (before)
        state = {script, (quest & 0xff000000) | 0xf32, {0., Word{}, 0., 0., 1.}};
    auto result = press(events, open, quest, game, state, finder, lock);
    if (opened(state) != before)
        latch.unlock();
    return result;
}

// The requested trial. Each stage needs its exact inventory and latch.
template <class Backend>
std::string run(Bytes events, Bytes open, Word quest, Word attempt, Backend &game,
                udf::Instance &state, GateFinder *finder = nullptr) {
    auto prefix = quest & 0xff000000;
    require(prefix && prefix != 0xff000000 && quest == (prefix | 0xed3), "wrong event quest");
    require(attempt < 4 && effects::counts(game, prefix) == inventory[attempt],
            "unexpected activation inventory");
    require(state.empty() == (attempt == 0) && opened(state) == (attempt == 3),
            "unexpected switch latch");
    return press(events, open, quest, game, state, finder);
}

#ifndef _WIN32
inline void host(Bytes events, Bytes open, Word quest, std::ostream &out, Bytes searchCode) {
    struct Game : play::HostGame {
        udf::Model model(Word) const {
            return {0x228b7, R"(MOO\Architecture\Event\KeyholeGold.nif)"};
        }
    } game;
    game.button = (quest & 0xff000000) | 0xf32;
    SearchTrial finder(searchCode, game);
    udf::Instance state;
    for (Word i = 0; i < 4; ++i) {
        game.items = inventory[i];
        out << run(events, open, quest, i, game, state, &finder) << '\n';
    }
    out << "search " << finder.trace() << "\nPASS 4 2 1 1\n";
}
#endif
} // namespace bridge::probe::activate
