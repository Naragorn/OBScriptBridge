#pragma once
#include "native_fields.hpp"
#include "quest_native.hpp"
#include <string_view>

namespace bridge::native {
// Borrows the live KEYM name only for the current synchronous HUD message.
inline std::string_view keyName(Lookup lookup, Word quest, Word key) {
    auto prefix = quest & 0xff000000;
    require(lookup && prefix && prefix != 0xff000000 && quest == (prefix | 0xed3) &&
                key >= (prefix | 0xf40) && key <= (prefix | 0xf42),
            "invalid private key name binding");
    auto *owner = lookup(quest);
    checkForm(owner, quest, 0x3b);
    auto *item = lookup(key);
    checkForm(item, key, 0x27);
    require(!((field<Word>(owner, 0xc) | field<Word>(item, 0xc)) & 0x20),
            "deleted key name binding");
    // Steam 0x14693E35D/364 and RTTI 0x14874AF98 put TESFullName at KEYM +0x48.
    // 0x14692E1E1 and OBSE64 GameForms.h put the BSStringT at TESFullName +8.
    // 0x146562F5A/F43 and GameTypes.h agree on its length (+8) and capacity (+0xA).
    auto data = field<const char *>(item, 0x50);
    auto length = field<std::uint16_t>(item, 0x58);
    auto capacity = field<std::uint16_t>(item, 0x5a);
    require(data && length && length <= 255 && length <= capacity, "invalid key name bounds");
    require(data[length] == 0 && !std::memchr(data, 0, length), "invalid key name termination");
    return {data, length};
}
} // namespace bridge::native
