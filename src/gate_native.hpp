#pragma once
#include "native_condition.hpp"
#include <cmath>
#include <limits>

namespace bridge::gate {
// Read on the game thread only. Resolve each live form again after load/reset.
class Reader {
    native::Lookup lookup;
    native::Condition getItemCount, getScriptVariable;

    void *form(Word id, Word type) const {
        require(id, "missing gate form ID");
        void *object = lookup(id);
        native::checkForm(object, id, type);
        return object;
    }

    void registered(void *object, Word type) const {
        auto id = native::field<Word>(object, 0x10);
        require(form(id, type) == object, "unregistered gate form");
    }

  public:
    static void *scriptLocals(void *ref) {
        // 0x1468CB16E-1C0 routes ExtraReferencePointer (0x22) to an inventory
        // owner. Our placed ACTIs take 0x146580140 -> 0x146618230 instead.
        // ExtraScript (0x12) layout via 0x1466173AE/458/466/498 and OBSE64
        // GameBSExtraData.h. A missing script otherwise reads as a valid zero.
        auto has = [ref](unsigned type) {
            return native::field<unsigned char>(ref, 0x88 + 0x10 + type / 8) & (1u << (type % 8));
        };
        require(has(0x12) && !has(0x22), "expected a scripted world activator");
        auto *node = native::pointer(ref, 0x88 + 8);
        for (int i = 0; node && i < 128; ++i, node = native::pointer(node, 0x10))
            if (native::field<unsigned char>(node, 8) == 0x12)
                return native::pointer(node, 0x20);
        throw Error("missing activator extra script");
    }

  private:
    void *item(void *ref, Word slot) const {
        auto *locals = scriptLocals(ref);
        auto *script = native::pointer(locals, 0);
        registered(script, 0x0d);
        const Word highest = native::field<Word>(script, 0x3c);
        require(slot && slot <= highest && highest <= 0xffff, "invalid activator slot");
        // ScriptLocals is shared with the quest getter (0x14662F68F-6DB).
        // IDs may be sparse. Read only the bounded live list, never the template.
        void *match = nullptr;
        auto *node = native::pointer(locals, 0x18);
        for (Word n = 0; node; ++n, node = native::pointer(node, 8)) {
            require(n < highest, "invalid activator locals");
            auto *entry = native::pointer(node, 0);
            if (native::field<Word>(entry, 0) != slot)
                continue;
            require(!match && native::field<unsigned char>(entry, 0x10) == 1,
                    "ambiguous or noninteger activator slot");
            match = entry;
        }
        require(match, "missing activator slot");
        return match;
    }

    static int checked(double value, int minimum) {
        // The interaction probe uses small counts and integer state flags only.
        require(std::isfinite(value) && value >= minimum && value <= 32767 &&
                    value == std::trunc(value),
                "invalid gate condition value");
        return static_cast<int>(value);
    }

  public:
    Reader(native::Lookup find, native::Condition count, native::Condition variable)
        : lookup(find), getItemCount(count), getScriptVariable(variable) {
        static_assert(sizeof(void *) == 8 && sizeof(double) == 8);
        require(find && count && variable, "missing gate callbacks");
    }

    static Reader fromGame(std::uintptr_t base) {
        require(base, "missing gate executable");
        const auto count = native::itemCountForBuild(base);
        const auto variable =
            native::resolveCondition(base, 0x1035, "GetScriptVariable", 2, 0x068cb120);
        return Reader(native::lookupForBuild(base), count, variable);
    }

    int count(Word keyBase) const {
        // GetItemCount's script wrapper at 0x146A0CE05-18 calls the condition
        // with the inventory owner in RCX and the base inventory form in RDX.
        auto *player = form(0x14, 0x32);
        auto *key = form(keyBase, 0x27);
        double result = std::numeric_limits<double>::quiet_NaN();
        require(getItemCount(player, key, nullptr, &result), "GetItemCount failed");
        return checked(result, 0);
    }

    // The live local itself. No load may happen while the caller holds it.
    void *live(Word activatorId, Word slot) const {
        auto *ref = form(activatorId, 0x31);
        registered(native::pointer(ref, 0x50), 0x12);
        return item(ref, slot);
    }

    int variable(Word activatorId, Word slot) const {
        const auto expected = native::field<double>(live(activatorId, slot), 8);
        auto *ref = form(activatorId, 0x31);
        auto *argument = reinterpret_cast<void *>(static_cast<std::uintptr_t>(slot));
        double result = std::numeric_limits<double>::quiet_NaN();
        require(getScriptVariable(nullptr, ref, argument, &result) && result == expected,
                "GetScriptVariable failed or disagreed with live slot");
        return checked(result, -32768);
    }
};
} // namespace bridge::gate
