#pragma once
#include "native_fields.hpp"
#include "quest_native.hpp"
#include <cmath>
#include <limits>

namespace bridge::encounter {
struct State {
    bool disabled, dead;
    int count;
    bool paired, has3D;
    float x, y, z;
    bool inCombat;
};

// Synchronous reads on the game thread. Never cache an actor across a load or reset.
class Reader {
    native::Lookup lookup;
    native::Condition getDisabled, getDead, getItemCount, isInCombat;

    static native::Condition resolve(std::uintptr_t base, Word opcode, const char *name,
                                     Word params, Word rva) {
        // The pinned Steam command table and OBSE64 GameScript.h (CommandInfo).
        const auto address = base + 0x08fba4a0 + (opcode - 0x1000) * 0x50;
        const auto *entry = reinterpret_cast<const void *>(address);
        const auto fn = native::field<native::Condition>(entry, 0x40);
        require(native::field<Word>(entry, 0x10) == opcode &&
                    native::field<std::uint16_t>(entry, 0x22) == params &&
                    native::named(native::pointer(entry, 0), name) &&
                    reinterpret_cast<std::uintptr_t>(fn) == base + rva,
                "unexpected encounter condition");
        return fn;
    }

    // Both form tables (0x147B8B358 / 0x147D6B160) agree with OBSE64 GameForms.h.
    void *form(Word id, Word type) const {
        require(id, "missing encounter form ID");
        auto *record = lookup(id);
        native::checkForm(record, id, type);
        return record;
    }

    void *creature(Word id, Word expectedBase) const {
        const Word index = id >> 24;
        require(index && index < 255, "expected private encounter actor");
        auto *actor = form(id, 0x33);
        require(native::field<unsigned char>(actor, 0x131) == index, "wrong actor owner");
        // Persistent and neither deleted, ignored nor temporary. Initial disable is valid.
        constexpr Word flags = 0x400 | 0x20 | 0x1000 | 0x4000;
        require((native::field<Word>(actor, 0xc) & flags) == 0x400, "invalid actor flags");
        require(native::pointer(actor, 0x80) == form(0x302f4, 0x30), "wrong actor cell");
        auto *base = native::pointer(actor, 0x50);
        if (!expectedBase)
            expectedBase = native::field<Word>(base, 0x10);
        require(base == form(expectedBase, 0x24), "wrong creature base");
        return actor;
    }

    static bool flag(native::Condition fn, void *actor) {
        double result = std::numeric_limits<double>::quiet_NaN();
        require(fn(actor, nullptr, nullptr, &result) && (result == 0 || result == 1),
                "invalid encounter condition result");
        return result == 1;
    }

    int inventory(void *actor, Word itemId, bool keyOnly) const {
        // GetItemCount uses the container owner and inventory base. Its helper
        // 0x14663D620 can initialize ExtraContainerChanges on the first query.
        require(itemId, "missing inventory base");
        auto *item = lookup(itemId);
        const auto type = native::field<unsigned char>(item, 8);
        require(type == 0x27 || (!keyOnly && type == 0x28), "unexpected encounter item");
        native::checkForm(item, itemId, type);
        double result = std::numeric_limits<double>::quiet_NaN();
        require(getItemCount(actor, item, nullptr, &result) && std::isfinite(result) &&
                    result >= 0 && result <= 32767 && std::trunc(result) == result,
                "invalid inventory count");
        return static_cast<int>(result);
    }

  public:
    Reader(native::Lookup find, native::Condition disabled, native::Condition dead,
           native::Condition items, native::Condition combat)
        : lookup(find), getDisabled(disabled), getDead(dead), getItemCount(items),
          isInCombat(combat) {
        static_assert(sizeof(void *) == 8 && sizeof(float) == 4 && sizeof(double) == 8);
        require(find && disabled && dead && items && combat, "missing encounter callbacks");
    }

    static Reader fromGame(std::uintptr_t base) {
        require(base, "missing encounter executable");
        // Wrappers at 0x146A0BA10, 0x146A0B850, 0x146A0CE05 and 0x146A0E7B0
        // pass the reference as the first argument and the result as the fourth.
        return {reinterpret_cast<native::Lookup>(base + 0x066114b0),
                resolve(base, 0x1023, "GetDisabled", 0, 0x068c8760),
                resolve(base, 0x102e, "GetDead", 0, 0x068c8450),
                resolve(base, 0x102f, "GetItemCount", 1, 0x068ca1d0),
                resolve(base, 0x1121, "IsInCombat", 0, 0x068cc7e0)};
    }

    int count(Word actorId, Word itemId) const {
        auto *owner = actorId == 0x14 ? form(actorId, 0x32) : creature(actorId, 0);
        return inventory(owner, itemId, false);
    }

    State read(Word actorId, Word baseId, Word keyId) const {
        require(baseId, "missing expected creature base");
        auto *actor = creature(actorId, baseId);
        auto coordinate = [actor](std::size_t offset) {
            const auto v = native::field<float>(actor, offset);
            require(std::isfinite(v), "invalid creature coordinate");
            return v;
        };
        // GetDisabled covers pending disables as well as record bit 11.
        const bool paired =
            native::field<unsigned char>(actor, 0x40) && native::pointer(actor, 0x48);
        return {flag(getDisabled, actor),
                flag(getDead, actor),
                inventory(actor, keyId, true),
                paired,
                native::pointer(actor, 0x78) != nullptr,
                coordinate(0x64),
                coordinate(0x68),
                coordinate(0x6c),
                flag(isInCombat, actor)};
    }
};
} // namespace bridge::encounter
