#include "quest_native.hpp"
#include <cassert>
#include <cstring>
#include <limits>
#include <sstream>

using namespace bridge;
namespace {
template <std::size_t N> struct Block {
    alignas(8) unsigned char bytes[N]{};
    void *ptr() { return bytes; }
    template <class T> void put(std::size_t off, T value) {
        assert(off + sizeof(value) <= N);
        std::memcpy(bytes + off, &value, sizeof(value));
    }
};

struct Memory {
    Block<0x1860> handler;
    Block<0x478> file;
    Block<0xd0> quest;
    Block<0x88> script;
    Block<0x28> locals, mapName, eventName;
    Block<0x10> defs, head, last;
    Block<0x18> map, event;
    Word code = 0x1d;
    int calls = 0;
    bool bad = false;

    Memory() {
        handler.put(0x1040, 3u);
        handler.put(0x1058, file.ptr());
        std::memcpy(file.bytes + 0x28, "OBScriptBridge.esp", 19);
        file.bytes[0x440] = 2;
        quest.bytes[8] = 0x3b;
        quest.put(0x10, 0x02000ed3u);
        quest.put(0x38, script.ptr());
        quest.put(0xb0, locals.ptr());
        quest.put(0xc0, "OBScriptBridgeQuest");
        script.bytes[8] = 0xd;
        script.put(0x10, 0x02000ed4u);
        script.put(0x38, 4u);
        script.put(0x3c, 1694u);
        script.bytes[0x40] = 1;
        script.put(0x50, &code);
        script.put(0x78, mapName.ptr());
        script.put(0x80, defs.ptr());
        defs.put(0, eventName.ptr());
        mapName.put(0, 1465u);
        mapName.put(0x18, "dungeonmap");
        eventName.put(0, 1694u);
        eventName.put(0x18, "dungeonmapevent");
        locals.put(0, script.ptr());
        locals.put(0x18, head.ptr());
        head.put(0, event.ptr());
        head.put(8, last.ptr());
        last.put(0, map.ptr());
        event.put(0, 1694u);
        map.put(0, 1465u);
    }
};
Memory *active;
void *lookup(Word id) {
    if (id == 0x02000ed3)
        return active->quest.ptr();
    return id == 0x02000ed4 ? active->script.ptr() : nullptr;
}
bool condition(void *owner, void *target, void *argument, double *out) {
    assert(!owner && target == active->quest.ptr());
    auto id = reinterpret_cast<std::uintptr_t>(argument);
    assert(id == 1465 || id == 1694);
    ++active->calls;
    auto &record = id == 1465 ? active->map : active->event;
    std::memcpy(out, record.bytes + 8, 8);
    if (active->bad)
        *out = 0;
    return true;
}
native::Binding bind(Memory &m) {
    active = &m;
    return native::Binding::discover(m.handler.ptr(), lookup, condition);
}
template <class F> void reject(F f) {
    try {
        f();
        assert(false);
    } catch (const Error &) {
    }
}
template <class F> void rejectLayout(F mutate) {
    Memory m;
    mutate(m);
    reject([&] { bind(m); });
    assert(m.calls == 0);
}
} // namespace

int main() {
    Memory m;
    auto slots = bind(m);
    assert(slots.id() == 0x02000ed3);
    slots.write(1465, 4294967295.);
    slots.write(1694, 17.);
    assert(slots.read(1465) == 4294967295. && slots.read(1694) == 17.);
    assert(m.calls == 2);
    reject([&] { slots.write(5, 22.); });
    reject([&] { slots.read(1); });
    for (double invalid : {-1., 1.5, 4294967296., std::numeric_limits<double>::quiet_NaN()})
        reject([&] { slots.write(1465, invalid); });
    assert(slots.read(1465) == 4294967295.);
    m.bad = true;
    reject([&] { slots.read(1465); });
    m.bad = false;
    slots.write(1465, 0.);
    slots.write(1694, 0.);
    assert(slots.read(1465) == 0 && slots.read(1694) == 0);
    m.last.put(0, m.mapName.ptr());
    reject([&] { slots.write(1465, 9.); });
    m.last.put(0, m.map.ptr());
    m.quest.put(0xb0, nullptr);
    reject([&] { slots.write(1465, 9.); });
    rejectLayout([](auto &v) { v.file.bytes[0x28] = 'Z'; });
    rejectLayout([](auto &v) { v.file.bytes[0x440] = 3; });
    rejectLayout([](auto &v) { v.handler.put(0x1050, v.file.ptr()); });
    rejectLayout([](auto &v) { v.quest.put(0xc0, "OBScriptBridgeQuestExtra"); });
    rejectLayout([](auto &v) { v.quest.bytes[8] = 0xd; });
    rejectLayout([](auto &v) { v.script.put(0x10, 0x03000ed4u); });
    rejectLayout([](auto &v) { v.code = 0x42; });
    rejectLayout([](auto &v) { v.locals.put(0, nullptr); });
    rejectLayout([](auto &v) { v.quest.put(0xb0, nullptr); });
    rejectLayout([](auto &v) { v.mapName.put(0x18, "dungeonmapevent"); });
    rejectLayout([](auto &v) { v.map.bytes[0x10] = 1; });
    rejectLayout([](auto &v) { v.last.put(0, v.event.ptr()); });
    rejectLayout([](auto &v) { v.last.put(8, v.head.ptr()); });
    rejectLayout([](auto &v) { v.head.put(8, nullptr); });
    rejectLayout([](auto &v) { v.last.put(0, v.mapName.ptr()); });
}
