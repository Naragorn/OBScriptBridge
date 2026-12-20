#pragma once
#include "chain.hpp"
#include "generator_slots.hpp"
#include <string>

namespace bridge::rooms {
struct Context;
}
namespace bridge::generator {
constexpr Word parent = 0x0150bf96, stairs = 0x0150cd47, gate = 0x01518845, assign = 0x0151b199,
               tiles = 0x0150bf95, events = 0x01513625, scheduler = 0x0150a417, pick = 0x0150bf98,
               allowed = 0x0150bf97, done = 0x0151e17b, red = 0x0151e178, alcove = 0x0151bf48;
constexpr std::array order{parent,    stairs, gate,    assign, tiles, events,
                           scheduler, pick,   allowed, done,   red};

struct Script {
    Function function{};
    Bytes references;
    Word target(Word ref) const;
};
struct Program {
    std::array<Script, order.size()> scripts{};
    chain::Program base{};
    Function gateCreate{}, gateResize{};
    Script &entry(Word id);
    const Function &get(Word id) const;
    Word target(Word source, Word ref) const;
    const Function &lookup(Word source, Word ref) const;
};
Program decode(Bytes raw, Bytes chainData, const chain::Program &base);
Word nextDraw(Word &state);
struct Rolls {
    int stairs, alcove, secret, gate;
};
struct Counters {
    int parent{}, stairs{}, alcove{}, gate{}, assign{}, misses{}, draws{};
    int pick{}, allowed{}, done{}, red{};
};
struct Runtime {
    const Program &scripts;
    Rolls rolls;
    Counters counters{};
    std::string route;
    unsigned remaining = 20000;
    Word randomState;
    rooms::Context *rooms{};
    Runtime(const Program &p, Rolls v, Word seed = 0) : scripts(p), rolls(v), randomState(seed) {}
    void enter(Word script);
    int percent(Word script, int index);
};
void initialize(chain::Session &, const Program &, bool automatic);
Word mapDigest(const chain::Session &);
void writeCells(const chain::Session &, std::ostream &);
void exercise(const Program &, const Pair &, QuestSlots &, std::ostream &);
} // namespace bridge::generator
