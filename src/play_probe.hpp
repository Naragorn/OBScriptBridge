#pragma once
#include "effect_probe.hpp"
#include "search_probe.hpp"

namespace bridge::probe::play {
constexpr Word getGate = 0x0151a3b5;
constexpr effects::Counts inventory[]{{0, 0, 0}, {0, 1, 0}, {1, 1, 0}};

// The private cell has two gates with the same base. The legacy trial uses
// the parent directly. With a search binding it is only a safety check.
template <class Backend> class Scene final : public udf::World {
    Backend &game;
    const effects::Trial<Backend> &trial;
    Word quest, prefix;
    bool linked{};
    GateFinder *finder;
    bool activated;
    effects::Counts after;
    Word known;

  public:
    Word plays{};
    Scene(Backend &backend, const effects::Trial<Backend> &checks, Word id, GateFinder *search,
          bool event = false, effects::Counts left = inventory[1], Word keys = 3)
        : game(backend), trial(checks), quest(id), prefix(id & 0xff000000), finder(search),
          activated(event), after(left), known(keys) {}
    udf::Form caller(const udf::Environment &env) const override { return env.resolve(1); }
    udf::Form actor(const udf::Environment &env) const override {
        require(activated, "no activating reference");
        return env.resolve(0x14);
    }
    bool binds(Word source) const override { return source == getGate; }
    udf::Datum invoke(const udf::Environment &env, Word source,
                      std::span<const udf::Datum> args) override {
        require(binds(source) && plays == 1 && !linked && args.size() == 1 &&
                    args.front().form() == caller(env),
                "unexpected gate lookup");
        auto gate =
            finder ? env.fromLoaded(finder->find(args.front().form().id())) : env.resolve(2);
        require(game.parent(args.front().form().id()) == gate.id(), "gate parent changed");
        linked = true;
        return gate;
    }
    int scalar(Word owner, Word slot) const override {
        require(owner == quest && slot == 604 && plays == 2, "unexpected quest variable");
        return 0; // MOO.XPloaded in the private profile without XP.
    }
    void play(Word owner, Word group, Word flags) override {
        bool gate = plays == 1;
        require(plays < 2 && linked == gate && owner == (prefix | (gate ? 0xf31 : 0xf32)) &&
                    trial.result() == "remove 1" && effects::counts(game, prefix, known) == after,
                "unexpected keyhole animation");
        game.play(owner, group, flags);
        ++plays;
    }
};

template <class Backend>
std::string run(Bytes raw, Word quest, Word attempt, Backend &game, GateFinder *finder = nullptr) {
    auto prefix = quest & 0xff000000;
    require(prefix && prefix != 0xff000000 && quest == (prefix | 0xed3), "wrong gate quest");
    require(attempt < 3 && effects::counts(game, prefix) == inventory[attempt],
            "unexpected unlock inventory");
    Word button = prefix | 0xf32, gate = prefix | 0xf31, gold = prefix | 0xf40;
    game.check(button);
    game.check(gate);
    require(game.parent(button) == gate, "missing gate link");
    const udf::Mapping links[]{{0x14, 0x14},
                               {1, button},
                               {2, gate},
                               {0x01000ed3, quest},
                               {effects::keys[0], gold},
                               {effects::keys[2], prefix | 0xf42}};
    const auto &before = inventory[attempt];
    effects::Trial trial(game, gold, before[0]);
    Scene scene(game, trial, quest, finder);
    udf::Environment env(links, {}, nullptr, &trial, &trial, &scene);
    Word opened{};
    eachScript(raw, 1, [&](const udf::Script &script) {
        require(script.body.id == 0x01521173, "wrong opener");
        auto result = udf::call(env, script,
                                {env.resolve(0x14), env.resolve(1), env.resolve(effects::keys[0])});
        require(result.number() == before[0], "wrong open return");
        opened = static_cast<Word>(result.number());
    });
    require(scene.plays == 2 * opened &&
                (opened || trial.result() == "message You need a Gold Key to open this lock."),
            "incomplete keyhole effects");
    auto after = effects::counts(game, prefix);
    require(after == inventory[attempt == 0 ? 0 : 1], "wrong inventory after unlock");
    std::ostringstream line;
    line << "unlock gold " << quest << " 20 " << button << ' ' << gate << ' ' << before[0] << ' '
         << before[1] << ' ' << after[0] << ' ' << opened << ' ' << scene.plays;
    return line.str();
}

#ifndef _WIN32
struct HostGame {
    effects::Counts items{};
    int count(Word key) const { return items.at((key & 0xffffff) - 0xf40); }
    std::string_view name(Word) const { return "Gold Key"; }
    void message(std::string_view) {}
    void remove(Word, Word, Word) { --items[0]; }
    void check(Word) const {}
    Word parent(Word ref) const { return ref - 1; }
    void play(Word, Word, Word) {}
    Word button{};
    Word first(Word) const { return button; }
    Word next() const { return button - 1; }
    Word base(Word ref) const { return ref == button ? 0x228b7 : 0x1e7a5; }
};

inline void host(Bytes raw, Word quest, std::ostream &out, Bytes searchCode, std::ostream &trace) {
    HostGame game;
    game.button = (quest & 0xff000000) | 0xf32;
    SearchTrial finder(searchCode, game);
    for (Word i = 0; i < 3; ++i) {
        game.items = inventory[i];
        out << run(raw, quest, i, game, &finder) << '\n';
    }
    out << "PASS 3 2 1\n";
    trace << finder.trace() << '\n';
}
#endif
} // namespace bridge::probe::play
