#include "host_slots.hpp"
#include "rooms.hpp"
#include <cassert>
#include <filesystem>
#include <fstream>
#include <iostream>

using namespace bridge;
namespace fs = std::filesystem;
namespace gen = bridge::generator;
namespace r = bridge::rooms;
using Buffer = std::vector<std::uint8_t>;

Buffer read(const fs::path &file) {
    std::ifstream input(file, std::ios::binary);
    assert(input);
    return {std::istreambuf_iterator<char>(input), {}};
}
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("invalid room probe accepted");
}
void integrated(const Pair &pair, const gen::Program &base, const r::Program &program) {
    HostSlots host;
    for (auto [test, key] : {std::pair{r::Mode::iron, 9},
                             {r::Mode::bronze, 10},
                             {r::Mode::silver, 11},
                             {r::Mode::gold, 12}}) {
        r::Context context(program, test);
        gen::Runtime runtime(base, {});
        runtime.rooms = &context;
        chain::Session s(pair, host, &runtime);
        chain::transaction(
            host,
            [&] {
                r::initialize(s, context);
                assert(s.arrays.packedSize(s.root(1797)) == 16);
                assert(host.read(1483) == 1 && host.read(1778) == 1 && !host.read(1716));
                s.execute(base.get(gen::scheduler), {0});
                assert(runtime.counters.parent == 35 && runtime.counters.red == 3);
                assert(runtime.counters.assign == 1 && runtime.counters.pick == 38);
                assert(host.read(1483) == 0 && host.read(1708) == 1 && host.read(1716) == 0);
                assert(s.arrays.get(s.root(1797), 1) == key);
                assert(s.cell(1694, 15, 29) == 4 && s.cell(1694, 29, 27) == 4 &&
                       s.cell(1694, 0, 27) == 4);
                assert(s.cell(1694, 14, 24) == 39 && s.cell(1694, 15, 25) == key + 32 &&
                       s.cell(1694, 15, 26) == 37);
                assert(s.cell(1694, 11, 23) == 40 && s.cell(1694, 12, 24) == 40 &&
                       s.cell(1694, 13, 25) == 40);
                assert(s.cell(1694, 13, 23) == 17);
                assert(s.cell(1465, 12, 24) == 2048 + 240 && s.cell(1465, 13, 24) == 2048 + 152);
                assert(s.cell(1465, 15, 27) == 15);
                assert(context.peak == 3 && context.randomCalls == 14);
            },
            r::slots);
        for (auto slot : r::slots)
            assert(host.read(slot) == 0);
    }
}
void seeded(const Pair &pair, const gen::Program &base, const r::Program &program) {
    HostSlots host;
    r::Context context(program, r::Mode::seed1871);
    gen::Runtime runtime(base, {});
    runtime.rooms = &context;
    chain::Session s(pair, host, &runtime);
    chain::transaction(
        host,
        [&] {
            r::initialize(s, context);
            s.execute(base.get(gen::scheduler), {0});
            assert(context.peak == 2 && runtime.counters.parent == 21 && runtime.counters.red == 2);
            assert(context.count(r::split) == 1 && context.count(r::side) == 1 &&
                   context.count(r::create) == 1);
            assert(context.count(r::actors) == 1 && context.count(r::treasure) == 4);
            assert(host.read(1743) == 4 && host.read(1744) == 21 && host.read(1745) == 5 &&
                   host.read(1746) == 6);
            assert(runtime.counters.draws == 113 && context.randomCalls == 28);
            assert(context.randomState == 1206160650u);
            assert(s.cell(1694, 4, 24) == 17 && s.cell(1694, 6, 21) == 18);
            assert(s.cell(1694, 4, 22) == 40 && s.cell(1694, 6, 23) == 40);
            assert(s.arrays.get(s.root(1797), 1) == 12);
            int actors = 0;
            for (int x = 4; x <= 8; ++x)
                for (int y = 21; y <= 26; ++y) {
                    assert(s.cell(1465, x, y) > 2048);
                    actors += s.cell(1694, x, y) == 40;
                }
            assert(actors == 7);
            assert(s.cell(1694, 15, 29) == 4 && s.cell(1694, 0, 28) == 4);
            assert(!host.read(1483));
        },
        r::slots);
}
void guardedFailures(const Pair &pair, const gen::Program &base, const r::Program &program) {
    HostSlots host;
    for (auto script : {r::keyhole, r::split}) {
        r::Context context(program, r::Mode::gold);
        gen::Runtime runtime(base, {});
        runtime.rooms = &context;
        chain::Session s(pair, host, &runtime);
        try {
            chain::transaction(
                host,
                [&] {
                    r::initialize(s, context);
                    if (script == r::keyhole) {
                        for (Word id = 1783; id <= 1786; ++id)
                            host.write(id, 0);
                        s.execute(program.get(script));
                    } else {
                        host.write(1483, 28);
                        s.execute(program.get(script), {1});
                    }
                },
                r::slots);
            assert(false);
        } catch (const Error &e) {
            assert(std::string_view(e.what()) ==
                   (script == r::keyhole ? "division by zero" : "invalid digger count"));
        }
        for (auto slot : r::slots)
            assert(host.read(slot) == 0);
    }
}
void mutations(const Pair &pair, const gen::Program &base, const r::Program &program) {
    HostSlots host;
    auto bad = [&](Word id, size_t index, std::uint8_t value) {
        auto copy = program;
        auto &script = copy.entry(id).function;
        Buffer data(script.code.begin(), script.code.end());
        assert(data.at(index) != value);
        data.at(index) = value;
        script.code = data;
        r::Context context(copy, r::Mode::gold);
        gen::Runtime runtime(base, {});
        runtime.rooms = &context;
        chain::Session s(pair, host, &runtime);
        reject([&] {
            chain::transaction(
                host,
                [&] {
                    r::initialize(s, context);
                    s.execute(base.get(gen::scheduler), {0});
                },
                r::slots);
        });
        for (auto slot : r::slots)
            assert(host.read(slot) == 0);
    };
    bad(r::position, 72, 's');
    bad(r::position, 159 + 4, 's');
    bad(r::position, 972 + 10, 7);
    bad(r::keyhole, 192 + 4 + 5 + 2, 0);
    bad(r::treasure, 42, 0);
    bad(r::treasure, 15 + 4 * 3 + 1, 1);
    bad(r::actors, 520 + 4 + 6, 8);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    fs::path dir = argv[1];
    auto p = read(dir / "pair.bin"), a = read(dir / "chain.bin"), t = read(dir / "tunnel.bin"),
         e = read(dir / "events.bin"), b = read(dir / "generator.bin"), c = read(dir / "rooms.bin");
    auto pair = parse(p);
    auto previous = chain::decode(a, t, e, pair);
    auto base = gen::decode(b, a, previous);
    auto program = r::decode(c, a);
    integrated(pair, base, program);
    seeded(pair, base, program);
    guardedFailures(pair, base, program);
    mutations(pair, base, program);
    c.pop_back();
    reject([&] { r::decode(c, a); });
    std::cout << "Original room, split, keyed gates and mutation tests passed\n";
}
