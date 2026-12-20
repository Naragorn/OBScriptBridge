#ifdef NDEBUG
#error These tests require assertions
#endif
#include "vm.hpp"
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

int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream file(argv[1], std::ios::binary);
    std::vector<uint8_t> bytes(std::istreambuf_iterator<char>{file}, {});
    assert(bytes.size() == 568);
    auto pair = parse(bytes);
    auto check = [&](int x, int y, int direction, unsigned mask, unsigned events, int expected,
                     int n) {
        auto result = run(pair, {x, y, direction, 3, mask, events});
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
    reject([&] { run(pair, {1, 1, 3, 3, 0, 0}); });
    reject([&] { run(pair, {1, 1, 0, 6, 0, 0}); });
    reject([&] { run(pair, {1, 1, 0, 3, 512, 0}); });
    for (size_t n = 0; n < bytes.size(); ++n)
        reject([&] { parse(std::span(bytes).first(n)); });
    auto bad = pair;
    bad.caller.ref = 0;
    reject([&] { run(bad, {1, 1, 1, 3, 0, 0}); });
    bad = pair;
    bad.map = 0;
    reject([&] { run(bad, {1, 1, 0, 3, 0, 0}); });
    // Change the first comparison constant to prove the bytecode controls the axis.
    auto copy = bytes;
    auto offset = pair.caller.code.data() - bytes.data();
    assert(copy[offset + 39] == '1');
    copy[offset + 39] = '3';
    assert(run(parse(copy), {1, 1, 1, 3, 2, 0}).value == 1);
    copy[offset + 39] = '?';
    reject([&] { run(parse(copy), {1, 1, 1, 3, 2, 0}); });
    std::cout << "VM checks passed\n";
}
