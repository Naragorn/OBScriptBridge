#include "activate_probe.hpp"
#include <algorithm>
#include <cassert>
#include <fstream>
#include <iterator>

using namespace bridge;
namespace {
using Code = std::vector<std::uint8_t>;
constexpr Word quest = 0x0d000ed3, button = 0x0d000f32, gateId = 0x0d000f31;
constexpr std::string_view goldPath = R"(MOO\Architecture\Event\KeyholeGold.nif)";
struct Game {
    int inventory[4]{};
    Lock lock{};
    bool misnamed{};
    std::string path{goldPath}, events;
    bool ignored{}, late{};
    Word linked = gateId, broken{};
    mutable Word reads{};
    Word shift = 0;
    int count(Word key) const { return inventory[key - 0x0d000f40]; }
    std::string_view name(Word id) const {
        assert(id == lock.key(0x0d000000));
        constexpr std::string_view names[]{"Gold Key", "Silver Key", "Iron Key", "Bronze Key"};
        return misnamed ? "Key" : names[lock.kind];
    }
    void message(std::string_view text) {
        constexpr std::string_view texts[]{
            "You need a Gold Key to open this lock.", "You need a Silver Key to open this lock.",
            "You need an Iron Key to open this lock.", "You need a Bronze Key to open this lock."};
        assert(misnamed || text == texts[lock.kind]);
        events += 'M';
        if (late)
            ++inventory[1];
    }
    void remove(Word owner, Word key, Word amount) {
        assert(owner == 20 && key == lock.key(0x0d000000) && amount == 1);
        events += 'R';
        if (!ignored)
            --inventory[lock.kind];
    }
    void check(Word ref) const {
        require((ref == gateId || ref == button) && ref != broken, "invalid target");
    }
    Word parent(Word ref) const {
        assert(ref == button);
        return linked;
    }
    void play(Word owner, Word group, Word flags) {
        assert(group == 3 && flags == 1);
        events += owner == button ? 'S' : 'G';
        if (late && owner == gateId)
            --inventory[1];
    }
    udf::Model model(Word ref) const {
        assert(ref == button);
        return {0x228b7 + (++reads > 1 ? shift : 0), path};
    }
};
template <class F> void reject(F attempt, std::string_view reason = {}) {
    try {
        attempt();
    } catch (const Error &error) {
        if (!reason.empty() && reason != error.what())
            throw Error(std::string("rejected for another reason: ") + error.what());
        return;
    }
    throw Error("unsafe activation accepted");
}
// Two refusals first, then both keys. The next activation may open.
void prepare(Bytes event, Bytes opener, Game &game, udf::Instance &state) {
    probe::activate::run(event, opener, quest, 0, game, state);
    game.inventory[1] = 1;
    probe::activate::run(event, opener, quest, 1, game, state);
    game.inventory[0] = 1;
    game.events.clear();
}
const std::string target =
    "activate 218107603 20 218107698 218107697 218107712 141495 1 "
    "4d4f4f5c4172636869746563747572655c4576656e745c4b6579686f6c65476f6c642e6e6966 ";
void trials(Bytes event, Bytes opener) {
    Game game;
    udf::Instance state;
    auto run = [&](Word i) { return probe::activate::run(event, opener, quest, i, game, state); };
    reject([&] { run(1); });
    reject([&] { run(4); });
    assert(run(0) == target + "0 0 0 0 0 0 0 message");
    // A repeated request may not skip or replay a stage of the trial.
    reject([&] { run(3); });
    game.inventory[1] = 1;
    reject([&] { run(3); }); // Inventory matches, latch does not.
    assert(run(1) == target + "0 1 0 1 0 0 0 message");
    game.inventory[0] = 1;
    assert(run(2) == target + "1 1 0 1 0 1 2 remove");
    assert(game.events == "MMRSG");
    assert(run(3) == target + "0 1 0 1 1 1 0 idle");
    assert(run(3) == target + "0 1 0 1 1 1 0 idle");
    assert(game.events == "MMRSG");
    game.inventory[0] = 1;
    reject([&] { run(2); }); // Already open.
    assert(game.events == "MMRSG" && game.inventory[0] == 1);
}
// The model alone decides. Never accept a key chosen from the inventory.
void selection(Bytes event, Bytes opener) {
    constexpr std::string_view wrong = "unexpected key query", bronze = "unmapped form";
    const std::pair<std::string, std::string_view> cases[]{
        {R"(MOO\Architecture\Event\KeyholeSilver.nif)", wrong},
        {R"(MOO\Architecture\Event\KeyholeIron.nif)", wrong},
        {R"(MOO\Architecture\Event\KeyholeBronze.nif)", bronze},
        {R"(Architecture\Ayleid\Interior\ARSwitch01.NIF)", bronze},
        {"", bronze}};
    for (const auto &[path, reason] : cases) {
        Game game;
        udf::Instance state;
        prepare(event, opener, game, state);
        game.path = path;
        reject([&] { probe::activate::run(event, opener, quest, 2, game, state); }, reason);
        assert(state.number(5) == 0);
        assert(game.events.empty() && game.inventory[0] == 1 && game.inventory[1] == 1);
    }
}
void guards(Bytes event, Bytes opener) {
    auto attempt = [&](Word stage, auto mutate, std::string_view reason, std::string_view effects) {
        Game game;
        udf::Instance state;
        prepare(event, opener, game, state);
        if (stage == 3) {
            probe::activate::run(event, opener, quest, 2, game, state);
            game.events.clear();
        }
        const auto before = state.number(5);
        mutate(game);
        reject([&] { probe::activate::run(event, opener, quest, stage, game, state); }, reason);
        assert(game.events == effects && state.number(5) == before);
        assert(state.form(2) == 0x0d000f40);
    };
    attempt(2, [](Game &g) { g.broken = button; }, "invalid target", "");
    attempt(2, [](Game &g) { g.broken = gateId; }, "invalid target", "");
    attempt(2, [](Game &g) { g.linked = gateId + 3; }, "missing gate link", "");
    // Inventory changes behind the script's back. The latch must not move.
    attempt(2, [](Game &g) { g.late = true; }, "wrong inventory after activation", "RSG");
    // Repeating with another model selects another key even without effects.
    attempt(3, [](Game &g) { g.path = R"(X\KeyholeSilver.nif)"; }, "wrong key selected", "");
    // The base changes between two comparisons of the same event.
    attempt(
        2,
        [](Game &g) {
            g.path = R"(X\KeyholeIron.nif)";
            g.reads = 0;
            g.shift = 1;
        },
        "changed switch model", "");
    Game refused;
    refused.late = true;
    udf::Instance state;
    reject([&] { probe::activate::run(event, opener, quest, 0, refused, state); },
           "wrong inventory after activation");
    assert(state.empty());
}
void failures(Bytes event, Bytes opener) {
    Game game;
    udf::Instance state;
    prepare(event, opener, game, state);
    game.ignored = true;
    reject([&] { probe::activate::run(event, opener, quest, 2, game, state); });
    assert(game.events == "R");
    assert(state.number(5) == 0);
    Code wrong(event.begin(), event.end());
    wrong.at(wrong.size() - 126 + 35) = 3; // Swap the two functions.
    wrong.at(wrong.size() - 126 + 85) = 2;
    Game untouched;
    udf::Instance fresh;
    reject([&] { probe::activate::run(wrong, opener, quest, 0, untouched, fresh); }, "arity");
    reject([&] { probe::activate::run(event, opener, 0x0d000ed4, 0, untouched, fresh); },
           "wrong event quest");
    assert(fresh.empty());
    assert(untouched.events.empty());
}
// Presses in ordinary play follow no script. Any key count and order works.
void presses(Bytes event, Bytes opener) {
    Game game;
    udf::Instance state;
    auto press = [&](int gold, int silver) {
        game.inventory[0] = gold;
        game.inventory[1] = silver;
        game.events.clear();
        return probe::activate::press(event, opener, quest, game, state);
    };
    for (int i = 0; i < 7; ++i)
        assert(press(0, i % 3) == target + "0 " + std::to_string(i % 3) + " 0 " +
                                      std::to_string(i % 3) + " 0 0 0 message" &&
               game.events == "M");
    // Several gold keys and no silver key. Consume one.
    assert(press(3, 0) == target + "3 0 2 0 0 1 2 remove" && game.events == "RSG");
    assert(press(2, 5) == target + "2 5 2 5 1 1 0 idle" && game.events.empty());
    assert(press(0, 0) == target + "0 0 0 0 1 1 0 idle" && game.events.empty());
    // Open on the very first press.
    state = {};
    assert(press(1, 0) == target + "1 0 0 0 0 1 2 remove" && game.events == "RSG");
    // A failed command keeps the lock shut and the state of the last press.
    state = {};
    game.ignored = true;
    reject([&] { press(2, 0); });
    assert(game.events == "R" && state.empty());
}
struct Latch {
    bool open{};
    int writes{};
    bool read() const { return open; }
    void unlock() {
        open = true;
        ++writes;
    }
};
// The save owns the latch. Any load may change it between two presses.
void loads(Bytes event, Bytes opener) {
    Game game;
    Latch latch;
    auto press = [&](int gold, int silver) {
        game.inventory[0] = gold;
        game.inventory[1] = silver;
        game.events.clear();
        return probe::activate::saved(event, opener, quest, game, latch);
    };
    for (int i = 0; i < 3; ++i)
        assert(press(0, 1) == target + "0 1 0 1 0 0 0 message" && !latch.writes);
    const Latch closed = latch;
    const std::string opening = target + "1 1 0 1 0 1 2 remove";
    assert(press(1, 1) == opening && latch.open && latch.writes == 1);
    for (int i = 0; i < 3; ++i)
        assert(press(0, 1) == target + "0 1 0 1 1 1 0 idle" && game.events.empty());
    // An older save returns the key and shuts the gate. Open it again, and
    // search the cell for the gate instead of using the fixture's link.
    struct Finder final : probe::GateFinder {
        int calls{};
        Word find(Word ref) override {
            assert(ref == button);
            ++calls;
            return gateId;
        }
    } finder;
    latch = closed;
    game.inventory[0] = 1;
    assert(probe::activate::saved(event, opener, quest, game, latch, &finder) == opening &&
           finder.calls == 1);
    latch = closed;
    assert(press(1, 1) == opening && latch.open && game.events == "RSG");
    // A new process starts from the save alone.
    latch = {true};
    assert(press(0, 0) == target + "0 0 0 0 1 1 0 idle" && !latch.writes);
    // A failed event keeps the saved latch shut.
    latch = {};
    game.ignored = true;
    reject([&] { press(1, 0); });
    assert(!latch.open && !latch.writes);
}
// Every lock takes its own key alone, whatever else the player carries.
void kinds(Bytes event, Bytes opener) {
    constexpr std::string_view files[]{"Gold", "Silver", "Iron", "Bronze"};
    for (Word kind = 0; kind < 4; ++kind) {
        Game game;
        game.lock = {kind, 4};
        game.path = R"(MOO\Architecture\Event\Keyhole)" + std::string(files[kind]) + ".nif";
        Latch latch;
        auto press = [&](std::array<int, 4> keys) {
            std::copy(keys.begin(), keys.end(), game.inventory);
            game.events.clear();
            auto row =
                probe::activate::saved(event, opener, quest, game, latch, nullptr, game.lock);
            assert(row.starts_with("activate 218107603 20 218107698 218107697 " +
                                   std::to_string(218107712 + kind) + " 141495 " +
                                   std::to_string(std::min(kind + 1, Word{3})) + " "));
            return row.substr(row.find("6e6966 ") + 7);
        };
        assert(press({}) == "0 0 0 0 0 0 0 0 0 0 0 message" && game.events == "M");
        game.misnamed = true;
        reject([&] { press({}); }, "unexpected activation effect");
        game.misnamed = false;
        std::array<int, 4> wrong{2, 3, 4, 5};
        wrong[kind] = 0;
        auto list = [](std::array<int, 4> keys) {
            std::string out;
            for (int n : keys)
                out += std::to_string(n) + " ";
            return out;
        };
        assert(press(wrong) == list(wrong) + list(wrong) + "0 0 0 message" && !latch.open);
        auto all = wrong, left = wrong;
        all[kind] = 2;
        left[kind] = 1;
        assert(press(all) == list(all) + list(left) + "0 1 2 remove" && game.events == "RSG");
        assert(press(left) == list(left) + list(left) + "1 1 0 idle" && game.events.empty());
        // The overlay and the model must name the same kind. Otherwise
        // neither a key nor the latch changes.
        for (Word other = 0; other < 4; ++other) {
            if (other == kind)
                continue;
            game.path = "X\\Keyhole" + std::string(files[other]) + ".nif";
            latch = {};
            reject([&] { press(all); }, "unexpected key query");
            assert(game.events.empty() && !latch.open && game.inventory[kind] == 2);
            latch = {true};
            reject([&] { press(all); }, "wrong key selected");
        }
    }
    Game game;
    udf::Instance state;
    for (Lock bad : {Lock{1, 3}, Lock{3, 3}, Lock{4, 4}, Lock{0, 5}, Lock{0, 0}})
        reject([&] { probe::activate::press(event, opener, quest, game, state, nullptr, bad); },
               "unknown lock kind");
}
Code file(const char *path) {
    std::ifstream in(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), {}};
}
} // namespace
int main(int argc, char **argv) {
    assert(argc == 3);
    auto event = file(argv[1]), opener = file(argv[2]);
    trials(event, opener);
    selection(event, opener);
    guards(event, opener);
    failures(event, opener);
    presses(event, opener);
    loads(event, opener);
    kinds(event, opener);
}
