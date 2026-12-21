#include "inventory_native.hpp"
#include <cassert>
#include <cstring>
#include <limits>
using namespace bridge;
namespace {
constexpr Word prefix = 0x81000000, quest = prefix | 0xed3, receiver = prefix | 0xf60,
               base = prefix | 0xf70, key = prefix | 0xf40, cell = 0x302f4;
constexpr char path[] = "door\\KeyholeGold.nif";
struct Block {
    std::array<unsigned char, 0x138> data{};
    template <class T> void put(std::size_t offset, T value) {
        assert(offset + sizeof(value) <= data.size());
        std::memcpy(data.data() + offset, &value, sizeof(value));
    }
    Block(Word id, unsigned char type) {
        put(8, type);
        put(0x10, id);
    }
    void *ptr() { return data.data(); }
};
struct State {
    Block ref{receiver, 0x31}, object{base, 0x12}, item{key, 0x27}, room{cell, 0x30};
    Word missing{};
    State() {
        ref.put(0x50, object.ptr());
        ref.put(0x80, room.ptr());
        ref.put(0x131, std::uint8_t(prefix >> 24));
        ref.put(0xc, 0x400u);
        object.put(0x68, path);
        object.put(0x70, std::uint16_t(sizeof(path) - 1));
        object.put(0x72, std::uint16_t(sizeof(path) - 1));
    }
};
State *state;
void *lookup(Word id) {
    if (id == state->missing)
        return nullptr;
    switch (id) {
    case prefix | 0xf80:
    case receiver:
        return state->ref.ptr();
    case prefix | 0xf90:
    case base:
        return state->object.ptr();
    case key:
        return state->item.ptr();
    case cell:
        return state->room.ptr();
    default:
        return nullptr;
    }
}
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe model binding");
}
constexpr Word bag = prefix | 0xf80, chest = prefix | 0xf90;
unsigned calls = 0;
double amount = 4;
bool success = true;
bool query(void *owner, void *target, void *unused, double *out) {
    ++calls;
    assert(owner == state->ref.ptr() && target == state->item.ptr() && !unused && out);
    *out = amount;
    return success;
}
void inventory() {
    State valid;
    state = &valid;
    valid.ref.put(0x10, bag);
    valid.object.put(0x10, chest);
    valid.object.put(8, std::uint8_t{0x17});
    auto read = [] { return native::readKeyCount(lookup, query, quest, bag, key); };
    assert(read() == 4 && calls == 1);
    amount = 0;
    assert(read() == 0 && calls == 2);
    for (double n : {-1., 0.5, 2147483648., std::numeric_limits<double>::quiet_NaN(),
                     std::numeric_limits<double>::infinity()}) {
        amount = n;
        reject(read);
    }
    amount = 1;
    success = false;
    reject(read);
    success = true;
    auto previous = calls;
    for (Word id : {bag, chest, cell, key}) {
        valid.missing = id;
        reject(read);
    }
    valid.missing = 0;
    reject([] { native::readKeyCount(lookup, nullptr, quest, bag, key); });
    reject([] { native::readKeyCount(lookup, query, quest, bag ^ 0x1000000, key); });
    reject([] { native::readKeyCount(lookup, query, quest, bag, key ^ 0x1000000); });
    reject([] { native::readKeyCount(lookup, query, quest, 0x14, key); });
    valid.object.put(8, std::uint8_t{0x12});
    reject(read);
    valid.object.put(8, std::uint8_t{0x17});
    valid.item.put(8, std::uint8_t{0x28});
    reject(read);
    assert(calls == previous);
}
} // namespace
int main() {
    inventory();
    State valid;
    state = &valid;
    auto read = [] {
        auto record = native::readModel(lookup, quest, receiver, base);
        assert(record.base == base && record.path == path);
        native::checkKey(lookup, key);
    };
    read();
    for (Word id : {receiver, base, cell, key}) {
        valid.missing = id;
        reject(read);
    }
    valid.missing = 0;
    reject([&] { native::readModel(nullptr, quest, receiver, base); });
    reject([&] { native::readModel(lookup, quest ^ 0x1000000, receiver, base); });
    reject([&] { native::readModel(lookup, quest ^ 1, receiver, base); });
    auto bad = [&](auto mutate) {
        State copy;
        state = &copy;
        mutate(copy);
        reject(read);
        state = &valid;
    };
    bad([](State &s) { s.ref.put(8, std::uint8_t{0x12}); });
    bad([](State &s) { s.object.put(8, std::uint8_t{0x31}); });
    bad([](State &s) { s.item.put(8, std::uint8_t{0x12}); });
    bad([](State &s) { s.ref.put(0x131, std::uint8_t{0x80}); });
    bad([](State &s) { s.ref.put(0xc, 0x420u); });
    bad([](State &s) { s.ref.put(0x50, s.item.ptr()); });
    bad([](State &s) { s.ref.put(0x80, s.item.ptr()); });
    bad([](State &s) { s.object.put(0x68, static_cast<char *>(nullptr)); });
    bad([](State &s) { s.object.put(0x70, std::uint16_t{1}); });
    bad([](State &s) { s.object.put(0x70, std::uint16_t{3000}); });
    bad([](State &s) { s.object.put(0x72, std::uint16_t{2}); });
    read();
}
