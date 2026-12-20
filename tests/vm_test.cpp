#ifdef NDEBUG
#error These tests require assertions
#endif
#include "fixture.hpp"
#include "host_slots.hpp"
#include <cassert>
#include <fstream>
#include <iostream>
#include <vector>

using namespace bridge;

template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("accepted invalid input");
}

void liveArrays(const Pair &pair) {
    HostSlots slots;
    Arrays arrays;
    auto terrain = arrays.create(30);
    auto events = arrays.create(30);
    auto other = arrays.create(30);
    auto small = arrays.create(1);
    QuestArrays quest(pair, slots, arrays);
    auto check = [&](int direction = 0) { return run(pair, {28, 29, direction}, quest); };
    reject([&] { check(); });
    quest.transaction([&] {
        quest.bind(terrain, events);
        assert(check().value == 1);
        for (auto id : {terrain, events}) {
            for (double sign : {-1., 1.}) {
                arrays.set(id, 28, 29, sign * 0.00005);
                assert(check().value == 1);
                arrays.set(id, 28, 29, sign * 0.0001f);
                assert(check().value == 0);
                arrays.set(id, 28, 29, 0);
            }
        }
        arrays.set(terrain, 28, 29, 0.0625);
        assert(check().value == 0);
        slots.write(1465, other);
        assert(check().value == 1);
        arrays.set(events, 28, 29, -1.25);
        assert(check().value == 0);
        slots.write(1465, small);
        assert(check().value == 1);
        slots.write(1465, terrain);
        arrays.set(terrain, 27, 29, 0.0625);
        assert(check(1).count == 1);
        slots.write(1694, 0xffffffffu);
        reject([&] { check(); });
        quest.bind(0, events);
        reject([&] { check(1); });
    });
    assert(slots.read(1465) == 0 && slots.read(1694) == 0);
}

Result simulate(const Pair &pair, const Case &c) {
    HostSlots slots;
    Arrays arrays;
    QuestArrays quest(pair, slots, arrays);
    auto a = arrays.create(3), b = arrays.create(3);
    applyCase(arrays, a, b, c);
    quest.bind(a, b);
    return run(pair, c.args, quest);
}

int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream file(argv[1], std::ios::binary);
    std::vector<uint8_t> bytes(std::istreambuf_iterator<char>{file}, {});
    assert(bytes.size() == 568);
    auto pair = parse(bytes);
    liveArrays(pair);
    auto check = [&](int x, int y, int direction, unsigned mask, unsigned events, int expected,
                     int n) {
        auto result = simulate(pair, {{x, y, direction}, 3, mask, events});
        assert(result.value == expected && result.count == n);
    };
    check(2, 2, 0, 0, 0, 1, 0);
    check(2, 2, 0, 256, 0, 0, 0);
    check(-1, 1, 0, 511, 511, 1, 0);
    check(1, 1, 1, 2, 0, 0, 1);
    check(1, 1, 4, 0, 128, 0, 2);
    check(1, 1, 2, 8, 0, 0, 1);
    check(1, 1, 8, 0, 32, 0, 2);
    check(1, 1, 1, 16, 16, 1, 2);
    check(0, 0, 1, 0, 8, 0, 2);
    reject([&] { simulate(pair, {{1, 1, 3}, 3, 0, 0}); });
    reject([&] { simulate(pair, {{1, 1, 0}, 6, 0, 0}); });
    reject([&] { simulate(pair, {{1, 1, 0}, 3, 512, 0}); });
    for (size_t n = 0; n < bytes.size(); ++n)
        reject([&] { parse(std::span(bytes).first(n)); });
    auto bad = pair;
    bad.caller.ref = 0;
    reject([&] { simulate(bad, {{1, 1, 1}, 3, 0, 0}); });
    bad = pair;
    bad.map = 0;
    reject([&] { simulate(bad, {{1, 1, 0}, 3, 0, 0}); });
    // Change the first comparison constant to prove the bytecode controls the axis.
    auto copy = bytes;
    auto offset = pair.caller.code.data() - bytes.data();
    assert(copy[offset + 39] == '1');
    copy[offset + 39] = '3';
    assert(simulate(parse(copy), {{1, 1, 1}, 3, 2, 0}).value == 1);
    copy[offset + 39] = '?';
    reject([&] { simulate(parse(copy), {{1, 1, 1}, 3, 2, 0}); });
    std::cout << "VM checks passed\n";
}
