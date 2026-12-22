#include "native_remove.hpp"
#include <cassert>
#include <cstring>
#include <string>

namespace {
using namespace bridge;
using native::Removal;
constexpr Word mod = 0x81000000, quest = mod | 0xed3, gold = mod | 0xf40, silver = gold + 1,
               scriptId = mod | 0xf51, lock = mod | 0xf32, other = mod | 0xf39;

template <std::size_t N> struct Block {
    std::array<unsigned char, N> data{};
    void *ptr() { return data.data(); }
    template <class T> void put(std::size_t at, T value) {
        assert(at + sizeof(value) <= N);
        std::memcpy(data.data() + at, &value, sizeof(value));
    }
    void form(Word id, std::uint8_t type) {
        put(8, type);
        put(0x10, id);
    }
};
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe player command accepted");
}

struct State {
    Block<0x18> player, model, room, keys[2];
    Block<0x138> switches[2];
    Block<0x28> extras[2], locals[2];
    Block<0x88> script;
    Block<1136> code;
    Block<0x10> chain[18];
    Block<0x20> entries[18];
    void *singleton = player.ptr();
    Word missing{}, calls{}, index{};
    bool success = true, consume = true;
    std::string text;
    Word at = 248;
    // Rebuild the layout that player_overlay.py --lock gives another kind.
    void rebind(Word kind, Word size, Word start) {
        script.put(0x38, size);
        std::array<unsigned char, 18> data;
        std::memcpy(data.data(), code.data.data() + 248, 18);
        std::memset(code.data.data() + 248, 0, 18);
        std::memcpy(code.data.data() + start, data.data(), 18);
        keys[0].form(gold + kind, 0x27);
        first = gold + kind;
        at = start;
    }
    Word first = gold;
    Block<0x60> spare;
    State() {
        player.form(0x14, 0x32);
        model.form(0x228b7, 0x12);
        room.form(0x302f4, 0x30);
        script.form(scriptId, 0xd);
        script.put(0xc, 8u);
        script.put(0x34, 18u);
        script.put(0x38, 1134u);
        script.put(0x3c, 6u);
        script.put(0x50, code.ptr());
        for (size_t i = 0; i < 18; i++) {
            chain[i].put(0, entries[i].ptr());
            if (i < 17)
                chain[i].put(8, chain[i + 1].ptr());
        }
        std::memcpy(script.data.data() + 0x68, chain[0].ptr(), 16);
        entries[10].put(0x10, player.ptr());
        for (Word i = 0; i < 2; ++i) {
            keys[i].form(gold + i, 0x27);
            switches[i].form(i ? other : lock, 0x31);
            switches[i].put(0xc, 0x400u);
            switches[i].put(0x50, model.ptr());
            switches[i].put(0x80, room.ptr());
            switches[i].put(0x131, std::uint8_t{0x81});
            switches[i].put(0x9a, std::uint8_t{4});
            switches[i].put(0x90, extras[i].ptr());
            extras[i].put(8, std::uint8_t{0x12});
            extras[i].put(0x20, locals[i].ptr());
            locals[i].put(0, script.ptr());
            entries[12 + i].put(0x10, keys[i].ptr());
            entries[14 + i].put(0x10, switches[i].ptr());
            const std::uint8_t data[]{0x1c, 0,   11, 0, 0x52, 0x10,
                                      10,   0,   2,  0, 'r',  std::uint8_t(13 + i),
                                      0,    'n', 1,  0, 0,    0};
            std::memcpy(code.data.data() + (i ? 570 : 248), data, sizeof(data));
        }
    }
};
State *state;
void *lookup(Word id) {
    auto &s = *state;
    if (id == s.missing)
        return nullptr;
    if (id == s.first)
        return s.keys[0].ptr();
    if (id >= gold && id < gold + 4 && id != silver) {
        s.spare.form(id, 0x27);
        return s.spare.ptr();
    }
    switch (id) {
    case 0x14:
        return s.player.ptr();
    case 0x228b7:
        return s.model.ptr();
    case 0x302f4:
        return s.room.ptr();
    case scriptId:
        return s.script.ptr();
    case lock:
    case other:
        return s.switches[id == other].ptr();
    case gold:
    case silver:
        return s.keys[id == silver].ptr();
    default:
        return nullptr;
    }
}

int removeParams, messageParams;
bool execute(const void *params, const char *data, void *player, void *container, void *script,
             void *locals, double *output, Word *cursor) {
    auto &s = *state;
    ++s.calls;
    assert(player == s.player.ptr() && !container && script == s.script.ptr() && output && cursor);
    assert(locals == s.locals[s.index].ptr());
    if (params == &removeParams) {
        assert(static_cast<const void *>(data) == s.code.ptr());
        assert(*cursor == (s.index ? 578u : s.at + 8));
        auto args = reinterpret_cast<const std::uint8_t *>(data) + *cursor;
        assert(args[2] == 'r' && args[3] == 13 + s.index && args[5] == 'n' && args[6] == 1);
        if (s.consume)
            *cursor += 10;
    } else {
        assert(params == &messageParams && *cursor == 0 && s.index == 0);
        const auto n = s.text.size();
        assert(data[0] == 1 && !data[1] && static_cast<unsigned char>(data[2]) == n && !data[3]);
        assert(std::string_view(data + 4, n) == s.text);
        assert(!std::memcmp(data + 4 + n, "\0\0\2\0\0\0", 6));
        if (s.consume)
            *cursor = static_cast<Word>(n) + 10;
    }
    return s.success;
}
Removal bind(State &s, Word id = quest) {
    state = &s;
    return Removal(id, lookup, &s.singleton, {&removeParams, execute}, {&messageParams, execute});
}
void dispatch() {
    State s;
    auto commands = bind(s);
    commands.remove(20, gold, 1);
    s.index = 1;
    commands.remove(20, silver, 1);
    s.index = 0;
    s.text = "You need a Gold Key to open this lock.";
    commands.message(s.text);
    s.text = std::string(255, 'A');
    commands.message(s.text);
    assert(s.calls == 4);
    s.success = false;
    reject([&] { commands.remove(20, gold, 1); });
    reject([&] { commands.message(s.text); });
    s.success = true;
    s.consume = false;
    reject([&] { commands.remove(20, gold, 1); });
    reject([&] { commands.message(s.text); });
    assert(s.calls == 8);
}
void kinds() {
    constexpr Word sizes[]{1134, 1134, 1135, 1136}, starts[]{248, 250, 249, 250};
    for (Word kind = 0; kind < 4; ++kind) {
        State s;
        s.rebind(kind, sizes[kind], starts[kind]);
        state = &s;
        auto make = [&](Lock lock) {
            return Removal(quest, lookup, &s.singleton, {&removeParams, execute},
                           {&messageParams, execute}, lock);
        };
        auto commands = make({kind, 4});
        commands.remove(20, gold + kind, 1);
        s.text = "Test";
        commands.message(s.text);
        assert(s.calls == 2);
        for (Word key = 0; key < 4; ++key)
            if (key != kind)
                reject([&] { commands.remove(20, gold + key, 1); });
        // The layout of another kind does not fit.
        for (Word other = 0; other < 4; ++other)
            if (other != kind)
                reject([&] { make({other, 4}).remove(20, gold + other, 1); });
        assert(s.calls == 2);
        for (Word i = starts[kind]; i < starts[kind] + 18; ++i) {
            s.code.data[i] ^= 1;
            reject([&] { commands.remove(20, gold + kind, 1); });
            s.code.data[i] ^= 1;
        }
        s.script.put(0x38, sizes[kind] + 1);
        reject([&] { commands.message("Test"); });
        assert(s.calls == 2);
    }
    State s;
    state = &s;
    for (Lock bad : {Lock{1, 3}, Lock{4, 4}, Lock{0, 2}})
        reject([&] {
            Removal(quest, lookup, &s.singleton, {&removeParams, execute},
                    {&messageParams, execute}, bad);
        });
}
void malformed() {
    State s;
    auto commands = bind(s);
    reject([&] {
        Removal(quest, nullptr, &s.singleton, {&removeParams, execute}, {&messageParams, execute});
    });
    reject([&] {
        Removal(quest, lookup, nullptr, {&removeParams, execute}, {&messageParams, execute});
    });
    reject([&] {
        Removal(quest, lookup, &s.singleton, {nullptr, execute}, {&messageParams, execute});
    });
    reject([&] {
        Removal(quest, lookup, &s.singleton, {&removeParams, nullptr}, {&messageParams, execute});
    });
    reject([&] {
        Removal(quest, lookup, &s.singleton, {&removeParams, execute}, {nullptr, execute});
    });
    reject([&] {
        Removal(quest, lookup, &s.singleton, {&removeParams, execute}, {&messageParams, nullptr});
    });
    for (auto id : {0xed3u, 0xff000ed3u, quest + 1})
        reject([&] { bind(s, id); });
    for (auto amount : {0u, 2u, 0xffffffffu})
        reject([&] { commands.remove(20, gold, amount); });
    for (auto key : {gold - 1, gold + 2, gold ^ 0x1000000, 0x14u})
        reject([&] { commands.remove(20, key, 1); });
    reject([&] { commands.remove(0, gold, 1); });
    reject([&] { commands.remove(lock, gold, 1); });
    for (auto bad : {"", "%n", "{Arg01}", "line|break", "\n", "\x7f", "\xff"})
        reject([&] { commands.message(bad); });
    reject([&] { commands.message({"A\0B", 3}); });
    reject([&] { commands.message(std::string(256, 'A')); });
    for (auto id : {gold, lock, scriptId, 0x14u, 0x228b7u, 0x302f4u}) {
        s.missing = id;
        reject([&] { commands.remove(20, gold, 1); });
        if (id != gold)
            reject([&] { commands.message("Test"); });
    }
    assert(!s.calls);
}
template <class F> void invalid(F mutate, bool both = true) {
    State s;
    auto commands = bind(s);
    mutate(s);
    reject([&] { commands.remove(20, gold, 1); });
    if (both)
        reject([&] { commands.message("Test"); });
    assert(s.calls == 0);
}
void bindings() {
    invalid([](auto &s) { s.singleton = s.keys[0].ptr(); });
    invalid([](auto &s) { s.player.form(20, 0x31); });
    invalid([](auto &s) { s.switches[0].put(0x50, s.keys[0].ptr()); });
    invalid([](auto &s) { s.switches[0].put(0x131, std::uint8_t{3}); });
    invalid([](auto &s) { s.switches[0].put(0xc, 0x420u); });
    invalid([](auto &s) { s.switches[0].put(0x80, s.player.ptr()); });
    invalid([](auto &s) { s.locals[0].put(0, s.player.ptr()); });
    invalid([](auto &s) { s.script.put(0xc, 0u); });
    invalid([](auto &s) { s.script.put(0xc, 0x28u); });
    invalid([](auto &s) { s.script.put(0x40, std::uint8_t{1}); });
    invalid([](auto &s) { s.script.put(0x34, 14u); });
    invalid([](auto &s) { s.script.put(0x38, 1133u); });
    invalid([](auto &s) { s.script.put(0x3c, 5u); });
    invalid([](auto &s) { s.script.put(0x50, std::uintptr_t{}); });
    invalid([](auto &s) { s.entries[10].put(0x10, s.keys[0].ptr()); });
    invalid([](auto &s) { s.entries[14].put(0x10, s.switches[1].ptr()); });
    invalid([](auto &s) { s.chain[9].put(8, std::uintptr_t{}); });
    invalid([](auto &s) { s.keys[0].form(gold, 0x12); }, false);
    invalid([](auto &s) { s.keys[0].put(0xc, 0x20u); }, false);
    invalid([](auto &s) { s.entries[12].put(0x10, s.keys[1].ptr()); }, false);
    invalid([](auto &s) { s.entries[12].put(0x18, 2u); }, false);
    for (Word i = 248; i < 266; i++)
        invalid([&](auto &s) { s.code.data[i] ^= 1; }, false);
}
void table() {
    Block<0x3800> b;
    auto image = reinterpret_cast<std::uintptr_t>(b.ptr()) - 0x08fb8900;
    auto init = [&](Word at, const char *name, Word op, Word count, Word params, Word handler) {
        b.put(at, name);
        b.put(at + 0x10, op);
        b.put(at + 0x20, std::uint8_t(count - 1));
        b.put(at + 0x22, std::uint16_t(count));
        b.put(at + 0x28, image + params);
        b.put(at + 0x30, image + handler);
    };
    init(0x3540, "RemoveItem", 0x1052, 2, 0x08fb8c60, 0x06a15be0);
    init(0x3770, "Message", 0x1059, 1, 0x08fb89d0, 0x06a0f8c0);
    b.put(0x368, 3u);
    b.put(0x378, 1u);
    reject([] { Removal::fromGame(0, quest); });
    Removal::fromGame(image, quest);
    const auto good = b;
    for (Word offset : {0x3540u, 0x3770u}) {
        for (Word k : {0u, 0x10u, 0x20u, 0x22u, 0x28u, 0x30u}) {
            b.data[offset + k] ^= 1;
            if (k == 0)
                b.put(offset, "Bad");
            reject([&] { Removal::fromGame(image, quest); });
            b = good;
        }
    }
    for (Word offset : {0xd8u, 0xdcu, 0x368u, 0x36cu, 0x378u, 0x37cu}) {
        b.data[offset] ^= 1;
        reject([&] { Removal::fromGame(image, quest); });
        b = good;
    }
}
} // namespace
int main() {
    table();
    dispatch();
    kinds();
    malformed();
    bindings();
}
