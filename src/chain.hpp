#pragma once
#include "arrays.hpp"
#include "chain_slots.hpp"
#include <exception>
#include <initializer_list>
#include <ostream>
#include <string_view>

namespace bridge::generator {
struct Runtime;
}
namespace bridge::chain {
struct Program {
    Function init, tunnel, events, alcove;
};
Program decode(Bytes chain, Bytes tunnel, Bytes events, const Pair &pair);

struct Trace {
    int constructs{}, resizes{}, draws{}, direction{}, writes{};
    Result sides{};
    int result{};
};
struct Snapshot {
    std::array<Word, 99> ids{};
    Word cells{}, digest = 2166136261u;
    bool operator==(const Snapshot &) const = default;
};

struct Session {
    const Pair &pair;
    QuestSlots &host;
    Arrays arrays;
    QuestArrays quest;
    generator::Runtime *runtime;
    Session(const Pair &p, QuestSlots &h, generator::Runtime *r = nullptr)
        : pair(p), host(h), quest(p, h, arrays), runtime(r) {}
    Word root(Word slot) const;
    double cell(Word slot, int x, int y) const { return arrays.get(arrays.row(root(slot), x), y); }
    Snapshot inspect(bool requireZero) const;
    Trace execute(const Function &, std::initializer_list<int> args = {},
                  std::initializer_list<int> rolls = {});
};

// The fixture must start unused. Restore every slot, even if a script or an
// individual readback fails. The registry must stay alive until restoration.
template <class F> void transaction(QuestSlots &host, F work, std::span<const Word> ids = slots) {
    for (auto id : ids)
        require(host.read(id) == 0, "chain quest already in use");
    std::exception_ptr failure;
    try {
        work();
    } catch (...) {
        failure = std::current_exception();
    }
    for (auto id : ids) {
        try {
            host.write(id, 0);
            require(host.read(id) == 0, "chain slot not restored");
        } catch (...) {
            if (!failure)
                failure = std::current_exception();
        }
    }
    if (failure)
        std::rethrow_exception(failure);
}
struct Case {
    std::string_view path;
    int x, y, roll, secret;
};
struct Observation {
    Trace setup, action;
    Word cells, digest;
    int normal, secret, marker, chance, center;
};
Observation walk(const Program &, const Pair &, QuestSlots &, const Case &);
std::ostream &operator<<(std::ostream &, const Observation &);
void exercise(const Program &, const Pair &, QuestSlots &, std::ostream &);
} // namespace bridge::chain
