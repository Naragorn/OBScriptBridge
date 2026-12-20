#pragma once
#include "arrays.hpp"

namespace bridge {
struct Case {
    Arguments args;
    Word side, occupied, events;
};
// These masks are only an input transport for the Phase 1 regression set.
// Once populated, only the quest resolves the arrays for script execution.
inline void applyCase(Arrays &arrays, Word a, Word b, const Case &c) {
    require(c.side >= 1 && c.side <= 5 && arrays.size(a) == c.side && arrays.size(b) == c.side,
            "invalid side");
    require(((c.occupied | c.events) >> (c.side * c.side)) == 0, "invalid masks");
    for (Word i = 0; i < c.side * c.side; ++i) {
        arrays.set(a, i / c.side, i % c.side, (c.occupied >> i) & 1);
        arrays.set(b, i / c.side, i % c.side, (c.events >> i) & 1);
    }
}
} // namespace bridge
