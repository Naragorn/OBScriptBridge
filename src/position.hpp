#pragma once
#include "native_fields.hpp"
#include "quest_native.hpp"
#include <cmath>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>

namespace bridge::native {
// Read TES coordinates in X, Y, Z order followed by Z rotation in radians.
// In the pinned Steam build 0x1465D1CC2-0x1465D1CCA registers player 0x14 and
// 0x1468079A5 sets ACHR. GetInSameCell calls 0x1414FD0F0 (+0x80).
// GetPos uses 0x14657F090 (+0x64), GetAngle reads Z at 0x1468C776E.
// OBSE64 GameObjects.h and CommonLibOB64 TESObjectREFR.h agree on the fields.
inline std::string positionStep(Lookup lookup, Word step, std::uint64_t tick) {
    static_assert(sizeof(void *) == 8 && sizeof(float) == 4);
    require(lookup, "missing position lookup");
    constexpr Word playerId = 0x14;
    auto *player = lookup(playerId);
    checkForm(player, playerId, 0x32);
    auto *cell = pointer(player, 0x80);
    auto cellId = field<Word>(cell, 0x10);
    checkForm(cell, cellId, 0x30);
    require(cellId && lookup(cellId) == cell, "unregistered player cell");

    std::ostringstream result;
    result.imbue(std::locale::classic());
    result << step << " position " << tick << " " << playerId << " " << cellId
           << std::setprecision(std::numeric_limits<float>::max_digits10);
    for (auto offset : {0x64, 0x68, 0x6c, 0x60}) {
        float value = field<float>(player, offset);
        require(std::isfinite(value), "invalid player position");
        result << " " << value;
    }
    return result.str();
}
} // namespace bridge::native
