#include "key_name.hpp"
#include <array>
#include <cassert>
#include <cstring>
#include <string>

namespace {
using namespace bridge;
using native::keyName;
constexpr Word mod = 0xfe000000, quest = mod | 0xed3, first = mod | 0xf40;
struct Record {
    std::array<unsigned char, 0x60> bytes{};
    template <class T> void put(std::size_t offset, T value) {
        assert(offset + sizeof(value) <= bytes.size());
        std::memcpy(bytes.data() + offset, &value, sizeof(value));
    }
    void form(Word id, std::uint8_t type) {
        put(8, type);
        put(0x10, id);
    }
    void name(const char *text, std::uint16_t size, std::uint16_t capacity) {
        put(0x50, text);
        put(0x58, size);
        put(0x5a, capacity);
    }
};
Record owner, key;
Word missing{};
void *lookup(Word id) {
    if (id == missing)
        return nullptr;
    return ((id & 0x00ffffff) == 0xed3 ? owner : key).bytes.data();
}
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe key name accepted");
}
void identity() {
    owner.form(quest, 0x3b);
    for (Word i = 0; i < 4; ++i) {
        key.form(first + i, 0x27);
        const char *names[] = {"My Gold Key", "My Silver Key", "My Iron Key", "My Bronze Key"};
        auto size = static_cast<std::uint16_t>(std::strlen(names[i]));
        key.name(names[i], size, size);
        auto view = keyName(lookup, quest, first + i);
        assert(view == names[i] && view.data() == names[i]);
    }
    key.name("Key", 3, 5);
    for (Word id : {first - 1, first + 4, first ^ 0x1000000}) {
        key.form(id, 0x27);
        reject([&] { keyName(lookup, quest, id); });
    }
    for (Word prefix : {0u, 0xff000000u}) {
        owner.form(prefix | 0xed3, 0x3b);
        key.form(prefix | 0xf40, 0x27);
        reject([&] { keyName(lookup, prefix | 0xed3, prefix | 0xf40); });
    }
    auto read = [] { keyName(lookup, quest, first); };
    key.form(first, 0x27);
    owner.form(quest + 1, 0x3b);
    reject(read);
    owner.form(quest, 0x31);
    reject(read);
    owner.form(quest, 0x3b);
    for (Word id : {quest, first}) {
        missing = id;
        reject(read);
    }
    missing = 0;
    for (auto *form : {&owner, &key}) {
        form->put(0xc, 0x20u);
        reject(read);
        form->put(0xc, 0u);
    }
    reject([] { keyName(nullptr, quest, first); });
    reject([] { keyName(lookup, quest + 1, first); });
    key.form(first, 0x28);
    reject(read);
    key.form(first + 1, 0x27);
    reject(read);
}
void strings() {
    owner.form(quest, 0x3b);
    key.form(first, 0x27);
    auto read = [] { return keyName(lookup, quest, first); };
    auto bad = [&](const char *name, std::uint16_t size, std::uint16_t capacity) {
        key.name(name, size, capacity);
        reject(read);
    };
    bad(nullptr, 1, 1);
    bad("", 0, 0);
    bad("Key", 3, 2);
    bad("K\0y", 3, 3);
    bad("Keys", 3, 4);
    std::string text(256, 'x');
    bad(text.c_str(), 256, 256);
    text.pop_back();
    key.name(text.c_str(), 255, 256);
    assert(read() == text);
    key.name("Changed", 7, 7);
    assert(read() == "Changed");
}
} // namespace

int main() {
    identity();
    strings();
}
