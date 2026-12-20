#include "position.hpp"
#include <cassert>
#include <cmath>
#include <cstring>
#include <limits>
#include <sstream>

using namespace bridge;
namespace {
template <std::size_t N> struct Block {
    std::array<unsigned char, N> data{};
    template <class T> void put(std::size_t offset, T value) {
        assert(offset + sizeof(value) <= N);
        std::memcpy(data.data() + offset, &value, sizeof(value));
    }
};

struct World {
    Block<0x88> player;
    Block<0x18> room, other;
    void *playerRecord = player.data.data();
    void *roomRecord = room.data.data();
    World() {
        player.put(8, std::uint8_t{0x32});
        player.put(0x10, 0x14u);
        player.put(0x60, 1.25f);
        player.put(0x64, -1234.5f);
        player.put(0x68, 0.125f);
        player.put(0x6c, -64.f);
        player.put(0x80, roomRecord);
        room.put(8, std::uint8_t{0x30});
        room.put(0x10, 0x02000010u);
        other = room;
    }
};
World *world;
void *lookup(Word id) {
    if (id == 0x14)
        return world->playerRecord;
    if (id == 0x02000010)
        return world->roomRecord;
    if (id == 0x00010a2b)
        return world->other.data.data();
    return nullptr;
}

template <class F> void reject(F change) {
    World w;
    world = &w;
    change(w);
    try {
        native::positionStep(lookup, 1, 123);
        assert(false);
    } catch (const Error &) {
    }
}

void checkSamples() {
    World w;
    world = &w;
    auto before = w;
    assert(native::positionStep(lookup, 17, 4294967321ULL) ==
           "17 position 4294967321 20 33554448 -1234.5 0.125 -64 1.25");
    assert(w.player.data == before.player.data && w.room.data == before.room.data);
    w.other.put(0x10, 0x00010a2bu);
    w.player.put(0x80, w.other.data.data());
    const float updated = std::nextafter(-1234.5f, 0.f);
    w.player.put(0x64, updated);
    std::istringstream input(native::positionStep(lookup, 18, 4294968321ULL));
    Word step, player, cell;
    std::uint64_t tick;
    std::string command;
    float x, y, z, yaw;
    assert(input >> step >> command >> tick >> player >> cell >> x >> y >> z >> yaw);
    assert(input.eof() && command == "position" && step == 18 && tick == 4294968321ULL);
    assert(player == 0x14 && cell == 0x00010a2bu && x == updated);
    assert(y == 0.125f && z == -64.f && yaw == 1.25f);
}
} // namespace

int main() {
    checkSamples();
    try {
        native::positionStep(nullptr, 1, 123);
        assert(false);
    } catch (const Error &) {
    }
    reject([](auto &w) { w.playerRecord = nullptr; });
    reject([](auto &w) { w.player.put(8, std::uint8_t{0x31}); });
    reject([](auto &w) { w.player.put(0x10, 7u); });
    reject([](auto &w) { w.player.put(0x80, static_cast<void *>(nullptr)); });
    reject([](auto &w) { w.room.put(8, std::uint8_t{0x31}); });
    reject([](auto &w) { w.room.put(0x10, 0u); });
    reject([](auto &w) { w.room.put(0x10, 0x02000011u); });
    reject([](auto &w) { w.roomRecord = nullptr; });
    reject([](auto &w) { w.roomRecord = w.other.data.data(); });
    constexpr float inf = std::numeric_limits<float>::infinity();
    for (auto offset : {0x60, 0x64, 0x68, 0x6c})
        for (auto bad : {inf, -inf, std::numeric_limits<float>::quiet_NaN()})
            reject([&](auto &w) { w.player.put(offset, bad); });
}
