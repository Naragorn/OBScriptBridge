#pragma once
#include "native_fields.hpp"
#include "quest_native.hpp"
#include "world_plan.hpp"
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>

namespace bridge::encounter {
// Only the private ACRE transforms change. Scripted activation is separate,
// and every stock CREA record stays read-only. Use on the game thread only.
class Placement {
    // TESObjectREFR +0x60 yaw followed by position (world_native.hpp).
    using Pose = std::array<float, 4>;
    static_assert(sizeof(void *) == 8 && sizeof(Pose) == 16);
    struct Slot {
        Word base;
        Pose target;
        Pose parked{};
        void *ref{};
        void store(const Pose &value) const noexcept {
            std::memcpy(static_cast<char *>(ref) + 0x60, value.data(), sizeof(value));
        }
    };
    enum class Step { Preflight, Recheck, Readback };
    native::Lookup lookup;
    Word prefix;
    std::ostream &log;
    std::array<Slot, 7> slots{};
    Word count = 0;
    bool changed = false;

    void *form(Word id, Word type) const {
        auto *record = lookup(id);
        native::checkForm(record, id, type);
        return record;
    }

    void *reference(Word id, Word base, void *cell) const {
        using native::field;
        using native::pointer;
        // OBSE64 GameForms.h: Creature (0x24), ACRE (0x33).
        auto *model = form(base, 0x24);
        auto *ref = form(id, 0x33);
        constexpr Word mask = 0x400 | 0x20 | 0x800 | 0x1000 | 0x4000;
        require(field<unsigned char>(ref, 0x131) == prefix >> 24, "wrong encounter owner");
        require((field<Word>(ref, 0xc) & mask) == 0xc00, "expected persistent disabled creature");
        require(pointer(ref, 0x50) == model && pointer(ref, 0x80) == cell,
                "wrong creature base or cell");
        require(field<float>(ref, 0x70) == 1, "wrong creature scale");
        require(field<float>(ref, 0x58) == 0 && field<float>(ref, 0x5c) == 0,
                "unexpected creature tilt");
        require(!field<unsigned char>(ref, 0x40) && !pointer(ref, 0x48) && !pointer(ref, 0x78),
                "creature already loaded");
        return ref;
    }

    void check(Step step) {
        using native::field;
        auto *cell = form(0x302f4, 0x30);
        std::ostringstream result;
        result.imbue(std::locale::classic());
        result << std::setprecision(std::numeric_limits<float>::max_digits10);
        for (Word i = 0; i < count; ++i) {
            const Word id = (prefix | 0xf60) + i;
            auto &slot = slots[i];
            try {
                auto *ref = reference(id, slot.base, cell);
                const auto value = field<Pose>(ref, 0x60);
                const Pose parked{0, 1024.f * i, -8192, -8192};
                require(value == (step == Step::Readback ? slot.target : parked),
                        "wrong creature transform");
                if (step == Step::Preflight) {
                    slot.parked = value;
                    slot.ref = ref;
                } else
                    require(ref == slot.ref, "changed creature binding");
                if (step == Step::Readback)
                    result << "actor " << id << " " << field<Word>(native::pointer(ref, 0x50), 0x10)
                           << " " << value[1] << " " << value[2] << " " << value[3] << " "
                           << value[0] << "\n";
            } catch (const Error &e) {
                log << "reject form=" << id << " " << e.what() << "\n";
                throw;
            }
        }
        if (step == Step::Readback) {
            log << result.str();
            require(log.good(), "creature report failed");
        }
    }

  public:
    Placement(native::Lookup fn, Word quest, std::span<const world::Tile> cells, std::ostream &out,
              Word bossIndex, Word bossBase, Word gruntBase, Word expectedCount)
        : lookup(fn), prefix(quest & 0xff000000u), log(out) {
        require(fn && prefix && prefix != 0xff000000u && quest == (prefix | 0xed3),
                "invalid encounter owner");
        require(bossBase == 0x1e5ec && bossIndex < expectedCount, "invalid encounter boss");
        require((expectedCount == 7 && gruntBase == 0x1e5ea) ||
                    (expectedCount == 4 && gruntBase == 0x1e5f4),
                "unsupported encounter roster");
        // Validates x-major, y-minor order before numbering the actor events.
        auto anchor = world::detail::anchor(cells);
        for (auto tile : cells) {
            if (tile.event != 40)
                continue;
            require((tile.terrain & 2048) && count < expectedCount, "unexpected creature event");
            const float x = 1024.f + 512.f * (tile.x - anchor.x);
            const float y = 1024.f + 512.f * (tile.y - anchor.y);
            slots[count] = {count == bossIndex ? bossBase : gruntBase, {0, x, y, 2100}};
            ++count;
        }
        require(count == expectedCount, "missing creature events");
        check(Step::Preflight);
    }
    Placement(const Placement &) = delete;
    Placement &operator=(const Placement &) = delete;

    void commit() {
        require(!changed, "encounter already placed");
        check(Step::Recheck);
        for (Word i = 0; i < count; ++i)
            slots[i].store(slots[i].target);
        changed = true;
        try {
            check(Step::Readback);
        } catch (...) {
            rollback();
            throw;
        }
    }

    void rollback() noexcept {
        if (changed)
            for (Word i = 0; i < count; ++i)
                slots[i].store(slots[i].parked);
        changed = false;
    }
};

inline Placement placement(native::Lookup lookup, Word quest, std::span<const world::Tile> cells,
                           std::ostream &log, Word bossIndex, Word bossBase, Word gruntBase,
                           Word expectedCount) {
    return Placement(lookup, quest, cells, log, bossIndex, bossBase, gruntBase, expectedCount);
}
} // namespace bridge::encounter
