#pragma once
#include "chain_slots.hpp"

namespace bridge::generator {
// The Phase 4 prefix is followed by six additional array handles, then
// the scalar variables used by the scheduler and its supported callees.
inline constexpr std::array<Word, 63> slots{
    1465, 1673, 1694, 1476, 1477, 1478, 1479, 1480, 1481, 1819, 1735, 1736, 1737, 1674, 1675, 1676,
    1706, 1677, 1678, 58,   1483, 1679, 1680, 1687, 1688, 1695, 1696, 1697, 1698, 1699, 1700, 1701,
    1708, 1709, 1710, 1711, 1714, 1715, 1716, 1721, 1722, 1723, 1724, 1725, 1726, 1731, 1732, 1733,
    1734, 1740, 1741, 1742, 1747, 1748, 1762, 1763, 1793, 1794, 1795, 1796, 1818, 1828, 1739};
constexpr bool isArray(Word slot) {
    switch (slot) {
    case 1465:
    case 1673:
    case 1694:
    case 1476:
    case 1477:
    case 1478:
    case 1479:
    case 1480:
    case 1481:
    case 1674:
    case 1675:
    case 1676:
    case 1706:
    case 1677:
    case 1678:
        return true;
    default:
        return false;
    }
}
} // namespace bridge::generator
