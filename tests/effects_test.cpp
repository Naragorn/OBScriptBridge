#include "ref_fixture.hpp"
#include <cassert>
#include <fstream>
#include <iterator>
#include <string>

using namespace bridge;
using namespace bridge::udf;
namespace {
using Code = std::vector<std::uint8_t>;
constexpr Word player = 0x14, gold = 0x81004567, iron = 0xfd004567, hole = 0x81000011;
constexpr Mapping links[]{{player, player}, {1, gold}, {0x0151517e, iron}, {2, hole}};
struct Items : InventorySource, EffectSink {
    int count{};
    Word key = gold, removals{}, messages{};
    std::string name = "Gold Key", text;
    int itemCount(Word container, Word item) const override {
        require(container == player && item == key, "wrong forms");
        return count;
    }
    std::string_view formName(Word item) const override {
        require(item == key, "wrong name");
        return name;
    }
    void message(std::string_view value) override {
        ++messages;
        text = value;
    }
    void remove(Word container, Word item, Word quantity) override {
        require(container == player && item == key && quantity <= Word(count), "wrong removal");
        count -= quantity;
        ++removals;
    }
};
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe effect");
}
Datum invoke(const Script &script, Items &items, Word key = 1) {
    Environment env(links, {}, nullptr, &items, &items);
    return call(env, script, {env.resolve(player), env.resolve(2), env.resolve(key)});
}
void branches(const Script &script) {
    Items items;
    assert(invoke(script, items).number() == 0);
    assert(items.messages == 1 && items.text == "You need a Gold Key to open this lock.");
    items.key = iron;
    items.name = "Iron Key";
    assert(invoke(script, items, 0x0151517e).number() == 0);
    assert(items.messages == 2 && items.text == "You need an Iron Key to open this lock.");
    items.count = 2;
    for (int i = 1; i >= 0; --i) {
        try {
            invoke(script, items, 0x0151517e);
            assert(false);
        } catch (const PendingCommand &cmd) {
            assert(cmd.opcode == 0x1013 && cmd.offset == 227 && cmd.receiver == 0);
        }
        assert(items.count == i && items.messages == 2 && items.removals == Word(2 - i));
    }
    assert(invoke(script, items, 0x0151517e).number() == 0 && items.messages == 3 && !items.count);
}
void malformed(Script script) {
    auto original = script.body.code;
    auto bad = [&](std::size_t offset, std::uint8_t byte, bool removal) {
        Code changed(original.begin(), original.end());
        changed.at(offset) = byte;
        script.body.code = changed;
        Items items;
        items.count = removal;
        reject([&] { invoke(script, items); });
        assert(!items.messages && !items.removals && items.count == int(removal));
    };
    for (auto offset : {145, 147, 149, 160, 181, 182})
        bad(offset, 0, false);
    bad(161, '%', false);
    bad(149, '$', false);
    for (auto offset : {200, 206, 208, 209, 211, 212})
        bad(offset, 0, true);
    bad(215, 0x80, true);
    bad(208, 'f', true);
    bad(206, 3, true);
    bad(211, 's', true);
    script.body.code = original;
    for (std::string name :
         std::vector<std::string>{"", "%n", "\t", "x|y", "{}", std::string(256, 'x')}) {
        Items items;
        items.name = name;
        reject([&] { invoke(script, items); });
        assert(!items.messages && !items.removals);
    }
}
} // namespace
int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream in(argv[1], std::ios::binary);
    Code raw{std::istreambuf_iterator<char>(in), {}};
    probe::eachScript(raw, 1, [](const Script &script) {
        branches(script);
        malformed(script);
    });
}
