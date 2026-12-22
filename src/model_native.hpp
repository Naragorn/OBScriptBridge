#pragma once
#include "native_fields.hpp"
#include "quest_native.hpp"
#include "udf.hpp"

namespace bridge::native {
// A transient view of a persistent reference in the private probe cell.
struct Placement {
    void *ref, *base;
};
inline Placement placement(Lookup lookup, Word owner, Word placed, Word expectedBase, Word type) {
    auto prefix = owner & 0xff000000;
    require(lookup && prefix && prefix != 0xff000000 && owner == (prefix | 0xed3) &&
                (placed >> 24) == (owner >> 24) && (expectedBase >> 24) == (owner >> 24),
            "invalid placement owner");
    auto *ref = lookup(placed);
    auto *base = lookup(expectedBase);
    auto *cell = lookup(0x302f4);
    checkForm(ref, placed, 0x31);
    checkForm(base, expectedBase, type);
    checkForm(cell, 0x302f4, 0x30);
    constexpr Word mask = 0x400 | 0x20 | 0x800 | 0x1000 | 0x4000;
    require(field<unsigned char>(ref, 0x131) == prefix >> 24 &&
                (field<Word>(ref, 0xc) & mask) == 0x400 && pointer(ref, 0x80) == cell &&
                pointer(ref, 0x50) == base,
            "wrong placed object binding");
    return {ref, base};
}
// The returned view borrows a verified ACTI's path for one comparison only.
inline udf::Model activatorModel(const void *base) {
    // ACTI ctor 0x14693C116/148 + its RTTI TESModel subobject at +0x60.
    // 0x1467D5DCC/E4 and OBSE64 GameForms.h / GameTypes.h agree on
    // TESModel::nifPath (+8) and the BSStringT length at +8.
    auto data = field<const char *>(base, 0x68);
    auto length = field<std::uint16_t>(base, 0x70);
    auto capacity = field<std::uint16_t>(base, 0x72);
    require(data && length && length <= 255 && length <= capacity, "invalid model string bounds");
    require(data[length] == 0 && !std::memchr(data, 0, length), "invalid model termination");
    return {field<Word>(base, 0x10), {data, length}};
}
// Read-only, synchronous DataLoaded probe on the verified Steam build.
inline udf::Model readModel(Lookup lookup, Word owner, Word placed, Word expectedBase) {
    return activatorModel(placement(lookup, owner, placed, expectedBase, 0x12).base);
}
inline void checkKey(Lookup lookup, Word key) {
    require(lookup && key, "missing key binding");
    checkForm(lookup(key), key, 0x27);
}
} // namespace bridge::native
