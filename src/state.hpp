#pragma once
#include "persistence.hpp"
namespace bridge::persistence {

// Holds no references across game calls. Both grids are recovered from the
// current save, then used for as many script calls as the transaction needs.
class Session {
    const Pair &pair;
    QuestArrays &quest;
    Arrays &arrays;
    Roots ids;
    bool modified = false;

  public:
    Session(const Pair &p, QuestArrays &q, Arrays &a, Roots roots)
        : pair(p), quest(q), arrays(a), ids(roots) {}
    Result call(Arguments args) { return run(pair, args, quest); }
    double cell(bool event, int x, int y) const {
        return arrays.get(arrays.row(event ? ids.events : ids.map, x), y);
    }
    void write(bool event, int x, int y, double n) {
        arrays.set(event ? ids.events : ids.map, x, y, n);
        modified = true;
    }
    bool changed() const { return modified; }
};

template <class Store, class F>
void transact(const Pair &pair, QuestSlots &slots, Store &store, bool initialize, F work) {
    auto before = store.read();
    bool create = empty(before);
    require(!create || initialize, "no saved array state");
    Arrays arrays;
    auto ids = create ? Roots{arrays.create(width), arrays.create(width)} : restore(before, arrays);
    QuestArrays quest(pair, slots, arrays);
    Session live(pair, quest, arrays, ids);
    quest.transaction([&] {
        quest.bind(ids.map, ids.events);
        work(live);
    });
    if (create || live.changed()) {
        auto after = capture(arrays, ids);
        if (after != before)
            store.replace(after);
    }
}
} // namespace bridge::persistence
