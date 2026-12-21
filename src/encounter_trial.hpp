#pragma once
#include "encounter_native.hpp"
#include <iomanip>
#include <locale>
#include <sstream>
#include <string_view>

namespace bridge::encounter {
struct Roster {
    Word seed, count, boss, grunt;
};

inline Roster roster(Word seed) {
    if (seed == 1871)
        return {seed, 7, 5, 0x1e5ea};
    require(seed == 66468, "unsupported actor seed");
    return {seed, 4, 1, 0x1e5f4};
}

// Each digest pins the entire fixture, including the two creature overrides,
// roster, item grants, complete script bodies, markers and lock references.
inline Roster fixture(std::string_view digest, Word seed) {
    Word expected = 0;
    if (digest == "dddd77b5920b9a45624339a7cd0bf58000ba168caf77cdd57a86c7d381ba5ed0")
        expected = 1871;
    if (digest == "5287da9f7ff6273d8003baf36298f81414ef327805c1c73405e9e14d058e005a")
        expected = 66468;
    if (!expected)
        return {};
    require(seed == expected, "encounter seed does not match the staged ESP");
    return roster(seed);
}

template <class Actors, class Gates>
std::string snapshot(const Actors &actors, const Gates &gates, Word quest, Roster group) {
    const Word prefix = quest & 0xff000000u;
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << std::setprecision(std::numeric_limits<float>::max_digits10);
    out << " " << actors.count(0x14, 0x98496) << " " << gates.variable(prefix | 0xf33, 8);
    for (Word i = 0; i < group.count; ++i) {
        auto id = (prefix | 0xf60) + i;
        try {
            const auto v = actors.read(id, i == group.boss ? 0x1e5ec : group.grunt, prefix | 0xf40);
            out << " " << v.disabled << " " << v.dead << " " << v.count << " "
                << actors.count(id, prefix | 0xf41) << " " << actors.count(id, 0x98496) << " "
                << v.paired << " " << v.has3D << " " << v.inCombat << " " << v.x << " " << v.y
                << " " << v.z;
        } catch (const Error &error) {
            throw Error("actor " + std::to_string(id) + " " + error.what());
        }
    }
    return out.str();
}
} // namespace bridge::encounter
