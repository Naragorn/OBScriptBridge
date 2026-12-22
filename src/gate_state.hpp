#pragma once
#include "vm.hpp"
#include <sstream>

namespace bridge::gate {
template <class Reader>
std::string snapshot(const Reader &reader, Word quest, int material, Word keys = 3) {
    require(material == 43 || material == 44, "unsupported gate event");
    Word prefix = quest & 0xff000000u;
    std::ostringstream result;
    result << " " << reader.count(prefix | 0xf40) << " " << reader.count(prefix | 0xf41);
    auto append = [&](Word id, Word slot) {
        try {
            result << " " << reader.variable(prefix | id, slot);
        } catch (const Error &error) {
            throw Error("object " + std::to_string(id) + " slot " + std::to_string(slot) + " " +
                        error.what());
        }
    };
    for (auto slot : {1, 2, 3})
        append(material == 44 ? 0xf32 : 0xf39, slot);
    append(0xf31, 2);
    append(0xf33, 10);
    append(0xf34, 2);
    append(0xf35, 3);
    for (auto slot : {6, 7, 5})
        append(0xf33, slot);
    append(0xf3a, 1);
    append(0xf3b, 1);
    if (keys == 4)
        result << " " << reader.count(prefix | 0xf42) << " " << reader.count(prefix | 0xf43);
    return result.str();
}
} // namespace bridge::gate
