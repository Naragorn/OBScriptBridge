#pragma once
#include "native_remove.hpp"
#include <atomic>

namespace bridge::native {
// The script runner asks one table entry whether a Begin OnActivate block
// runs. 0x14694C8A7-C989 loads the entry by block type, calls it with the
// owning reference in R8 and skips the block when it returns zero. The
// original at 0x146A11D30 tests and clears the reference's activate flag.
// Swapping this data pointer needs no change to the game's code.
class ActivationBlock {
  public:
    using Execute = Removal::Execute;
    using Listener = void (*)(void *) noexcept;

  private:
    static inline Execute original{};
    static inline Listener listener{};
    static inline Word lock{};
    static inline const Word *depth{};

  public:
    // Runs for every scripted reference on every pass. Leave early.
    static bool execute(const void *params, const char *code, void *ref, void *box, void *script,
                        void *locals, double *result, Word *cursor) noexcept {
        const bool ok = original(params, code, ref, box, script, locals, result, cursor);
        if (!ok || *result == 0 || !ref || field<Word>(ref, 0x10) != lock ||
            field<unsigned char>(ref, 8) != 0x31)
            return ok;
        // The original MOO event replaces the attached private block. This
        // stays so after an error, or that block would open the gate.
        *result = 0;
        // TESObjectREFR::Activate counts its own depth (0x1465791E8) around
        // the script run. A flag left pending outside of it can also reach
        // the action list pass, which calls this entry but never runs the
        // block (0x14694C97C). Both look alike here, so drop the flag.
        if (*depth)
            listener(ref);
        return ok;
    }

    static void install(void *entry, const void *params, Execute expected, Word target,
                        Listener handler, const Word *activations) {
        require(!original, "activation listener already installed");
        require(target && handler && activations, "invalid activation listener");
        // OBSE64 GameScript.h CommandInfo and ParamInfo describe the entry.
        require(
            expected && field<Word>(entry, 0x10) == 2 && field<unsigned char>(entry, 0x20) == 1 &&
                field<std::uint16_t>(entry, 0x22) == 1 && named(pointer(entry, 0), "OnActivate") &&
                pointer(entry, 0x28) == params && field<Word>(params, 8) == 6 &&
                field<unsigned char>(params, 12) == 1 && field<Execute>(entry, 0x30) == expected,
            "unexpected OnActivate block");
        lock = target;
        listener = handler;
        depth = activations;
        original = expected;
        auto &slot = *reinterpret_cast<Execute *>(static_cast<char *>(entry) + 0x30);
        std::atomic_ref(slot).store(&execute, std::memory_order_release);
    }

    static void fromGame(std::uintptr_t base, Word target, Listener handler) {
        // Steam 1.512.105. The entry lies in the writable .data section.
        install(reinterpret_cast<void *>(base + 0x08fb9640),
                reinterpret_cast<const void *>(base + 0x08fb90d0),
                reinterpret_cast<Execute>(base + 0x06a11d30), target, handler,
                reinterpret_cast<const Word *>(base + 0x0941ec40));
    }
};

// ExtraAction, type 0x13. TESObjectREFR::Activate (0x146579020) stores the
// activating reference through 0x14661FE8E before it runs the script.
// GetActionRef reads the same field at 0x146616DA5.
inline void *actionRef(const void *ref) {
    require(field<unsigned char>(ref, 0x9a) & 8, "missing activation data");
    void *found = nullptr;
    Word n = 0;
    for (auto *node = pointer(ref, 0x90); node; node = pointer(node, 0x10)) {
        require(++n <= 128, "invalid activation data");
        if (field<unsigned char>(node, 8) == 0x13) {
            require(!found, "duplicate activation data");
            found = node;
        }
    }
    require(found, "missing activation data");
    return pointer(found, 0x20);
}
} // namespace bridge::native
