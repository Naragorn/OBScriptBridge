#pragma once
#include "gate_plan.hpp"
#include "native_fields.hpp"
#include "quest_native.hpp"
#include <cmath>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>

namespace bridge::gate {
namespace detail {
using Transform = std::array<float, 4>; // yaw, x, y, z at REFR +0x60 (world_native.hpp)
static_assert(sizeof(void *) == 8 && sizeof(Transform) == 16);
inline bool matchesLive(const Transform &pose, const Transform &target) {
    constexpr float turn = 2 * std::numbers::pi_v<float>;
    return std::abs(std::remainder(pose[0] - target[0], turn)) <= 1.e-5f &&
           std::equal(pose.begin() + 1, pose.end(), target.begin() + 1,
                      [](float a, float b) { return std::abs(a - b) <= 0.01f; });
}
struct Slot {
    Word base;
    float scale;
    Transform target;
    Transform original{};
    void *record{};
    void store(const Transform &pose) const noexcept {
        std::memcpy(static_cast<char *>(record) + 0x60, pose.data(), sizeof(pose));
    }
};

inline std::array<Slot, 13> bank(std::span<const world::Tile> cells) {
    auto key = std::find_if(cells.begin(), cells.end(),
                            [](auto t) { return t.event == 43 || t.event == 44; });
    require(key != cells.end(), "missing keyhole");
    const auto poses = plan(cells, key->event);
    constexpr float pi = std::numbers::pi_v<float>;
    auto pose = [&](std::size_t n) {
        auto p = poses[n];
        require(p.pitch == 0 && p.roll == 0, "unsupported gate tilt");
        return Transform{p.yaw, p.x, p.y, p.z};
    };
    return {{
        {0x1e7a5, .86f, pose(0)},
        {0x228b7, 1, key->event == 44 ? pose(1) : Transform{0, 1024, -8192, -8192}},
        {0x4bc6e, 1, pose(2)},
        {0x1e7a5, .86f, pose(3)},
        {0x52022, .86f, pose(4)},
        {0x34, 1, pose(5)},
        {0x34, 1, pose(6)},
        {0x34, 1, pose(7)},
        {0x228b7, 1, key->event == 43 ? pose(1) : Transform{0, 8192, -8192, -8192}},
        {0x228b7, 1, {3 * pi / 2, 1024, 512, 2160}},
        {0x228b7, 1, {3 * pi / 2, 1536, 512, 2160}},
        {0x34, 1, {pi, 1024, 610, 2096}},
        {0x34, 1, {pi, 1536, 610, 2096}},
    }};
}
} // namespace detail

// Synchronous on the game thread. The caller rolls back before leaving the
// build if the independent architecture bank fails to publish.
class Placement {
    enum class Step { Preflight, Recheck, Readback, Inspect };
    native::Lookup lookup;
    Word prefix;
    std::ostream &log;
    std::array<detail::Slot, 13> slots;
    bool changed = false;

    Placement(native::Lookup fn, Word quest, std::span<const world::Tile> cells, std::ostream &out)
        : lookup(fn), prefix(quest & 0xff000000u), log(out), slots(detail::bank(cells)) {
        require(fn && prefix && prefix != 0xff000000u && quest == (prefix | 0xed3),
                "invalid gate owner");
    }

    void *form(Word id, Word type) const {
        auto *record = lookup(id);
        native::checkForm(record, id, type);
        return record;
    }

    void *reference(Word id, const detail::Slot &slot, void *cell, Step step) const {
        using native::field;
        using native::pointer;
        auto *model = form(slot.base, slot.base == 0x34 ? 0x1c : 0x12);
        auto *ref = form(id, 0x31);
        constexpr Word mask = 0x400 | 0x20 | 0x800 | 0x1000 | 0x4000;
        require(field<unsigned char>(ref, 0x131) == prefix >> 24, "wrong gate owner");
        require((field<Word>(ref, 0xc) & mask) == 0x400, "wrong gate flags");
        require(pointer(ref, 0x50) == model && pointer(ref, 0x80) == cell,
                "wrong gate base or cell");
        require(field<float>(ref, 0x70) == slot.scale, "wrong gate scale");
        require(field<float>(ref, 0x58) == 0 && field<float>(ref, 0x5c) == 0,
                "unexpected gate tilt");
        if (step != Step::Inspect) {
            require(!field<unsigned char>(ref, 0x40) && !pointer(ref, 0x48) && !pointer(ref, 0x78),
                    "already loaded gate");
            if (step != Step::Preflight)
                require(ref == slot.record, "changed gate binding");
        }
        return ref;
    }

    void check(Step step) {
        using native::field;
        auto *cell = form(0x302f4, 0x30);
        std::ostringstream result;
        result.imbue(std::locale::classic());
        result << std::setprecision(std::numeric_limits<float>::max_digits10);
        std::size_t paired = 0;
        Word id = prefix | 0xf31;
        for (std::size_t i = 0; i < slots.size(); ++i, ++id) {
            auto &slot = slots[i];
            try {
                auto *ref = reference(id, slot, cell, step);
                auto value = field<detail::Transform>(ref, 0x60);
                const detail::Transform parked{0, 1024.f * i, -8192, -8192};
                bool initial = step == Step::Preflight || step == Step::Recheck;
                if (step == Step::Inspect) {
                    if (!detail::matchesLive(value, slot.target)) {
                        log << std::setprecision(9) << "pose";
                        for (auto v : value)
                            log << " " << v;
                        log << "\n";
                        throw Error("wrong gate transform");
                    }
                } else {
                    require(value == (initial ? parked : slot.target), "wrong gate transform");
                }
                if (step == Step::Preflight) {
                    slot.original = value;
                    slot.record = ref;
                }
                if (step == Step::Readback || step == Step::Inspect)
                    result << (step == Step::Readback ? "object " : "live ") << id << " "
                           << field<Word>(native::pointer(ref, 0x50), 0x10) << " " << value[1]
                           << " " << value[2] << " " << value[3] << " " << value[0] << "\n";
                if (slot.base != 0x34 && field<unsigned char>(ref, 0x40))
                    ++paired;
            } catch (const Error &e) {
                log << "reject form=" << id << " " << e.what() << "\n";
                throw;
            }
        }
        if (step == Step::Inspect)
            result << "checked " << slots.size() << " " << paired << "\n";
        if (step == Step::Readback || step == Step::Inspect) {
            log << result.str();
            require(log.good(), "gate report failed");
        }
    }

    friend Placement placement(native::Lookup, Word, std::span<const world::Tile>, std::ostream &);
    friend void inspect(native::Lookup, Word, std::span<const world::Tile>, std::ostream &);
    struct Preflight {};
    Placement(native::Lookup fn, Word quest, std::span<const world::Tile> cells, std::ostream &out,
              Preflight)
        : Placement(fn, quest, cells, out) {
        check(Step::Preflight);
    }

  public:
    Placement(const Placement &) = delete;
    Placement &operator=(const Placement &) = delete;

    void commit() {
        require(!changed, "gates already placed");
        check(Step::Recheck);
        for (const auto &slot : slots)
            if (slot.target != slot.original)
                slot.store(slot.target);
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
            for (const auto &slot : slots)
                if (slot.target != slot.original)
                    slot.store(slot.original);
        changed = false;
    }
};

inline Placement placement(native::Lookup lookup, Word questId, std::span<const world::Tile> cells,
                           std::ostream &diagnostics) {
    return Placement(lookup, questId, cells, diagnostics, Placement::Preflight{});
}
inline void inspect(native::Lookup lookup, Word questId, std::span<const world::Tile> cells,
                    std::ostream &diagnostics) {
    Placement(lookup, questId, cells, diagnostics).check(Placement::Step::Inspect);
}
} // namespace bridge::gate
