#include "native_play.hpp"
#include <cassert>
#include <cstring>
#include <string>

namespace {
using namespace bridge;
using native::PlayGroup;

constexpr Word mod = 0x81000000, quest = mod | 0xed3, doorId = mod | 0xf31, gold = mod | 0xf32,
               silver = mod | 0xf39, scriptId = mod | 0xf51;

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
    throw Error("unsafe animation request accepted");
}

struct State {
    Block<0x18> room, doorBase;
    Block<0x78> switchBase;
    Block<0x138> button, door;
    Block<0x28> extra, link, locals;
    Block<0x88> script;
    Block<1136> code;
    Word material, lock, at, target{}, calls{}, missing{};
    bool success = true, consume = true;

    explicit State(Word event = 44)
        : material(event), lock(event == 44 ? gold : silver), at(event == 44 ? 277 : 599) {
        room.form(0x302f4, 0x30);
        switchBase.form(0x228b7, 0x12);
        doorBase.form(0x1e7a5, 0x12);
        const float y = event == 44 ? 4096.f : 3584.f;
        for (auto *obj : {&button, &door}) {
            bool gate = obj == &door;
            obj->form(gate ? doorId : lock, 0x31);
            obj->put(0xc, 0x400u);
            obj->put(0x40, std::uint8_t{1});
            obj->put(0x50, gate ? doorBase.ptr() : switchBase.ptr());
            obj->put(0x60, gate ? -3.1415925f : 1.57079637f);
            obj->put(0x64, gate ? 0.f : 512.f);
            obj->put(0x68, gate ? y : y + 88);
            obj->put(0x6c, gate ? 2122.f : 2152.f);
            obj->put(0x70, gate ? .86f : 1.f);
            obj->put(0x80, room.ptr());
            obj->put(0x131, std::uint8_t{0x81});
        }
        button.put(0x90, extra.ptr());
        button.put(0x9a, std::uint8_t{4});
        button.put(0x9f, std::uint8_t{128});
        extra.put(8, std::uint8_t{0x12});
        extra.put(0x10, link.ptr());
        extra.put(0x20, locals.ptr());
        link.put(8, std::uint8_t{0x3f});
        link.put(0x18, door.ptr());
        locals.put(0, script.ptr());
        script.form(scriptId, 0xd);
        script.put(0xc, 8u);
        script.put(0x34, 18u);
        script.put(0x38, 1134u);
        script.put(0x3c, 6u);
        script.put(0x50, code.ptr());
        const unsigned char play[]{0x13, 0x10, 9, 0, 2, 0, 3, 0, 'n', 1, 0, 0, 0};
        std::memcpy(code.data.data() + at, play, sizeof(play));
    }
};
State *state;
void *lookup(Word id) {
    auto &s = *state;
    if (id == s.missing)
        return nullptr;
    if (id == s.lock)
        return s.button.ptr();
    switch (id) {
    case doorId:
        return s.door.ptr();
    case 0x228b7:
        return s.switchBase.ptr();
    case 0x1e7a5:
        return s.doorBase.ptr();
    case 0x302f4:
        return s.room.ptr();
    case scriptId:
        return s.script.ptr();
    default:
        return nullptr;
    }
}

int params;
bool execute(const void *info, const char *data, void *receiver, void *container, void *script,
             void *locals, double *output, Word *cursor) {
    auto &s = *state;
    ++s.calls;
    assert(info == &params && static_cast<const void *>(data) == s.code.ptr());
    assert(receiver == lookup(s.target) && !container && script == s.script.ptr());
    assert(locals == s.locals.ptr() && output && cursor && *cursor == s.at + 4);
    assert(!std::memcmp(data + *cursor, "\2\0\3\0n\1\0\0\0", 9));
    if (s.consume)
        *cursor += 9;
    return s.success;
}
PlayGroup bind(State &s) {
    state = &s;
    return PlayGroup(quest, lookup, {&params, execute}, s.material);
}

void dispatch() {
    for (Word material : {43, 44}) {
        State s(material);
        auto action = bind(s);
        assert(action.parent(s.lock) == doorId);
        for (Word id : {s.lock, doorId}) {
            s.target = id;
            action.check(id);
            action.play(id, 3, 1);
        }
        assert(s.calls == 2);
        s.success = false;
        reject([&] { action.play(doorId, 3, 1); });
        s.success = true;
        s.consume = false;
        reject([&] { action.play(doorId, 3, 1); });
        assert(s.calls == 4);
    }
}

void kinds() {
    constexpr Word sizes[]{1134, 1134, 1135, 1136}, starts[]{277, 279, 278, 279};
    for (Word kind = 0; kind < 4; ++kind) {
        State s;
        std::array<unsigned char, 13> data;
        std::memcpy(data.data(), s.code.data.data() + 277, 13);
        std::memset(s.code.data.data() + 277, 0, 13);
        std::memcpy(s.code.data.data() + starts[kind], data.data(), 13);
        s.script.put(0x38, sizes[kind]);
        s.at = starts[kind];
        state = &s;
        auto make = [&](Lock lock, Word event = 44) {
            return PlayGroup(quest, lookup, {&params, execute}, event, lock);
        };
        for (Word id : {gold, doorId}) {
            s.target = id;
            make({kind, 4}).play(id, 3, 1);
            for (Word other = 0; other < 4; ++other)
                if (other != kind)
                    reject([&] { make({other, 4}).play(id, 3, 1); });
        }
        assert(s.calls == 2);
        reject([&] { make({kind, 4}, 43); });
    }
    reject([] { PlayGroup(quest, lookup, {&params, execute}, 44, {2, 3}); });
}

void model() {
    State s;
    auto action = bind(s);
    std::string path = "Test\\KeyholeGold.nif";
    auto set = [&](const char *data, std::uint16_t length, std::uint16_t capacity) {
        s.switchBase.put(0x68, data);
        s.switchBase.put(0x70, length);
        s.switchBase.put(0x72, capacity);
    };
    const auto n = static_cast<std::uint16_t>(path.size());
    set(path.c_str(), n, n);
    auto result = action.model(gold);
    assert(result.base == 0x228b7 && result.path == path);
    for (auto bad : {doorId, silver, 0u, 0x14u})
        reject([&] { action.model(bad); });
    set(path.c_str(), n - 1, n);
    reject([&] { action.model(gold); });
    set(path.c_str(), n, n - 1);
    reject([&] { action.model(gold); });
    set(nullptr, n, n);
    reject([&] { action.model(gold); });
    set(path.c_str(), n, n);
    s.link.put(0x18, s.button.ptr());
    reject([&] { action.model(gold); });
    assert(!s.calls);
}

void input() {
    State s;
    auto action = bind(s);
    for (auto bad : {0xed3u, 0xff000ed3u, quest + 1})
        reject([&] { PlayGroup(bad, lookup, {&params, execute}, 44); });
    reject([] { PlayGroup(quest, nullptr, {&params, execute}, 44); });
    reject([] { PlayGroup(quest, lookup, {nullptr, execute}, 44); });
    reject([] { PlayGroup(quest, lookup, {&params, nullptr}, 44); });
    reject([] { PlayGroup(quest, lookup, {&params, execute}, 45); });
    reject([&] { action.parent(doorId); });
    for (auto bad : {0u, 0x14u, silver, gold + 1, gold ^ 0x1000000, doorId ^ 0x1000000}) {
        reject([&] { action.parent(bad); });
        reject([&] { action.check(bad); });
        reject([&] { action.play(bad, 3, 1); });
    }
    for (auto bad : {0u, 2u, 0xffu, 0x10003u, 0xffffffffu}) {
        reject([&] { action.play(gold, bad, 1); });
        reject([&] { action.play(doorId, 3, bad); });
    }
    assert(!s.calls);
}

template <class F> void invalid(F mutate) {
    State s;
    auto action = bind(s);
    mutate(s);
    reject([&] { action.parent(gold); });
    for (auto id : {gold, doorId}) {
        reject([&] { action.check(id); });
        reject([&] { action.play(id, 3, 1); });
    }
    assert(!s.calls);
}

void bindings() {
    for (auto id : {gold, doorId, 0x1e7a5u, 0x228b7u, 0x302f4u, scriptId})
        invalid([&](auto &s) { s.missing = id; });
    invalid([](auto &s) { s.door.put(0x50, s.switchBase.ptr()); });
    invalid([](auto &s) { s.button.put(0x131, std::uint8_t{3}); });
    invalid([](auto &s) { s.button.put(0xc, 0x420u); });
    invalid([](auto &s) { s.door.put(0xc, 0xc00u); });
    invalid([](auto &s) { s.door.put(0x80, s.door.ptr()); });
    invalid([](auto &s) { s.door.put(0x40, std::uint8_t{}); });
    invalid([](auto &s) { s.button.put(0x6c, -8192.f); });
    invalid([](auto &s) { s.door.put(0x68, 3584.f); });
    invalid([](auto &s) { s.button.put(0x9f, std::uint8_t{}); });
    invalid([](auto &s) { s.link.put(8, std::uint8_t{0x40}); });
    invalid([](auto &s) { s.link.put(0x18, s.button.ptr()); });
    invalid([](auto &s) { s.link.put(0x10, s.link.ptr()); });
    invalid([](auto &s) { s.extra.put(0x10, s.extra.ptr()); });
    invalid([](auto &s) { s.locals.put(0, s.door.ptr()); });
    invalid([](auto &s) { s.script.put(0x38, 599u); });
    invalid([](auto &s) { s.script.put(0xc, 0u); });
    invalid([](auto &s) { s.script.put(0x50, std::uintptr_t{}); });
    for (Word i = 0; i < 13; ++i)
        invalid([&](auto &s) { s.code.data[s.at + i] ^= 1; });
}

void table() {
    Block<0x1e00> b;
    auto image = reinterpret_cast<std::uintptr_t>(b.ptr()) - 0x08fb8d60;
    constexpr Word entry = 0x08fbaa90 - 0x08fb8d60;
    b.put(8, 10u);
    b.put(0x18, 1u);
    b.put(entry, "PlayGroup");
    b.put(entry + 0x10, 0x1013u);
    b.put(entry + 0x20, std::uint8_t{1});
    b.put(entry + 0x22, std::uint16_t{2});
    b.put(entry + 0x28, b.ptr());
    b.put(entry + 0x30, image + 0x06a13f30);
    reject([] { PlayGroup::fromGame(0, quest); });
    PlayGroup::fromGame(image, quest);
    const auto good = b;
    for (Word k : {0u, 0x10u, 0x20u, 0x22u, 0x28u, 0x30u}) {
        b.data[entry + k] ^= 1;
        if (!k)
            b.put(entry, "Bad");
        reject([&] { PlayGroup::fromGame(image, quest); });
        b = good;
    }
    for (Word k : {8u, 12u, 0x18u, 0x1cu}) {
        b.data[k] ^= 1;
        reject([&] { PlayGroup::fromGame(image, quest); });
        b = good;
    }
}
} // namespace

int main() {
    dispatch();
    kinds();
    model();
    input();
    bindings();
    table();
}
