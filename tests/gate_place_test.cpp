#include "gate_place.hpp"
#include <cassert>
#include <cstring>
#include <sstream>
#include <type_traits>

namespace {
using namespace bridge;
using namespace bridge::gate;
using Grid = std::vector<world::Tile>;
constexpr Word quest = 0x17000ed3, first = 0x17000f31, cell = 0x302f4;
constexpr std::array bases{0x1e7a5u, 0x228b7u, 0x4bc6eu, 0x1e7a5u, 0x52022u, 0x34u, 0x34u,
                           0x34u,    0x228b7u, 0x228b7u, 0x228b7u, 0x34u,    0x34u};
static_assert(!std::is_copy_constructible_v<Placement>);

// A short valid branch is sufficient to check native publication independently of the VM.
Grid map(int material) {
    return {{0, 5, 2, 0, 4},    {1, 5, 10, 0, 0},   {2, 5, 10, 0, 37},       {3, 1, 2080, 0, 0},
            {3, 2, 2144, 0, 0}, {3, 3, 2112, 0, 0}, {3, 5, 10, 0, material}, {4, 1, 2096, 0, 0},
            {4, 2, 2288, 0, 0}, {4, 3, 2244, 0, 0}, {4, 4, 5, 0, 39},        {4, 5, 14, 0, 0},
            {5, 1, 2064, 0, 0}, {5, 2, 2192, 0, 0}, {5, 3, 2176, 0, 0},      {5, 5, 10, 0, 0},
            {6, 4, 1, 0, 0},    {6, 5, 13, 0, 0},   {6, 6, 4, 0, 4}};
}

struct Record {
    std::array<unsigned char, 0x138> bytes{};
    bool operator==(const Record &) const = default;
    template <class T> void put(std::size_t offset, T value) {
        assert(offset + sizeof(value) <= bytes.size());
        std::memcpy(bytes.data() + offset, &value, sizeof(value));
    }
    void form(Word id, unsigned char type) {
        put(8, type);
        put(0x10, id);
    }
    void pose(float x, float y, float z, float yaw) {
        put(0x60, yaw);
        put(0x64, x);
        put(0x68, y);
        put(0x6c, z);
    }
};

struct Records {
    Record inn;
    std::array<Record, 13> models, refs;
    bool operator==(const Records &) const = default;

    Records() {
        inn.form(cell, 0x30);
        for (std::size_t i = 0; i < refs.size(); ++i) {
            models[i].form(bases[i], bases[i] == 0x34 ? 0x1c : 0x12);
            auto &ref = refs[i];
            ref.form(first + i, 0x31);
            ref.put(0xc, 0x409u);
            ref.put(0x131, std::uint8_t{0x17});
            ref.put(0x50, &models[std::find(bases.begin(), bases.end(), bases[i]) - bases.begin()]);
            ref.put(0x80, &inn);
            ref.put(0x70, i == 0 || i == 3 || i == 4 ? .86f : 1.f);
            ref.pose(i * 1024.f, -8192, -8192, -0.f);
        }
    }
};

enum class Fault { None, Replaced, Missing, Corrupt };
struct Fixture {
    Records db;
    Record replacement;
    Fault fault{};
    Word missing{};
    bool visitedLast{}, writes{};
    std::ostringstream stream;
};
Fixture *current;
void *lookup(Word id) {
    auto &f = *current;
    if (id == f.missing)
        return nullptr;
    if (id == cell)
        return &f.db.inn;
    for (std::size_t i = 0; i < bases.size(); ++i)
        if (id == bases[i])
            return &f.db.models[i];
    if (id < first || id >= first + 13)
        return nullptr;
    if (native::field<float>(&f.db.refs[0], 0x6c) != -8192) {
        assert(f.visitedLast);
        f.writes = true;
        if (id == first + 12) {
            if (f.fault == Fault::Replaced) {
                f.replacement = f.db.refs.back();
                return &f.replacement;
            }
            if (f.fault == Fault::Missing)
                return nullptr;
            if (f.fault == Fault::Corrupt)
                f.db.refs.back().put(0x64, 71.f);
        }
    }
    f.visitedLast |= id == first + 12;
    return &f.db.refs[id - first];
}

template <class F> void reject(F attempt) {
    try {
        attempt();
        assert(false);
    } catch (const Error &) {
    }
}

void exercise(int material) {
    Fixture f;
    current = &f;
    auto cells = map(material);
    const auto parked = f.db;
    auto placement = gate::placement(lookup, quest, cells, f.stream);
    assert(f.db == parked && f.visitedLast && f.stream.str().empty());
    placement.commit();
    auto expected = parked;
    const auto poses = gate::plan(cells, material);
    const int used = material == 44 ? 1 : 8;
    for (int i = 0; i < 8; ++i) {
        auto p = poses[i];
        expected.refs[i == 1 ? used : i].pose(p.x, p.y, p.z, p.yaw);
    }
    for (int i = 0; i < 2; ++i) {
        expected.refs[9 + i].pose(1024 + 512 * i, 512, 2160, 4.71238899f);
        expected.refs[11 + i].pose(1024 + 512 * i, 610, 2096, 3.14159274f);
    }
    assert(expected == f.db && f.writes);
    auto lines = f.stream.str();
    assert(std::count(lines.begin(), lines.end(), '\n') == 13);
    assert(
        lines.starts_with("object " + std::to_string(first) + " 124837 0 2560 2122 3.14159274\n"));
    assert(lines.find("object " + std::to_string(first + used) + " " + std::to_string(bases[used]) +
                      " 512 2648 2152 1.57079637\n") != std::string::npos);
    assert(lines.ends_with("1536 610 2096 3.14159274\n"));
    reject([&] { placement.commit(); });
    assert(expected == f.db);
    placement.rollback();
    placement.rollback();
    assert(f.db == parked);
}

void loaded() {
    Fixture f;
    current = &f;
    auto cells = map(43);
    gate::placement(lookup, quest, cells, f.stream).commit();
    for (auto &ref : f.db.refs) {
        ref.put(0x40, std::uint8_t{1});
        ref.put(0x48, &f.db.inn);
        ref.put(0x78, &f.db.inn);
    }
    const auto before = f.db;
    f.stream.str("");
    inspect(lookup, quest, cells, f.stream);
    assert(f.stream.str().ends_with("checked 13 8\n") && f.db == before);
    f.stream.str("");
    f.db.refs[0].pose(0.0001f, 2560, 2122, -3.1415925f);
    inspect(lookup, quest, cells, f.stream);
    assert(f.stream.str().starts_with("live " + std::to_string(first) + " 124837 "));
    assert(f.stream.str().find("-3.1415925") != std::string::npos);
    f.db.refs[0].pose(0, 2560, 2122, 0);
    reject([&] { inspect(lookup, quest, cells, f.stream); });
    f.db = before;
    f.stream.str("");
    f.db.refs[1].put(0x40, std::uint8_t{0}); // Parked gold activator has no pairing.
    inspect(lookup, quest, cells, f.stream);
    assert(f.stream.str().ends_with("checked 13 7\n"));
    f.db = before;
    for (auto &ref : f.db.refs) {
        ref.put(0x64, 33.f);
        reject([&] { inspect(lookup, quest, cells, f.stream); });
        f.db = before;
    }
    reject([&] { inspect(lookup, quest, map(44), f.stream); });
}

template <class F> void malformed(F mutate) {
    Fixture f;
    current = &f;
    mutate(f);
    const auto before = f.db;
    reject([&] { gate::placement(lookup, quest, map(44), f.stream); });
    assert(!f.writes && f.db == before);
}

void preflight() {
    Fixture f;
    current = &f;
    reject([&] { gate::placement(nullptr, quest, map(44), f.stream); });
    for (Word bad : {0xed3u, 0xff000ed3u, quest + 1})
        reject([&] { gate::placement(lookup, bad, map(44), f.stream); });
    reject([&] { gate::placement(lookup, quest, map(42), f.stream); });
    for (Word id : {cell, first, first + 12, bases[0], bases[5], bases[8]})
        malformed([&](auto &v) { v.missing = id; });
    for (Word flags : {0x20u, 0x420u, 0xc00u, 0x1400u, 0x4400u})
        malformed([&](auto &v) { v.db.refs[4].put(0xc, flags); });
    for (int offset : {0x50, 0x80, 0x48, 0x78})
        malformed([&](auto &v) { v.db.refs.back().put(offset, &v.db.refs[0]); });
    for (int offset : {0x58, 0x5c, 0x60, 0x64, 0x68, 0x6c, 0x70})
        malformed([&](auto &v) { v.db.refs[8].put(offset, 9.f); });
    malformed([](auto &v) { v.db.models[1].form(bases[1], 0x1c); });
    for (auto slot : {1, 2, 8, 9, 10})
        malformed([&](auto &v) {
            v.replacement.form(slot == 2 ? 0x17000f42 : 0x17000f43, 0x12);
            v.db.refs[slot].put(0x50, &v.replacement);
        });
    malformed([](auto &v) { v.db.refs[0].put(0x70, 1.f); });
    malformed([](auto &v) { v.db.refs[4].put(0x40, std::uint8_t{1}); });
    malformed([](auto &v) { v.db.refs[3].put(0x131, std::uint8_t{5}); });
    malformed([](auto &v) { v.db.refs[1].form(first, 0x31); });
}

void rollback() {
    for (auto failure : {Fault::Replaced, Fault::Missing, Fault::Corrupt}) {
        Fixture f;
        current = &f;
        f.fault = failure;
        auto before = f.db;
        auto p = gate::placement(lookup, quest, map(44), f.stream);
        reject([&] { p.commit(); });
        assert(f.writes && f.db == before && f.stream.str().find("object ") == std::string::npos);
    }
    Fixture f;
    current = &f;
    auto p = gate::placement(lookup, quest, map(44), f.stream);
    f.db.refs.back().put(0x40, std::uint8_t{1});
    auto stale = f.db;
    reject([&] { p.commit(); });
    assert(!f.writes && f.db == stale);
}

void reportFailure() {
    Fixture f;
    current = &f;
    auto before = f.db;
    auto p = gate::placement(lookup, quest, map(43), f.stream);
    f.stream.setstate(std::ios::badbit);
    reject([&] { p.commit(); });
    assert(f.writes && f.db == before);
}
} // namespace

int main() {
    exercise(43);
    exercise(44);
    loaded();
    preflight();
    rollback();
    reportFailure();
}
