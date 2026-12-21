#include "encounter_place.hpp"
#include <cassert>
#include <cstring>
#include <sstream>
#include <type_traits>

namespace {
using namespace bridge;
using Grid = std::vector<world::Tile>;
constexpr Word quest = 0x17000ed3, first = 0x17000f60, inn = 0x302f4;
constexpr Word lich = 0x1e5ec, hero = 0x1e5f4, champion = 0x1e5ea;
static_assert(!std::is_copy_constructible_v<encounter::Placement>);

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
    Record cell, boss, guard;
    std::array<Record, 7> refs;
    bool operator==(const Records &) const = default;
};
struct Point {
    int x, y;
};
constexpr std::array<Point, 7> gold{
    {{4, 21}, {4, 22}, {4, 23}, {5, 22}, {5, 23}, {6, 23}, {8, 26}}};
constexpr std::array<Point, 4> silver{{{4, 22}, {5, 26}, {6, 22}, {6, 23}}};

Grid cave(bool large) {
    const auto actors = large ? std::span<const Point>(gold) : std::span<const Point>(silver);
    const int left = large ? 4 : 1, right = large ? 8 : 6, bottom = large ? 21 : 22,
              door = large ? 5 : 4;
    Grid cells;
    for (int x = left; x <= right; ++x) {
        for (int y = bottom; y <= 26; ++y) {
            int side = x == left ? 96 : x == right ? 144 : 240;
            int edge = y == bottom ? 48 : y == 26 ? 192 : 240;
            int tile = 2048 + (x == door && y == 26 ? 196 : side & edge);
            int event = std::any_of(actors.begin(), actors.end(),
                                    [&](Point p) { return p.x == x && p.y == y; })
                            ? 40
                            : 0;
            cells.push_back({x, y, tile, 0, event});
        }
        if (x == door) {
            cells.push_back({x, 27, 5, 0, 39});
            cells.push_back({x, 28, 4, 0, 4});
        }
    }
    return cells;
}

enum class Fault { None, Lost, Rebound, Shifted };
struct Fixture;
Fixture *active;
void *lookup(Word id);
struct Fixture {
    Records db;
    Record replacement;
    Grid cells;
    Word count, bossIndex, grunt, missing{};
    bool lastSeen{}, moved{};
    Fault fault{};
    std::ostringstream log;
    Fixture(bool large = true)
        : cells(cave(large)), count(large ? 7 : 4), bossIndex(large ? 5 : 1),
          grunt(large ? champion : hero) {
        active = this;
        db.cell.form(inn, 0x30);
        db.boss.form(lich, 0x24);
        db.guard.form(grunt, 0x24);
        for (Word i = 0; i < count; ++i) {
            auto &ref = db.refs[i];
            ref.form(first + i, 0x33);
            ref.put(0xc, 0xc09u);
            ref.put(0x131, std::uint8_t{0x17});
            ref.put(0x50, i == bossIndex ? &db.boss : &db.guard);
            ref.put(0x70, 1.f);
            ref.put(0x80, &db.cell);
            ref.pose(i * 1024.f, -8192, -8192, -0.f);
        }
    }
    auto stage() {
        return encounter::placement(lookup, quest, cells, log, bossIndex, lich, grunt, count);
    }
};
void *lookup(Word id) {
    auto &f = *active;
    if (id == f.missing)
        return nullptr;
    if (id == inn)
        return &f.db.cell;
    if (id == lich)
        return &f.db.boss;
    if (id == f.grunt)
        return &f.db.guard;
    if (id < first || id >= first + f.count)
        return nullptr;
    bool last = id == first + f.count - 1;
    auto &record = f.db.refs[id - first];
    if (native::field<float>(&f.db.refs[0], 0x6c) != -8192) {
        assert(f.lastSeen);
        f.moved = true;
        if (last) {
            if (f.fault == Fault::Lost)
                return nullptr;
            if (f.fault == Fault::Rebound) {
                f.replacement = record;
                return &f.replacement;
            }
            if (f.fault == Fault::Shifted)
                record.put(0x68, 888.f);
        }
    }
    f.lastSeen |= last;
    return &record;
}
template <class F> void reject(F attempt) {
    try {
        attempt();
        assert(false);
    } catch (const Error &) {
    }
}

void stage(bool large) {
    Fixture f(large);
    auto before = f.db;
    auto placement = f.stage();
    assert(f.db == before && f.lastSeen && !f.moved && f.log.str().empty());
    placement.commit();
    auto expected = before;
    std::ostringstream lines;
    for (Word i = 0; i < f.count; ++i) {
        auto p = large ? gold[i] : silver[i];
        int x = 1024 + 512 * (p.x - (large ? 5 : 4)), y = 1024 + 512 * (p.y - (large ? 22 : 23));
        expected.refs[i].pose(x, y, 2100, 0);
        lines << "actor " << first + i << " " << (i == f.bossIndex ? lich : f.grunt) << " " << x
              << " " << y << " 2100 0\n";
    }
    assert(f.moved && f.db == expected && f.log.str() == lines.str());
    reject([&] { placement.commit(); });
    assert(f.db == expected);
    placement.rollback();
    placement.rollback();
    assert(f.db == before);
}

template <class F> void malformed(F mutate) {
    Fixture f;
    mutate(f);
    const auto before = f.db;
    reject([&] { f.stage(); });
    assert(!f.moved && f.db == before);
}

void guards() {
    Fixture f;
    auto setup = [&](native::Lookup fn, Word owner, Word boss, Word base) {
        return encounter::placement(fn, owner, f.cells, f.log, f.bossIndex, boss, base, f.count);
    };
    reject([&] { setup(nullptr, quest, lich, champion); });
    for (Word bad : {0xed3u, 0xff000ed3u, quest + 1})
        reject([&] { setup(lookup, bad, lich, champion); });
    reject([&] { setup(lookup, quest, champion, lich); });
    malformed([](auto &v) { v.bossIndex = v.count; });
    malformed([](auto &v) { v.bossIndex = 0; });
    malformed([](auto &v) {
        v.grunt = 0x1234;
        v.db.guard.form(v.grunt, 0x24);
    });
    malformed([](auto &v) { v.count = 6; });
    malformed([](auto &v) { v.count = 8; });
    malformed([](auto &v) { v.count = 0; });
    malformed([](auto &v) { v.cells.front().event = 0; });
    malformed([](auto &v) {
        v.cells.front().event = 0;
        v.cells.back().event = 40;
    });
    malformed([](auto &v) { std::swap(v.cells[0], v.cells[1]); });
    malformed([](auto &v) { v.cells.back().height = 1; });
    for (Word id : {inn, first, first + 6, lich, champion})
        malformed([&](auto &v) { v.missing = id; });
    for (Word flags : {0x400u, 0x800u, 0xc20u, 0x1c00u, 0x4c00u})
        malformed([&](auto &v) { v.db.refs.back().put(0xc, flags); });
    for (int offset : {0x50, 0x80, 0x48, 0x78})
        malformed([&](auto &v) { v.db.refs.back().put(offset, &v.db.refs[0]); });
    for (int offset : {0x58, 0x5c, 0x60, 0x64, 0x68, 0x6c, 0x70})
        malformed([&](auto &v) { v.db.refs.back().put(offset, 9.f); });
    malformed([](auto &v) { v.db.boss.form(lich, 0x23); });
    malformed([](auto &v) { v.db.refs[1].form(first + 1, 0x32); });
    malformed([](auto &v) { v.db.refs[1].form(first + 2, 0x33); });
    malformed([](auto &v) { v.db.refs[1].put(0x40, std::uint8_t{1}); });
    malformed([](auto &v) { v.db.refs[3].put(0x131, std::uint8_t{5}); });
}

void rollback() {
    for (auto failure : {Fault::Rebound, Fault::Lost, Fault::Shifted}) {
        Fixture f;
        f.fault = failure;
        auto before = f.db;
        auto p = f.stage();
        reject([&] { p.commit(); });
        assert(f.moved && f.db == before && f.log.str().find("actor ") == std::string::npos);
    }
    Fixture f;
    auto p = f.stage();
    f.db.refs.back().put(0xc, 0x400u);
    auto stale = f.db;
    reject([&] { p.commit(); });
    assert(!f.moved && f.db == stale);
    Fixture g;
    auto before = g.db;
    auto q = g.stage();
    g.log.setstate(std::ios::badbit);
    reject([&] { q.commit(); });
    assert(g.moved && g.db == before);
}
} // namespace

int main() {
    stage(false);
    stage(true);
    guards();
    rollback();
}
