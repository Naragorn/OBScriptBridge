#pragma once
#include "native_fields.hpp"
#include "quest_native.hpp"
#include "world_plan.hpp"
#include <cmath>
#include <ostream>
#include <type_traits>

namespace bridge::world {
using Pool = std::array<Piece, 91>;

namespace placement {
using native::field;
using native::pointer;

struct Batch {
    Word base;
    std::size_t count;
};
constexpr std::array batches{Batch{detail::cap, 3},    Batch{detail::light, 35},
                             Batch{detail::wall, 13},  Batch{detail::floor, 12},
                             Batch{detail::corner, 4}, Batch{detail::tee, 2},
                             Batch{detail::arch, 1},   Batch{detail::hall, 21}};
static_assert([] {
    std::size_t count = 0;
    Word last = 0;
    for (auto batch : batches) {
        if (batch.base <= last)
            return false;
        count += batch.count;
        last = batch.base;
    }
    return count == Pool{}.size();
}());

// Only the contiguous yaw and XYZ fields are writable. The TES loader stores
// these at 0x14658364F-667. The gameplay setters at 0x14658BE30/0x14658C620
// also issue AddChange(4), which this pre-pair private overlay must avoid.
using Pose = std::array<float, 4>;
static_assert(sizeof(void *) == 8 && sizeof(Pose) == 16);
inline Pose pose(Piece p) {
    return {p.yaw, p.x, p.y, p.z};
}
inline Pose parked(std::size_t i) {
    return {0.f, (static_cast<int>(i % 16) - 8) * 1024.f, (i / 16) * 1024.f, -8192.f};
}

struct Binding {
    void *record;
    Pose original;
    void store(Pose value) const noexcept {
        std::memcpy(static_cast<char *>(record) + 0x60, value.data(), sizeof(value));
    }
};

enum class Step { Preflight, Readback, Inspect };

// Synchronous on the game thread. No borrowed pointers survive publish or inspect.
class Session {
    native::Lookup lookup;
    Word quest;
    std::ostream &log;
    std::array<Binding, Pool{}.size()> slots{};
    Word current;

    template <class T>
    void expect(const char *label, T actual, std::type_identity_t<T> expected) const {
        if (actual == expected)
            return;
        log << "reject form=" << current << " " << label << " actual=" << +actual
            << " expected=" << +expected << "\n";
        throw Error(label);
    }

    void *form(Word id, unsigned char type) {
        current = id;
        auto *record = lookup(id);
        expect("missing world form", record != nullptr, true);
        expect("wrong world type", field<unsigned char>(record, 8), type);
        expect("wrong world ID", field<Word>(record, 0x10), id);
        return record;
    }

    void *reference(Word id, void *cell, void *base, Step step) {
        auto *ref = form(id, 0x31);
        // TESObjectREFR::Load copies the file compile index to +131 at 0x146583980.
        // Refuse later overrides even when the ID still uses the private prefix.
        expect("world owner", field<unsigned char>(ref, 0x131),
               static_cast<unsigned char>(quest >> 24));
        constexpr Word mask = 0x400 | 0x20 | 0x800 | 0x1000 | 0x4000;
        expect("persistent world flags", field<Word>(ref, 0xc) & mask, 0x400);
        expect("world base identity", pointer(ref, 0x50) == base, true);
        expect("world cell identity", pointer(ref, 0x80) == cell, true);
        expect("world scale", field<float>(ref, 0x70), 1.f);
        expect("world pitch", field<float>(ref, 0x58), 0.f);
        expect("world roll", field<float>(ref, 0x5c), 0.f);
        if (step != Step::Inspect) {
            expect("already paired", field<unsigned char>(ref, 0x40), 0);
            expect("existing pairing entry", pointer(ref, 0x48) != nullptr, false);
            expect("existing world 3D", pointer(ref, 0x78) != nullptr, false);
        }
        return ref;
    }

    Pose verifyPose(void *ref, Pose wanted) const {
        auto actual = field<Pose>(ref, 0x60);
        constexpr std::array labels{"world yaw", "world X", "world Y", "world Z"};
        for (std::size_t i = 0; i < actual.size(); ++i)
            expect(labels[i], actual[i], wanted[i]);
        return actual;
    }

    void validate(Piece p, Word base) const {
        expect("world slot model", p.base, base);
        // A 30x30 plan with 512-unit pitch, offset 1024 and at most 256 units of trim.
        expect("world X bounds", std::abs(p.x) <= 16384.f, true);
        expect("world Y bounds", std::abs(p.y) <= 16384.f, true);
        const bool validHeight =
            base == detail::light ? p.z == 2208.f || p.z == 2253.f : p.z == 2048.f;
        expect("world height", validHeight, true);
        constexpr float pi = std::numbers::pi_v<float>;
        expect("world orientation",
               p.yaw == 0 || p.yaw == pi / 2 || p.yaw == pi || p.yaw == 3 * pi / 2, true);
    }

  public:
    Session(native::Lookup fn, Word owner, std::ostream &diagnostics)
        : lookup(fn), quest(owner), log(diagnostics), current(owner) {
        expect("missing world lookup", fn != nullptr, true);
        expect("wrong world quest", owner & 0xffffffu, 0xed3);
        expect("invalid world prefix", (owner >> 24) > 0 && (owner >> 24) < 255, true);
    }

    Pool ordered(std::span<const Piece> input) {
        Pool result;
        expect("world pool size", input.size(), result.size());
        std::copy(input.begin(), input.end(), result.begin());
        std::stable_sort(result.begin(), result.end(),
                         [](Piece a, Piece b) { return a.base < b.base; });
        return result;
    }

    Pool check(const Pool &target, Step step) {
        auto *cell = form(0x302f4, 0x30);
        auto *heading = form(0x34, 0x1c);
        auto *marker = reference(quest + 2, cell, heading, step);
        verifyPose(marker, {0, 1024, 1024, 2096});
        Pool observed;
        std::size_t i = 0, paired = 0, entries = 0, loaded = 0;
        for (auto [base, count] : batches) {
            auto *model = form(base, base == detail::light ? 0x1a : 0x1c);
            for (std::size_t n = 0; n < count; ++n, ++i) {
                auto *ref = reference(quest + 3 + static_cast<Word>(i), cell, model, step);
                validate(target[i], base);
                if (step == Step::Readback)
                    expect("world binding changed", ref == slots[i].record, true);
                auto wanted = step == Step::Preflight ? parked(i) : pose(target[i]);
                auto actual = verifyPose(ref, wanted);
                if (step == Step::Preflight)
                    slots[i] = {ref, actual};
                observed[i] = {field<Word>(model, 0x10), actual[1], actual[2], actual[3],
                               actual[0]};
                paired += field<unsigned char>(ref, 0x40) != 0;
                entries += pointer(ref, 0x48) != nullptr;
                loaded += pointer(ref, 0x78) != nullptr;
            }
        }
        log << (step == Step::Preflight  ? "parked"
                : step == Step::Readback ? "readback"
                                         : "inspect")
            << " refs=" << i << " paired=" << paired << " entries=" << entries << " 3d=" << loaded
            << "\n";
        return observed;
    }

    Pool commit(const Pool &target) {
        check(target, Step::Preflight);
        for (std::size_t i = 0; i < slots.size(); ++i)
            slots[i].store(pose(target[i]));
        try {
            return check(target, Step::Readback);
        } catch (...) {
            for (const auto &slot : slots)
                slot.store(slot.original);
            throw;
        }
    }
};
} // namespace placement

inline Pool publish(native::Lookup lookup, Word questId, std::span<const Piece> pieces,
                    std::ostream &diagnostics) {
    placement::Session session(lookup, questId, diagnostics);
    return session.commit(session.ordered(pieces));
}

inline void inspect(native::Lookup lookup, Word questId, const Pool &published,
                    std::ostream &diagnostics) {
    placement::Session(lookup, questId, diagnostics).check(published, placement::Step::Inspect);
}
} // namespace bridge::world
