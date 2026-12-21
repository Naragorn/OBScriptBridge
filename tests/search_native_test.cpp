#include "search_native.hpp"
#include <array>
#include <cassert>
#include <cstring>

using namespace bridge;
namespace {
constexpr Word quest = 0xd000ed3, player = 0x14, room = 0x302f4, lock = 0xd000f32;
constexpr Word gate = 0xd000f31, other = 0xd000f34, door = 0x1e7a5, button = 0x228b7;
struct Form {
    std::array<unsigned char, 0xd8> bytes{};
    Word id;
    Form(Word id, unsigned char type) : id(id) {
        set(0x10, id);
        set(8, type);
    }
    template <class T> void set(unsigned pos, T value) {
        std::memcpy(bytes.data() + pos, &value, sizeof(value));
    }
};
struct Node {
    Form *entry;
    Node *next;
};
struct Cell {
    Form area{room, 0x30}, owner{quest, 0x3b}, pc{player, 0x32}, actor{7, 0x23};
    Form gateBase{door, 0x12}, switchBase{button, 0x12};
    Form f31{gate, 0x31}, f32{lock, 0x31}, f34{other, 0x31};
    Form removed{1, 0x31};
    Node tail{&f31, nullptr}, hole{&f32, &tail}, skip{&removed, &hole}, empty{nullptr, &skip},
        front{&f34, &empty};
    static inline Cell *current;
    static void *find(Word id) {
        auto &c = *current;
        for (auto *obj : {&c.area, &c.pc, &c.owner, &c.actor, &c.gateBase, &c.switchBase, &c.f31,
                          &c.f32, &c.f34})
            if (obj->id == id)
                return obj;
        return nullptr;
    }
    Cell() {
        current = this;
        pc.set(0x50, &actor);
        pc.set(0x80, &area);
        area.set(0xb8, Node{&pc, &front});
        removed.set(0xc, 0x22u);
        for (auto *ref : {&f31, &f32, &f34}) {
            ref->set(0x80, &area);
            ref->set(0x50, ref == &f32 ? &switchBase : &gateBase);
        }
    }
    native::Search search() { return native::Search(find, quest); }
};
template <class Fn> void reject(Fn fn) {
    try {
        fn();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe cell scan");
}
void order() {
    Cell c;
    auto s = c.search();
    reject([&] { s.next(); });
    reject([&] { s.first(17); });
    assert(s.first(18) == other && s.base(other) == door);
    assert(s.next() == lock && s.base(lock) == button);
    assert(s.next() == gate && s.base(gate) == door);
    assert(s.next() == 0);
    reject([&] { s.next(); });
    assert(s.first(18) == other);
    c.area.set(0xb8, Node{&c.f31, nullptr});
    assert(s.first(18) == gate && s.next() == 0);
    c.area.set(0xb8, Node{});
    assert(s.first(18) == 0);
}
void invalid() {
    Cell c;
    reject([&] { native::Search::fromGame(0, quest); });
    reject([&] { native::Search(Cell::find, quest + 1); });
    auto s = c.search();
    reject([&] { s.base(player); });
    reject([&] { s.base(0); });
    c.f34.set(0x80, &c.actor);
    reject([&] { s.first(18); });
    c.f34.set(0x80, &c.area);
    c.f34.set(0x10, gate);
    reject([&] { s.first(18); });
    c.f34.set(0x10, other);
    c.f34.set(0x50, static_cast<Form *>(nullptr));
    reject([&] { s.first(18); });
    c.front = {nullptr, &c.front};
    reject([&] { s.first(18); });
    c.pc.set(0x80, &c.actor);
    reject([&] { c.search().first(18); });
}
} // namespace
int main() {
    order();
    invalid();
}
