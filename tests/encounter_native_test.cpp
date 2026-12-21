#include "encounter_native.hpp"
#include <cassert>
#include <cstring>
#include <limits>

namespace {
using namespace bridge;
using encounter::Reader;

template <std::size_t N> struct Record {
    std::array<unsigned char, N> data{};
    void *ptr() { return data.data(); }
    template <class T> void put(std::size_t offset, T value) {
        assert(offset + sizeof(value) <= N);
        std::memcpy(data.data() + offset, &value, sizeof(value));
    }
    void form(Word id, unsigned char type) {
        put(8, type);
        put(0x10, id);
    }
    bool operator==(const Record &) const = default;
};

constexpr Word actor = 0x0d000f60, model = 0x20301, cell = 0x302f4;
constexpr Word player = 0x14, gold = 0x0d000f40, silver = gold + 1, potion = 0x908;
struct Forms {
    Record<0x138> creature;
    Record<0x18> room, base, hero, key, other, drink;
    bool operator==(const Forms &) const = default;
    Forms() {
        creature.form(actor, 0x33);
        creature.put(0xc, 0xc09u);
        creature.put(0x131, std::uint8_t{0x0d});
        creature.put(0x50, base.ptr());
        creature.put(0x80, room.ptr());
        creature.put(0x64, -32.5f);
        creature.put(0x68, 128.f);
        creature.put(0x6c, 2050.f);
        room.form(cell, 0x30);
        base.form(model, 0x24);
        hero.form(player, 0x32);
        key.form(gold, 0x27);
        other.form(silver, 0x27);
        drink.form(potion, 0x28);
    }
};

struct Probe;
Probe *probe;
struct Probe {
    Probe *previous = probe;
    Forms forms;
    Word missing{}, owner = actor, item = gold;
    double disabled = 1, dead = 0, quantity = 0, combat = 0;
    bool success = true, supply = true;
    int calls{};
    Probe() { probe = this; }
    ~Probe() { probe = previous; }
    bool output(double *dest, double value) {
        ++calls;
        assert(dest);
        if (supply)
            *dest = value;
        return success;
    }
};

void *lookup(Word id) {
    auto &f = probe->forms;
    if (id == probe->missing)
        return nullptr;
    switch (id) {
    case actor:
        return f.creature.ptr();
    case model:
        return f.base.ptr();
    case cell:
        return f.room.ptr();
    case player:
        return f.hero.ptr();
    case gold:
        return f.key.ptr();
    case silver:
        return f.other.ptr();
    case potion:
        return f.drink.ptr();
    default:
        return nullptr;
    }
}

bool disabled(void *target, void *arg1, void *arg2, double *out) {
    assert(target == probe->forms.creature.ptr() && !arg1 && !arg2);
    return probe->output(out, probe->disabled);
}
bool dead(void *target, void *arg1, void *arg2, double *out) {
    assert(target == probe->forms.creature.ptr() && !arg1 && !arg2);
    return probe->output(out, probe->dead);
}
bool count(void *target, void *item, void *arg2, double *out) {
    assert(target == lookup(probe->owner) && item == lookup(probe->item) && !arg2);
    return probe->output(out, probe->quantity);
}
bool inCombat(void *target, void *arg1, void *arg2, double *out) {
    assert(target == probe->forms.creature.ptr() && !arg1 && !arg2);
    return probe->output(out, probe->combat);
}
const Reader reader(lookup, disabled, dead, count, inCombat);

template <class F> void reject(F action) {
    try {
        action();
        assert(false);
    } catch (const Error &) {
    }
}

void checkLifecycle() {
    Probe p;
    auto before = p.forms;
    auto initial = reader.read(actor, model, gold);
    assert(initial.disabled && !initial.dead && !initial.paired && !initial.has3D);
    assert(initial.count == 0 && !initial.inCombat && p.forms == before);
    // The pending-disable list may still report disabled before the flag changes.
    auto &creature = p.forms.creature;
    creature.put(0xc, 0x409u);
    assert(reader.read(actor, model, gold).disabled);
    p.disabled = 0;
    p.combat = 1;
    p.quantity = 1;
    creature.put(0x40, std::uint8_t{1});
    creature.put(0x48, p.forms.room.ptr());
    creature.put(0x78, p.forms.room.ptr());
    auto live = reader.read(actor, model, gold);
    assert(!live.disabled && !live.dead && live.paired && live.has3D && live.count == 1);
    assert(live.inCombat && live.x == -32.5f && live.y == 128 && live.z == 2050);
    creature.put(0x64, 42.f);
    p.dead = 1;
    p.combat = 0;
    auto corpse = reader.read(actor, model, gold);
    assert(corpse.dead && !corpse.disabled && !corpse.inCombat && corpse.count == 1 &&
           corpse.x == 42);
    p.quantity = 0;
    assert(reader.read(actor, model, gold).count == 0);
    p.missing = actor;
    reject([] { reader.read(actor, model, gold); });
}

void checkInventory() {
    Probe p;
    for (Word target : {actor, player}) {
        p.owner = target;
        for (auto item : {gold, silver, potion}) {
            p.item = item;
            p.quantity = item == potion ? 3 : 1;
            assert(reader.count(target, item) == p.quantity);
        }
    }
    assert(p.calls == 6);
    p.forms.hero.form(player, 0x31);
    reject([] { reader.count(player, gold); });
    p.forms.hero.form(player, 0x32);
    p.forms.drink.form(potion, 0x24);
    reject([] { reader.count(player, potion); });
    p.forms.key.form(silver, 0x27);
    reject([] { reader.count(player, gold); });
    reject([] { reader.count(model, gold); });
    reject([] { reader.read(player, model, gold); });
    assert(p.calls == 6);
}

template <class F> void invalid(F change) {
    Probe p;
    change(p);
    reject([] { reader.read(actor, model, gold); });
}

void checkIdentity() {
    for (auto missing : {actor, model, cell, gold})
        invalid([&](auto &p) { p.missing = missing; });
    invalid([](auto &p) { p.forms.creature.form(actor, 0x32); });
    invalid([](auto &p) { p.forms.creature.form(actor + 1, 0x33); });
    invalid([](auto &p) { p.forms.creature.put(0x131, std::uint8_t{0x0c}); });
    invalid([](auto &p) { p.forms.creature.put(0x80, p.forms.base.ptr()); });
    invalid([](auto &p) { p.forms.creature.put(0x50, p.forms.key.ptr()); });
    invalid([](auto &p) { p.forms.base.form(model, 0x23); });
    invalid([](auto &p) { p.forms.room.form(cell, 0x31); });
    invalid([](auto &p) { p.forms.key.form(gold, 0x28); });
    for (Word flags : {0u, 0x420u, 0x1400u, 0x4400u})
        invalid([&](auto &p) { p.forms.creature.put(0xc, flags); });
    for (auto off : {0x64, 0x68, 0x6c})
        invalid(
            [&](auto &p) { p.forms.creature.put(off, std::numeric_limits<float>::infinity()); });
    Probe p;
    p.forms.creature.put(0x50, std::uintptr_t{});
    reject([] { reader.count(actor, gold); });
    assert(!p.calls);
}

void checkResults() {
    invalid([](auto &p) { p.success = false; });
    invalid([](auto &p) { p.supply = false; });
    for (double bad : {-1., 0.1, 2., std::numeric_limits<double>::quiet_NaN(),
                       std::numeric_limits<double>::infinity()}) {
        invalid([&](auto &p) { p.disabled = bad; });
        invalid([&](auto &p) { p.dead = bad; });
        invalid([&](auto &p) { p.combat = bad; });
        invalid([&](auto &p) { p.quantity = bad == 2 ? 1.e20 : bad; });
    }
}

void checkTable() {
    reject([] { Reader(nullptr, disabled, dead, count, inCombat); });
    reject([] { Reader(lookup, nullptr, dead, count, inCombat); });
    reject([] { Reader(lookup, disabled, nullptr, count, inCombat); });
    reject([] { Reader(lookup, disabled, dead, nullptr, inCombat); });
    reject([] { Reader(lookup, disabled, dead, count, nullptr); });
    reject([] { Reader::fromGame(0); });
    Record<0x50 * 0x122> table;
    auto base = reinterpret_cast<std::uintptr_t>(table.ptr()) - 0x08fba4a0;
    auto command = [&](Word index, const char *name, Word params, Word rva) {
        auto off = index * 0x50;
        table.put(off, name);
        table.put(off + 0x10, 0x1000u + index);
        table.put(off + 0x22, static_cast<std::uint16_t>(params));
        table.put(off + 0x40, base + rva);
    };
    command(0x23, "GetDisabled", 0, 0x068c8760);
    command(0x2e, "GetDead", 0, 0x068c8450);
    command(0x2f, "GetItemCount", 1, 0x068ca1d0);
    command(0x121, "IsInCombat", 0, 0x068cc7e0);
    Reader::fromGame(base);
    auto valid = table;
    for (int index : {0x23, 0x2e, 0x2f, 0x121}) {
        for (int offset : {0, 0x10, 0x22, 0x40}) {
            if (offset == 0x22)
                table.put(index * 0x50 + offset, 99u);
            else
                table.put(index * 0x50 + offset, std::uintptr_t{});
            reject([&] { Reader::fromGame(base); });
            table = valid;
        }
    }
}
} // namespace

int main() {
    checkTable();
    checkLifecycle();
    checkInventory();
    checkIdentity();
    checkResults();
}
