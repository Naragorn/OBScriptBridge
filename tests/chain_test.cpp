#include "chain.hpp"
#include "host_slots.hpp"
#include <cassert>
#include <filesystem>
#include <fstream>
#include <iostream>

using namespace bridge;
using namespace bridge::chain;
namespace fs = std::filesystem;
using Buffer = std::vector<std::uint8_t>;

Buffer read(const fs::path &path) {
    std::ifstream input(path, std::ios::binary);
    assert(input);
    return Buffer(std::istreambuf_iterator<char>(input), {});
}

template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("invalid chain accepted");
}

void testChain(const Pair &pair, const Program &program) {
    HostSlots host;
    Session session(pair, host);
    transaction(host, [&] {
        auto init = session.execute(program.init);
        assert(init.constructs == 99 && init.resizes == 96 && session.inspect(true).cells == 2880);
        auto start = session.inspect(false);
        session.execute(program.events);
        assert(host.read(1735) == 13 && host.read(1736) == 15 && host.read(1737) == 14);
        host.write(1819, 20);
        for (int direction : {2, 1, 1})
            session.execute(program.tunnel, {0, direction});
        assert(session.cell(1465, 1, 1) == 5);
        auto observation = session.execute(program.alcove, {0, 1, 1}, {19, 32});
        assert(observation.draws == 2 && observation.direction == 1 &&
               observation.sides.count == 2);
        assert(session.cell(1694, 1, 1) == 14 && session.cell(1694, 0, 1) == 15 &&
               session.cell(1694, 2, 1) == 15);
        assert(session.cell(1673, 1, 1) == 0 && observation.writes == 3);
        auto changed = session.inspect(false);
        auto repeat = session.execute(program.init);
        assert(!repeat.constructs && !repeat.resizes && session.inspect(false) == changed);
        assert(changed.ids == start.ids && changed.digest != start.digest);
        auto again = session.execute(program.alcove, {0, 1, 1});
        assert(!again.writes && !again.draws);
    });
    for (auto id : slots)
        assert(host.read(id) == 0);
    host.write(1819, 7);
    reject([&] { transaction(host, [] {}); });
    assert(host.read(1819) == 7);
    host.write(1819, 0);
    Session s(pair, host);
    transaction(host, [&] {
        auto empty = s.arrays.construct();
        host.write(1465, empty);
        assert(s.execute(program.init).constructs == 0 && host.read(1465) == empty);
    });
}

void mutations(const Pair &pair, const Program &program) {
    HostSlots host;
    auto bad = [&](Function f, size_t offset, std::uint8_t byte, std::initializer_list<int> args) {
        Buffer code(f.code.begin(), f.code.end());
        assert(offset < code.size() && code[offset] != byte);
        code[offset] = byte;
        f.code = code;
        Session s(pair, host);
        reject([&] {
            transaction(host, [&] {
                if (f.id != program.init.id) {
                    s.execute(program.init);
                    s.execute(program.events);
                    host.write(1819, 20);
                    for (int d : {2, 1, 1})
                        s.execute(program.tunnel, {0, d});
                }
                if (f.id == program.alcove.id)
                    s.execute(f, args, {19, 32});
                else
                    s.execute(f, args);
            });
        });
        for (auto id : slots)
            assert(!host.read(id));
    };
    bad(program.init, 4, 194, {});
    bad(program.init, 459 - 392 + 14, 1, {});
    bad(program.init, 429 - 392 + 9, 1, {});
    bad(program.init, 3669 - 392, 0xff, {});
    bad(program.alcove, 209 + 18, 1, {0, 1, 1});
    bad(program.alcove, 209 + 4, 10, {0, 1, 1});
    bad(program.tunnel, 23 + 4, 2, {0, 1});
    bad(program.tunnel, 77 + 4, 7, {0, 1});
    bad(program.tunnel, 77 + 4, 4, {0, 1});
    Session invalid(pair, host);

    transaction(host, [&] {
        invalid.execute(program.init);
        reject([&] { invalid.execute(program.alcove, {65536, 1, 1}); });
        reject([&] { invalid.execute(program.tunnel, {0, 8}); });
    });
    auto init = program.init;
    Buffer code(init.code.begin(), init.code.end());
    code.at(5954 - 392) = 7;
    init.code = code;
    Session s(pair, host);
    transaction(host, [&] {
        s.execute(init);
        for (Word v = 1476; v <= 1481; ++v)
            for (int i = 0; i < 30; ++i)
                assert(s.arrays.get(static_cast<Word>(host.read(v)), i) == (v == 1481 ? 7 : 0));
        reject([&] { s.inspect(true); });
    });
}

// Host-only mutations below the file integrity boundary distinguish an
// interpreter from pre-filled arrays or fixed event and branch results.
void changedOperands(const Pair &pair, const Program &program) {
    auto init = program.init;
    Buffer guard(init.code.begin(), init.code.end());
    assert(guard.at(34) == 1);
    guard[34] = 0;
    init.code = guard;
    HostSlots host;
    Session s(pair, host);
    transaction(host, [&] {
        assert(s.execute(init).constructs == 0);
        host.write(1465, s.arrays.construct());
        reject([&] { s.execute(init); });
    });
    auto changed = program;
    Buffer assignments(program.events.code.begin(), program.events.code.end());
    assert(assignments.at(14) == '3');
    assignments[14] = '2';
    changed.events.code = assignments;
    auto observed = walk(changed, pair, host, {"211", 1, 1, 19, 33});
    assert(observed.normal == 12 && observed.center == 12 && observed.action.writes == 3);
    Session live(pair, host);
    transaction(host, [&] {
        live.execute(program.init);
        live.execute(program.events);
        host.write(1819, 20);
        for (int d : {1, 1})
            live.execute(program.tunnel, {0, d});
        reject([&] { live.execute(program.alcove, {0, 0, 1}, {100, 32}); });
        reject([&] { live.execute(program.alcove, {0, 0, 1}, {19}); });
        auto calls = live.execute(program.alcove, {0, 0, 1}, {19, 32}).sides;
        assert(calls.count == 2 && calls.visits[0].x == -1 && calls.visits[0].y == 1 &&
               calls.visits[1].x == 1 && calls.visits[1].y == 1);
    });
}

int main(int argc, char **argv) {
    assert(argc == 2);
    fs::path root = argv[1];
    auto raw = read(root / "pair.bin"), chain = read(root / "chain.bin"),
         tunnel = read(root / "tunnel.bin"), events = read(root / "events.bin");
    auto pair = parse(raw);
    auto program = decode(chain, tunnel, events, pair);
    testChain(pair, program);
    mutations(pair, program);
    changedOperands(pair, program);
    tunnel.pop_back();
    reject([&] { decode(chain, tunnel, events, pair); });
    std::cout << "Original initializer, tunnel, nested calls and mutations passed\n";
}
