#pragma once
#include "generator.hpp"
#include "rooms_slots.hpp"
namespace bridge::rooms {
constexpr Word front = 0x0150c66d, side = 0x0150c66e, fit = 0x0150c66f, create = 0x0150c670,
               entrance = 0x0150c671, position = 0x0150cd46, split = 0x0150d41d,
               addKey = 0x0151aa8a, actors = 0x015203c1, treasure = 0x01528d3e,
               keyhole = 0x0152df52;
constexpr std::array order{front, side,   fit,    create,   entrance, position,
                           split, addKey, actors, treasure, keyhole};

constexpr bool isFloat(Word script, Word local) {
    if (script == position)
        return local == 5;
    if (script == actors)
        return local == 11 || (local >= 13 && local <= 16) || local == 27;
    return script == treasure && local >= 3 && local <= 6;
}
struct Program {
    std::array<generator::Script, order.size()> scripts{};
    Function createLevels{}, resizeLevels{};
    generator::Script &entry(Word id);
    const Function &get(Word id) const;
    const Function &lookup(const generator::Program &base, Word source, Word ref) const;
};
Program decode(Bytes raw, Bytes chainData);

enum class Mode {
    iron,
    bronze,
    silver,
    gold,
    front,
    blocked,
    border,
    pending,
    plate,
    halfsplit,
    nosplit,
    north,
    south,
    west,
    seed1871
};
struct Context {
    const Program &program;
    Mode mode;
    std::array<int, order.size()> calls{};
    int peak = 1, randomCalls{}, schedulerDraws{}, treasureDraws{}, actorDraws{}, sizeDraws{},
        lootDraws{};
    std::vector<std::pair<int, int>> moves;
    Word randomState;
    Context(const Program &p, Mode m)
        : program(p), mode(m), randomState(m == Mode::seed1871 ? 1871 : 0) {}
    bool integrated() const { return mode <= Mode::gold || mode == Mode::seed1871; }
    void enter(Word script);
    int count(Word script) const;
    int percent(Word script, int index);
    double fraction(Word script);
};
void initialize(chain::Session &s, const Context &ctx);
void exercise(const Program &program, const generator::Program &base, const Pair &pair,
              QuestSlots &host, std::ostream &out);
} // namespace bridge::rooms
