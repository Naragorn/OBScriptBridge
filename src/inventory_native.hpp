#pragma once
#include "model_native.hpp"
#include "native_condition.hpp"
#include <cmath>
#include <limits>

namespace bridge::native {
// GetItemCount can initialize ExtraContainerChanges. The DataLoaded probe
// only queries the five private containers. No player's inventory is touched.
inline int readKeyCount(Lookup lookup, Condition count, Word quest, Word container, Word item) {
    auto prefix = quest & 0xff000000;
    auto first = prefix | 0xf80;
    auto key = prefix | 0xf40;
    require(count && container >= first && container < first + 5 && item >= key && item < key + 4,
            "unexpected inventory query");
    auto *placed = placement(lookup, quest, container, container + 0x10, 0x17).ref;
    auto *base = lookup(item);
    checkForm(base, item, 0x27);
    double value = std::numeric_limits<double>::quiet_NaN();
    require(count(placed, base, nullptr, &value) && std::isfinite(value) && value >= 0 &&
                value <= std::numeric_limits<int>::max() && std::trunc(value) == value,
            "invalid GetItemCount result");
    return static_cast<int>(value);
}
} // namespace bridge::native
