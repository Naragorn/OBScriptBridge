#pragma once
#include "native_fields.hpp"
#include "quest_native.hpp"

namespace bridge::native {
inline Condition resolveCondition(std::uintptr_t base, Word opcode, const char *name, Word params,
                                  Word rva) {
    // The pinned Steam command table and OBSE64 GameScript.h (CommandInfo).
    require(base && opcode >= 0x1000, "missing native command table");
    const auto address = base + 0x08fba4a0 + (opcode - 0x1000) * 0x50;
    const auto *entry = reinterpret_cast<const void *>(address);
    const auto fn = native::field<native::Condition>(entry, 0x40);
    require(native::field<Word>(entry, 0x10) == opcode &&
                native::field<std::uint16_t>(entry, 0x22) == params &&
                native::named(native::pointer(entry, 0), name) &&
                reinterpret_cast<std::uintptr_t>(fn) == base + rva,
            "unexpected native condition");
    return fn;
}

// The script wrapper at 0x146A0CE05 calls this table entry with
// the inventory owner in RCX and the inventory base form in RDX.
inline Condition itemCountForBuild(std::uintptr_t base) {
    return resolveCondition(base, 0x102f, "GetItemCount", 1, 0x068ca1d0);
}
} // namespace bridge::native
