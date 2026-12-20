#ifdef NDEBUG
#error Tests require assertions
#endif
#include "storage.hpp"
#include <cassert>
#include <cstring>
#include <string>
using namespace bridge;
namespace {
struct Local {
    Word id, pad;
    double value;
    Word type, padding;
    const char *name;
};
struct Node {
    Local *row;
    Node *next;
};
static_assert(offsetof(Local, value) == 8 && offsetof(Local, type) == 0x10 &&
              offsetof(Local, name) == 0x18);
constexpr auto count = persistence::Image{}.size();
struct Fake {
    char quest[0xd0]{}, script[0x90]{}, locals[0x28]{};
    Word marker = 0x1d;
    std::array<Local, count> def{}, values{};
    std::array<Node, count> defs{}, nodes{};
    std::array<std::string, count> names;
    int calls = 0;
    template <class T> void put(char *dst, T value) { std::memcpy(dst, &value, sizeof(value)); }
    Fake() {
        quest[8] = 0x3b;
        put(quest + 0x10, 0x0d000ed5u);
        put(quest + 0x38, script);
        put(quest + 0xb0, locals);
        put(quest + 0xc0, "OBScriptBridgeStorage");
        script[8] = 13;
        put(script + 0x10, 0x0d000ed6u);
        put(script + 0x38, 4u);
        put(script + 0x3c, static_cast<Word>(count));
        script[0x40] = 1;
        put(script + 0x50, &marker);
        put(locals, script);
        put(locals + 0x18, nodes.data());
        for (Word i = 0; i < count; ++i) {
            names[i] = "v" + std::to_string(i + 1);
            def[i].id = values[i].id = i + 1;
            def[i].name = names[i].c_str();
            defs[i] = {&def[i], i + 1 < count ? &defs[i + 1] : nullptr};
            nodes[i] = {&values[count - 1 - i], i + 1 < count ? &nodes[i + 1] : nullptr};
        }
        put(script + 0x78, defs[0]);
    }
};
Fake *game;
void mark(void *quest, Word flags) {
    assert(quest == game->quest && flags == 0x08000000);
    ++game->calls;
}
void *lookup(Word id) {
    if (id == 0x0d000ed5)
        return game->quest;
    return id == 0x0d000ed6 ? game->script : nullptr;
}
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("invalid quest accepted");
}
} // namespace
int main() {
    Fake f;
    game = &f;
    native::Storage bank(0x0d000ed3, lookup, mark);
    assert(persistence::empty(bank.read()));
    Arrays a;
    auto first = a.create(30), second = a.create(30);
    a.set(first, 29, 29, 7.5);
    auto image = capture(a, persistence::Roots{first, second});
    bank.replace(image);
    assert(bank.read() == image && f.calls == 1);
    auto bad = image;
    bad.back() = 1;
    reject([&] { bank.replace(bad); });
    f.values[33].id = 1;
    reject([&] { bank.replace(image); });
    f.values[33].id = 34;
    f.nodes[0].row = &f.def.back();
    reject([&] { bank.read(); });
    f.nodes[0].row = &f.values.back();
    f.def[1].name = "v7";
    reject([&] { bank.read(); });
    f.def[1].name = "v2";
    assert(bank.read() == image && f.calls == 1);
    f.marker = 0x52;
    reject([&] { bank.read(); });
    reject([&] { native::Storage(0x0d000ed3, lookup, nullptr); });
}
