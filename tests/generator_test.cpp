#include "generator.hpp"
#include "host_slots.hpp"
#include <cassert>
#include <filesystem>
#include <fstream>
#include <iostream>

using namespace bridge;
namespace gen = bridge::generator;
namespace fs = std::filesystem;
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
    throw std::runtime_error("invalid generator accepted");
}

void directions(const Pair &pair, const gen::Program &scripts) {
    HostSlots host;
    for (auto [d, code] : {std::pair{1, 1028}, {2, 1032}, {4, 1025}, {8, 1026}}) {
        gen::Runtime runtime(scripts, {24, 20, 33, 15});
        chain::Session s(pair, host, &runtime);
        chain::transaction(
            host,
            [&] {
                gen::initialize(s, scripts, false);
                assert(gen::mapDigest(s) == 475039447);
                auto root = s.root(1674);
                assert(s.arrays.hasKey(root, 1) && s.arrays.numeric(root).at(1) == 0);
                assert(!s.arrays.hasKey(root, 1029));
                assert(s.arrays.packedSize(s.root(1706)) == 16);
                assert(host.read(1725) == 5 && host.read(1726) == 6 && host.read(1828) == 20);
                int dx = (d == 2) - (d == 8), dy = (d == 1) - (d == 4);
                for (int step = 0; step < 2; ++step)
                    s.execute(scripts.get(gen::parent), {1, d});
                assert(s.cell(1465, 10 + dx, 10 + dy) == code);
                assert(s.cell(1673, 10 + dx, 10 + dy) == -128 &&
                       s.cell(1673, 10 + 2 * dx, 10 + 2 * dy) == -128);
                assert(runtime.counters.stairs == 2 && !runtime.counters.assign);
            },
            gen::slots);
    }
}
void autoRun(const Pair &pair, const gen::Program &scripts) {
    HostSlots host;
    gen::Runtime runtime(scripts, {25, 20, 33, 14});
    chain::Session s(pair, host, &runtime);
    chain::transaction(
        host,
        [&] {
            gen::initialize(s, scripts, true);
            s.execute(scripts.get(gen::scheduler), {0});
            assert(runtime.route == "1111");
            assert(s.cell(1694, 10, 26) == 38 && s.cell(1694, 10, 27) == 37);
            assert(s.cell(1694, 10, 28) == 20 && s.cell(1694, 10, 29) == 4);
            assert(host.read(1483) == 0 && host.read(1687) == 4 && host.read(1708) == 1);
            auto &c = runtime.counters;
            assert(c.parent == 4 && c.gate == 4 && c.assign == 1 && c.pick == 5 && c.allowed == 5 &&
                   c.done == 1 && c.red == 1);
        },
        gen::slots);
    for (auto slot : gen::slots)
        assert(!host.read(slot));
}
void seededRun(const Pair &pair, const gen::Program &scripts) {
    gen::Runtime sample(scripts, {}, 1234);
    for (int roll : {31, 93, 50, 78, 56, 31})
        assert(sample.percent(gen::parent, 0) == roll);
    HostSlots host;
    gen::Runtime runtime(scripts, {}, 6);
    chain::Session s(pair, host, &runtime);
    chain::transaction(
        host,
        [&] {
            gen::initialize(s, scripts, true);
            assert(host.read(1679) == 50 && host.read(1680) == 250 && host.read(1698) == 15);
            s.execute(scripts.get(gen::scheduler), {0});
            assert(runtime.route == "2221111111244222221111111888444488881118844488888881888");
            auto &c = runtime.counters;
            assert(c.parent == 55 && c.pick == 56 && c.allowed == 56 && c.red == 1 && !c.done);
            assert(c.assign == 6 && c.stairs == 9 && c.draws == 306);
            assert(s.cell(1694, 11, 10) == 38 && s.cell(1694, 13, 11) == 37);
            assert(s.cell(1694, 12, 20) == 14 && s.cell(1694, 0, 19) == 4);
            assert(host.read(1483) == 0 && host.read(1708) == 6 && host.read(1716) == 0);
        },
        gen::slots);
}
void trappedDigger(const Pair &pair, const gen::Program &scripts) {
    HostSlots host;
    gen::Runtime runtime(scripts, {}, 3);
    chain::Session s(pair, host, &runtime);
    try {
        chain::transaction(
            host,
            [&] {
                gen::initialize(s, scripts, true);
                s.execute(scripts.get(gen::scheduler), {0});
            },
            gen::slots);
        assert(false);
    } catch (const Error &e) {
        assert(std::string_view(e.what()) == "generator statement budget exhausted");
        assert(runtime.route.size() == 43 && runtime.remaining == 0 && !runtime.counters.red);
    }
    for (auto slot : gen::slots)
        assert(!host.read(slot));
}
void limits(const Pair &pair, const gen::Program &scripts) {
    HostSlots host;
    host.write(1739, 123);
    reject([&] { chain::transaction(host, [] { assert(false); }, gen::slots); });
    assert(host.read(1739) == 123);
    host.write(1739, 0);
    gen::Runtime runtime(scripts, {25, 20, 33, 14});
    chain::Session s(pair, host, &runtime);
    try {
        chain::transaction(
            host,
            [&] {
                gen::initialize(s, scripts, false);
                host.write(1679, 100);
                runtime.remaining = 1000;
                s.execute(scripts.get(gen::scheduler), {0});
            },
            gen::slots);
        assert(false);
    } catch (const Error &e) {
        assert(std::string_view(e.what()) == "generator statement budget exhausted");
    }
    for (auto slot : gen::slots)
        assert(!host.read(slot));
    gen::Runtime full(scripts, {25, 20, 33, 14});
    chain::Session capped(pair, host, &full);
    chain::transaction(
        host,
        [&] {
            gen::initialize(capped, scripts, false);
            host.write(1708, 15);
            for (int step = 0; step < 3; ++step)
                capped.execute(scripts.get(gen::parent), {1, 1});
            assert(!full.counters.assign && host.read(1708) == 15 && host.read(1716) == 0);
            assert(capped.cell(1694, 10, 11) == 20 && capped.cell(1694, 10, 12) == 20);
        },
        gen::slots);
}
void mutations(const Pair &pair, const gen::Program &scripts) {
    HostSlots host;
    auto bad = [&](Word id, size_t offset, std::uint8_t byte) {
        auto copy = scripts;
        auto &f = copy.entry(id).function;
        Buffer body(f.code.begin(), f.code.end());
        assert(body.at(offset) != byte);
        body.at(offset) = byte;
        f.code = body;
        gen::Runtime runtime(copy, {24, 20, 33, 15});
        chain::Session s(pair, host, &runtime);
        reject([&] {
            chain::transaction(
                host,
                [&] {
                    gen::initialize(s, copy, true);
                    s.execute(copy.get(gen::scheduler), {0});
                },
                gen::slots);
        });
        for (auto slot : gen::slots)
            assert(!host.read(slot));
    };
    bad(gen::scheduler, 24, 0);
    bad(gen::scheduler, 241, 0);
    bad(gen::parent, 790 + 8, 5);
    bad(gen::tiles, 2928 + 9, 1);
    auto changed = scripts;
    auto &f = changed.entry(gen::tiles).function;
    Buffer body(f.code.begin(), f.code.end());
    assert(body.at(3086) == 1);
    body.at(3086) = 90;
    f.code = body;
    gen::Runtime runtime(changed, {24, 20, 33, 15});
    chain::Session s(pair, host, &runtime);
    chain::transaction(
        host,
        [&] {
            gen::initialize(s, changed, false);
            s.execute(changed.get(gen::parent), {1, 1});
            assert(runtime.counters.misses == 1 && runtime.counters.draws == 0);
            assert(s.cell(1465, 10, 10) == 0);
        },
        gen::slots);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    fs::path root = argv[1];
    auto p = read(root / "pair.bin"), a = read(root / "chain.bin"), t = read(root / "tunnel.bin"),
         e = read(root / "events.bin"), b = read(root / "generator.bin");
    auto pair = parse(p);
    auto previous = chain::decode(a, t, e, pair);
    auto scripts = gen::decode(b, a, previous);
    directions(pair, scripts);
    autoRun(pair, scripts);
    seededRun(pair, scripts);
    trappedDigger(pair, scripts);
    limits(pair, scripts);
    mutations(pair, scripts);
    b.pop_back();
    reject([&] { gen::decode(b, a, previous); });
    std::cout << "Original outpost, stairs, lever, gate, scheduler and mutation tests passed\n";
}
