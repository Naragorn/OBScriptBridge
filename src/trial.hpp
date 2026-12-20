#pragma once
#include "state.hpp"
#include <ostream>
#include <string_view>

namespace bridge::persistence {
enum class Action { query, writeA, writeB };
inline Action trialAction(std::string_view command) {
    if (command == "edit-a")
        return Action::writeA;
    if (command == "edit-b")
        return Action::writeB;
    require(command == "query", "unknown trial action");
    return Action::query;
}
struct Observation {
    double terrain{}, event{};
    int tile{}, other{}, first{}, firstCalls{}, second{}, secondCalls{};
    bool operator==(const Observation &) const = default;
};
inline std::ostream &operator<<(std::ostream &out, const Observation &o) {
    return out << o.terrain << " " << o.event << " " << o.tile << " " << o.other << " " << o.first
               << " " << o.firstCalls << " " << o.second << " " << o.secondCalls;
}
template <class Store>
Observation trial(const Pair &pair, QuestSlots &slots, Store &store, Action action) {
    Observation result{};
    transact(pair, slots, store, action != Action::query, [&](Session &s) {
        if (action != Action::query) {
            s.write(false, 28, 29, action == Action::writeA ? 7.5 : 0.);
            s.write(true, 29, 29, action == Action::writeB ? -2.25 : 0.);
        }
        auto first = s.call({29, 29, 1});
        auto second = s.call({29, 28, 2});
        result = {s.cell(false, 28, 29),
                  s.cell(true, 29, 29),
                  s.call({28, 29, 0}).value,
                  s.call({29, 29, 0}).value,
                  first.value,
                  first.count,
                  second.value,
                  second.count};
    });
    require(slots.read(1465) == 0 && slots.read(1694) == 0, "transient IDs remained bound");
    return result;
}
} // namespace bridge::persistence
