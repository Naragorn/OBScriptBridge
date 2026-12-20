#pragma once
#include "vm.hpp"

namespace bridge::chain {
// Three grids, six vectors, the configured chance and three event codes.
// The sparse local IDs and order match the checked private quest fixture.
inline constexpr std::array<Word, 13> slots{1465, 1673, 1694, 1476, 1477, 1478, 1479,
                                            1480, 1481, 1819, 1735, 1736, 1737};
} // namespace bridge::chain
