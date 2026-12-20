#pragma once
#include "arrays.hpp"
#include <ostream>

namespace bridge {
struct LiveChecks {
    const Pair &pair;
    QuestSlots &slots;
    QuestArrays &quest;
    Arrays &arrays;
    std::ostream &out;

    void probe(const char *label, Word a, Word b, Arguments args) {
        quest.bind(a, b);
        quest.reads = {};
        auto result = run(pair, args, quest);
        out << label << " " << current(pair.map) << " " << current(pair.events) << " " << args.x
            << " " << args.y << " " << args.direction << " " << result.value << " " << result.count
            << " " << quest.reads.map << " " << quest.reads.events << "\n";
    }
    Word current(Word slot) const {
        auto n = slots.read(slot);
        require(n >= 0 && n <= 0xffffffffu && static_cast<Word>(n) == n, "unreadable quest handle");
        return static_cast<Word>(n);
    }
    void reject(Word a, Word b) {
        quest.bind(a, b);
        try {
            run(pair, {29, 29, 0}, quest);
        } catch (const InvalidHandle &) {
            out << "reject " << current(pair.map) << " " << current(pair.events) << "\n";
            return;
        }
        throw Error("accepted invalid quest array ID");
    }
    void change(Word id, int x, int y, double n) {
        arrays.set(id, x, y, n);
        require(arrays.get(arrays.row(id, x), y) == n, "lost numeric cell");
    }
    void execute() {
        auto a = arrays.create(30);
        auto b = arrays.create(30);
        auto c = arrays.create(30);
        auto small = arrays.create(1);
        out << "arrays " << a << " " << b << " " << c << " " << small << "\n";
        probe("clear", a, b, {28, 29, 0});
        change(a, 28, 29, 7.5);
        probe("terrain", a, b, {28, 29, 0});
        probe("replace", c, b, {28, 29, 0});
        change(b, 29, 29, -2.25);
        probe("event", a, b, {29, 29, 0});
        probe("replaceEvent", a, c, {29, 29, 0});
        probe("smaller", small, b, {29, 29, 0});
        probe("first", a, b, {29, 29, 1});
        probe("both", c, b, {29, 29, 1});
        probe("second", a, b, {29, 28, 2});
        probe("both2", a, c, {29, 28, 2});
        change(a, 28, 29, 0);
        change(b, 29, 29, 0);
        probe("cleared", a, b, {29, 28, 2});
        probe("recheck", a, b, {28, 29, 0});
        reject(0, b);
        reject(a, 0xffffffffu);
    }
};
} // namespace bridge
