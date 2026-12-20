#include "world_native.hpp"
#include <cassert>
#include <cstring>
#include <limits>
#include <sstream>

using namespace bridge;
using namespace bridge::world;
namespace {
constexpr Word quest = 0x17000ed3, marker = quest + 2, first = marker + 1;
constexpr Word inn = 0x302f4, light = 0x1c615;
constexpr std::array bases{0x34u,    0x1c088u, light,    0x28d17u, 0x28e57u,
                           0x2d3b0u, 0x2d4d5u, 0x2d5d6u, 0x2e4edu};
constexpr std::array counts{1, 3, 35, 13, 12, 4, 2, 1, 21};
static_assert(std::tuple_size_v<Pool> == 91);

struct Record {
    std::array<unsigned char, 0x138> data{};
    bool operator==(const Record &) const = default;
    template <class T> void put(std::size_t offset, T value) {
        assert(offset + sizeof(value) <= data.size());
        std::memcpy(data.data() + offset, &value, sizeof(value));
    }
    void form(Word id, unsigned char type) {
        put(8, type);
        put(0x10, id);
    }
    void place(float x, float y, float z, float yaw) {
        put(0x60, yaw);
        put(0x64, x);
        put(0x68, y);
        put(0x6c, z);
    }
};

struct Records {
    Record cell;
    std::array<Record, bases.size()> models;
    std::array<Record, 92> refs;
    bool operator==(const Records &) const = default;
};

enum class Fault { None, Missing, Rebound, Tampered };

struct Fixture {
    Records db;
    Pool input;
    Record replacement;
    Word missing{};
    Fault fault{};
    bool moved{}, premature{};
    int lastVisits{};
    std::ostringstream diagnostics;

    Fixture() {
        db.cell.form(inn, 0x30);
        std::size_t next = 0;
        for (std::size_t m = 0; m < bases.size(); ++m) {
            const auto base = bases[m];
            db.models[m].form(base, base == light ? 0x1a : 0x1c);
            for (int j = 0; j < counts[m]; ++j) {
                auto &ref = db.refs.at(next);
                ref.form(marker + next, 0x31);
                ref.put(0xc, 0x409u); // Runtime bits alongside persistent.
                ref.put(0x50, db.models[m].data.data());
                ref.put(0x70, 1.f);
                ref.put(0x80, db.cell.data.data());
                ref.put(0x131, std::uint8_t{0x17});
                if (next++ == 0) {
                    ref.place(1024, 1024, 2096, 0);
                    continue;
                }
                const int i = static_cast<int>(next) - 2;
                ref.place((i % 16 - 8) * 1024, i / 16 * 1024, -8192, 0);
                const float z = base == light ? (i % 2 ? 2208.f : 2253.f) : 2048.f;
                const float angle = base == light ? 0.f : (i % 4) * std::numbers::pi_v<float> / 2;
                input.at((i * 17) % 91) = {base, (i - 45) * 64.f, i * 64.f, z, angle};
            }
        }
        assert(next == db.refs.size());
    }
};

Fixture *active;
void *lookup(Word id) {
    auto &f = *active;
    if (id == f.missing)
        return nullptr;
    if (id == inn)
        return f.db.cell.data.data();
    for (std::size_t i = 0; i < bases.size(); ++i)
        if (id == bases[i])
            return f.db.models[i].data.data();
    if (id < marker || id > marker + 91)
        return nullptr;
    if (native::field<float>(f.db.refs[1].data.data(), 0x6c) == 2048.f) {
        f.moved = true;
        if (f.lastVisits == 0)
            f.premature = true;
        if (id == marker + 91) {
            if (f.fault == Fault::Missing)
                return nullptr;
            if (f.fault == Fault::Rebound) {
                f.replacement = f.db.refs.back();
                return f.replacement.data.data();
            }
            if (f.fault == Fault::Tampered)
                f.db.refs.back().put(0x64, 15.f);
        }
    }
    if (id == marker + 91)
        ++f.lastVisits;
    return f.db.refs[id - marker].data.data();
}

template <class F> void rejected(Fixture &f, F action) {
    auto before = f.db;
    f.diagnostics.str("");
    try {
        action();
        assert(false);
    } catch (const Error &) {
        assert(!f.diagnostics.str().empty());
    }
    assert(before == f.db && !f.premature);
}

template <class F> void malformed(F change) {
    Fixture f;
    active = &f;
    change(f);
    rejected(f, [&] { publish(lookup, quest, f.input, f.diagnostics); });
    assert(!f.moved);
}

void checkPublication() {
    Fixture f;
    active = &f;
    auto expected = f.db;
    auto result = publish(lookup, quest, f.input, f.diagnostics);
    assert(f.moved && !f.premature && f.lastVisits == 2);
    std::size_t slot = 0;
    for (auto base : bases)
        for (auto p : f.input) {
            if (p.base != base)
                continue;
            auto actual = result.at(slot);
            assert(actual.base == p.base && actual.yaw == p.yaw);
            assert(actual.x == p.x && actual.y == p.y && actual.z == p.z);
            expected.refs.at(++slot).place(p.x, p.y, p.z, p.yaw);
        }
    assert(slot == 91 && expected == f.db);
    rejected(f, [&] { publish(lookup, quest, f.input, f.diagnostics); });
    for (auto &ref : f.db.refs) {
        ref.put(0x40, std::uint8_t{1});
        ref.put(0x48, f.db.cell.data.data());
        ref.put(0x78, f.db.cell.data.data());
    }
    auto before = f.db;
    inspect(lookup, quest, result, f.diagnostics);
    assert(f.db == before);
    assert(f.diagnostics.str().ends_with("inspect refs=91 paired=91 entries=91 3d=91\n"));
    auto inspectNow = [&] { inspect(lookup, quest, result, f.diagnostics); };
    f.missing = first;
    rejected(f, inspectNow);
    f.missing = 0;
    std::swap(result.front(), result.back());
    rejected(f, inspectNow);
    std::swap(result.front(), result.back());
    f.db.refs.back().put(0x60, -8.f);
    rejected(f, inspectNow);
    f.db.refs = before.refs;
    f.db.refs.back().put(0x68, -8.f);
    rejected(f, inspectNow);
    f.db.refs = before.refs;
    f.db.refs.back().put(0x131, std::uint8_t{4});
    rejected(f, inspectNow);
}

void checkInput() {
    Fixture f;
    active = &f;
    rejected(f, [&] { publish(nullptr, quest, f.input, f.diagnostics); });
    for (Word bad : {0xed3u, 0xff000ed3u, quest + 1, quest + 0x10000})
        rejected(f, [&] { publish(lookup, bad, f.input, f.diagnostics); });
    rejected(f, [&] { publish(lookup, quest, std::span(f.input).first(90), f.diagnostics); });
    malformed([](auto &v) { v.input.back().base = 0x34; });
    malformed([](auto &v) { v.input.front().base = light; });
    malformed([](auto &v) { v.input.back().x = std::numeric_limits<float>::quiet_NaN(); });
    malformed([](auto &v) { v.input.back().y = std::numeric_limits<float>::infinity(); });
    malformed([](auto &v) { v.input.back().y = -1.e20f; });
    malformed([](auto &v) { v.input.back().z = -8192; });
    malformed([](auto &v) { v.input.back().yaw = 8; });
    malformed([](auto &v) { v.input.back().z = std::numeric_limits<float>::quiet_NaN(); });
    malformed([](auto &v) { v.input.back().yaw = std::numeric_limits<float>::quiet_NaN(); });
}

void checkForms() {
    for (Word id : {inn, marker, first, marker + 91, 0x34u, light, 0x2e4edu})
        malformed([&](auto &v) { v.missing = id; });
    malformed([](auto &v) { v.db.cell.form(inn, 0x31); });
    malformed([](auto &v) { v.db.cell.form(inn + 1, 0x30); });
    malformed([](auto &v) { v.db.models[2].form(light, 0x1c); });
    malformed([](auto &v) { v.db.models.back().form(0x2e4edu, 0x1a); });
    malformed([](auto &v) { v.db.refs[0].put(0x6c, 2048.f); });
    malformed([](auto &v) { v.db.refs[0].put(0x50, v.db.models[1].data.data()); });
    malformed([](auto &v) { v.db.refs.back().form(marker + 91, 0x32); });
    malformed([](auto &v) { v.db.refs.back().form(marker + 90, 0x31); });
    malformed([](auto &v) { v.db.refs.back().put(0x131, std::uint8_t{0x16}); });
    for (Word flags : {0u, 0x420u, 0xc00u, 0x1400u, 0x4400u})
        malformed([&](auto &v) { v.db.refs.back().put(0xc, flags); });
    malformed([](auto &v) { v.db.refs.back().put(0x40, std::uint8_t{1}); });
    for (int offset : {0x48, 0x50, 0x78, 0x80})
        malformed([&](auto &v) { v.db.refs.back().put(offset, v.db.refs[2].data.data()); });
    for (int offset : {0x58, 0x5c, 0x60, 0x64, 0x68, 0x6c, 0x70})
        malformed([&](auto &v) { v.db.refs.back().put(offset, 3.14f); });
}

void checkRollback() {
    for (auto fault : {Fault::Missing, Fault::Rebound, Fault::Tampered}) {
        Fixture f;
        active = &f;
        f.db.refs.back().put(0x60, -0.f);
        f.fault = fault;
        rejected(f, [&] { publish(lookup, quest, f.input, f.diagnostics); });
        assert(f.moved);
    }
}
} // namespace

int main() {
    checkInput();
    checkForms();
    checkPublication();
    checkRollback();
}
