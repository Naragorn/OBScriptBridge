#pragma once
#include "generator_slots.hpp"

namespace bridge::rooms {
// Preserve the Phase 5 prefix, then add one array handle and 26 scalar slots.
inline constexpr auto slots = [] {
    constexpr std::array<Word, 27> extra{1797, 1743, 1744, 1745, 1746, 1778, 1779, 1780, 1781,
                                         1782, 1783, 1784, 1785, 1786, 1787, 1788, 1789, 1790,
                                         1820, 1821, 1822, 1823, 1824, 1825, 1826, 1827, 1905};
    std::array<Word, generator::slots.size() + extra.size()> result{};
    std::size_t next = 0;
    for (auto id : generator::slots)
        result[next++] = id;
    for (auto id : extra)
        result[next++] = id;
    return result;
}();

constexpr bool isArray(Word slot) {
    return slot == 1797 || generator::isArray(slot);
}
} // namespace bridge::rooms
