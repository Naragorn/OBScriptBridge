#pragma once
#include "lock_kind.hpp"
#include "ref_fixture.hpp"
#include <sstream>

namespace bridge::probe::effects {
// Gold, silver, iron and bronze. Bronze stays zero in overlays without it.
using Counts = std::array<int, 4>;
struct Case {
    Word color;
    Counts before;
};
constexpr Case trials[]{{2, {0, 0, 0}}, {0, {0, 1, 0}}, {0, {1, 1, 0}},
                        {0, {0, 1, 0}}, {1, {0, 1, 0}}, {1, {0, 0, 0}}};
constexpr std::string_view commands[]{"effect gold", "effect silver", "effect iron"};
inline constexpr auto &keys = Lock::sources;

template <class Backend> Counts counts(Backend &game, Word prefix, Word known = 3) {
    Counts result{};
    for (Word i = 0; i < known; ++i)
        result[i] = game.count(prefix | (0xf40 + i));
    return result;
}

// Restrict the game adapter to one operation on the selected key, after
// the original script queried its quantity for this player in this call.
template <class Backend> class Trial final : public udf::InventorySource, public udf::EffectSink {
    Backend &game;
    Word expected;
    int amount;
    mutable bool read{};
    bool acted{};
    std::string evidence;

  public:
    Trial(Backend &backend, Word item, int n) : game(backend), expected(item), amount(n) {}
    int itemCount(Word container, Word item) const override {
        require(!read && container == 0x14 && item == expected, "unexpected key query");
        auto count = game.count(item);
        require(count == amount, "inventory changed before key check");
        read = true;
        return count;
    }
    std::string_view formName(Word item) const override {
        require(read && !acted && !amount && item == expected, "unexpected key name");
        return game.name(item);
    }
    void message(std::string_view text) override {
        require(read && !acted && !amount, "unexpected key message");
        acted = true;
        game.message(text);
        evidence = "message ";
        evidence += text;
    }
    void remove(Word container, Word item, Word quantity) override {
        require(read && !acted && amount >= 1 && container == 0x14 && item == expected &&
                    quantity == 1,
                "unexpected key consumption");
        acted = true;
        game.remove(container, item, quantity);
        evidence = "remove 1";
    }
    bool idle() const { return !read && !acted; }
    const std::string &result() const {
        require(acted && !evidence.empty(), "missing key effect");
        return evidence;
    }
};

inline void execute(const udf::Script &script, const udf::Environment &env, Word key,
                    bool present) {
    require(script.body.id == 0x01521173, "unexpected effect function");
    try {
        auto result = udf::call(env, script, {env.resolve(0x14), env.resolve(1), env.resolve(key)});
        require(!present && result.number() == 0, "unexpected keyhole return");
    } catch (const udf::PendingCommand &effect) {
        require(present && effect.script == script.body.id && effect.offset == 227 &&
                    effect.opcode == 0x1013 && !effect.receiver,
                "unexpected command after key check");
    }
}

template <class Backend>
std::string run(Bytes raw, Word quest, Word step, std::string_view request, Backend &game) {
    auto prefix = quest & 0xff000000;
    require(prefix && prefix != 0xff000000 && quest == (prefix | 0xed3), "unexpected effect quest");
    require(step >= 4 && step <= 19 && (step - 4) % 3 == 0, "unexpected effect step");
    auto [color, before] = trials[(step - 4) / 3];
    require(request == commands[color] && counts(game, prefix) == before,
            "unexpected player key state");
    const udf::Mapping links[]{{0x14, 0x14},
                               {1, prefix | (color == 1 ? 0xf39 : 0xf32)},
                               {keys[0], prefix | 0xf40},
                               {keys[1], prefix | 0xf41},
                               {keys[2], prefix | 0xf42}};
    auto target = links[2 + color];
    Trial trial(game, target.loaded, before[color]);
    udf::Environment env(links, {}, nullptr, &trial, &trial);
    eachScript(raw, 1, [&](const udf::Script &script) {
        execute(script, env, target.source, before[color] != 0);
    });
    auto after = counts(game, prefix);
    auto expected = before;
    expected[color] = 0;
    require(after == expected, "wrong key balance after effect");
    std::ostringstream result;
    result << step << ' ' << request << ' ' << quest << " 20 " << target.loaded;
    for (auto balance : {before, after})
        for (int n : std::span(balance).first(3))
            result << ' ' << n;
    result << ' ' << trial.result();
    if (before[color])
        result << " stop227";
    return result.str();
}

#ifndef _WIN32
inline void host(Bytes raw, Word quest, std::ostream &out) {
    struct Game {
        Counts inventory{};
        int count(Word item) const { return inventory.at((item & 0xffffff) - 0xf40); }
        std::string_view name(Word item) const {
            constexpr std::string_view names[]{"Gold Key", "Silver Key", "Iron Key"};
            return names[(item & 0xffffff) - 0xf40];
        }
        void message(std::string_view) {}
        void remove(Word, Word item, Word quantity) {
            inventory.at((item & 0xffffff) - 0xf40) -= int(quantity);
        }
    } game;
    for (Word i = 0; i < 6; ++i) {
        if (i == 1)
            ++game.inventory[1];
        if (i == 2)
            ++game.inventory[0];
        out << run(raw, quest, 4 + 3 * i, commands[trials[i].color], game) << '\n';
    }
    out << "PASS 6 4 2\n";
}
#endif
} // namespace bridge::probe::effects
