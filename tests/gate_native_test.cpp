#include "gate_native.hpp"
#include "saved_switch.hpp"
#include <cassert>
#include <cstring>
#include <limits>

namespace {
using namespace bridge;
using gate::Reader;

template <std::size_t N> struct Block {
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
    bool operator==(const Block &) const = default;
};

constexpr Word key = 0x24000f40, plate = key + 1;
struct Forms {
    Block<0x18> player, keyBase, model;
    Block<0x138> ref;
    Block<0x88> script;
    Block<0x28> other, extra, locals;
    Block<0x10> first, last;
    Block<0x18> integer, floating;
    bool operator==(const Forms &) const = default;

    Forms(Word base, Word scriptId, Word slot) {
        player.form(0x14, 0x32);
        keyBase.form(key, 0x27);
        model.form(base, 0x12);
        ref.form(plate, 0x31);
        ref.put(0x50, model.ptr());
        ref.put(0x90, other.ptr());
        ref.put(0x9a, std::uint8_t{4});
        other.put(8, std::uint8_t{0x5e});
        other.put(0x10, extra.ptr());
        extra.put(8, std::uint8_t{0x12});
        extra.put(0x20, locals.ptr());
        locals.put(0, script.ptr());
        locals.put(0x18, first.ptr());
        script.form(scriptId, 0xd);
        script.put(0x3c, 8u);
        first.put(0, floating.ptr());
        first.put(8, last.ptr());
        last.put(0, integer.ptr());
        floating.put(0, 3u);
        integer.put(0, slot);
        integer.put(0x10, std::uint8_t{1});
    }
};

struct Probe;
Probe *probe;
struct Probe {
    Probe *previous = probe;
    Word base, scriptId, slot;
    Forms forms;
    Word missing{};
    bool success = true, supply = true, follow = false;
    const Block<0x18> *followed{};
    double output = 0;
    int itemCalls{}, scriptCalls{};
    Probe(Word model = 0x4bc6e, Word script = 0x4bc6f, Word var = 1)
        : base(model), scriptId(script), slot(var), forms(model, script, var) {
        probe = this;
    }
    ~Probe() { probe = previous; }
};

void *lookup(Word id) {
    auto &p = *probe;
    if (p.missing == id)
        return nullptr;
    if (id == 0x14)
        return p.forms.player.ptr();
    if (id == key)
        return p.forms.keyBase.ptr();
    if (id == plate)
        return p.forms.ref.ptr();
    if (id == p.scriptId)
        return p.forms.script.ptr();
    if (id == p.base)
        return p.forms.model.ptr();
    return nullptr;
}

bool item(void *owner, void *target, void *arg, double *value) {
    assert(owner == probe->forms.player.ptr() && target == probe->forms.keyBase.ptr());
    assert(!arg && value);
    ++probe->itemCalls;
    if (probe->supply)
        *value = probe->output;
    return probe->success;
}

bool variable(void *owner, void *target, void *arg, double *value) {
    assert(!owner && target == probe->forms.ref.ptr());
    assert(reinterpret_cast<std::uintptr_t>(arg) == probe->slot && value);
    ++probe->scriptCalls;
    if (probe->supply)
        *value = probe->output;
    if (probe->follow || probe->followed)
        std::memcpy(value,
                    (probe->followed ? probe->followed : &probe->forms.integer)->data.data() + 8,
                    sizeof(double));
    return probe->success;
}

template <class F> void reject(F action) {
    try {
        action();
        assert(false);
    } catch (const Error &) {
    }
}

template <class F> void refuseRef(F change) {
    Probe p;
    change(p.forms);
    reject([] { Reader(lookup, item, variable).variable(plate, 1); });
    assert(!p.scriptCalls);
}

void checkReads() {
    const Reader reader(lookup, item, variable);
    for (auto [base, script, slot] :
         {std::array{0x4bc6eu, 0x4bc6fu, 1u}, std::array{0x1e7a5u, 0x4caeeu, 2u},
          std::array{0x4f390u, 0x4f391u, 2u}, std::array{0x24000f42u, 0x24000f43u, 8u}}) {
        Probe p(base, script, slot);
        for (int n : {0, 1, 2}) {
            p.output = n;
            p.forms.integer.put(8, p.output);
            const auto before = p.forms;
            assert(reader.count(key) == n);
            assert(reader.variable(plate, slot) == n);
            assert(p.forms == before);
        }
        assert(p.itemCalls == 3 && p.scriptCalls == 3);
    }
}

void checkResults() {
    Probe p;
    const Reader reader(lookup, item, variable);
    auto both = [&] {
        reject([&] { reader.count(key); });
        reject([&] { reader.variable(plate, p.slot); });
    };
    p.success = false;
    both();
    p.success = true;
    p.supply = false;
    both();
    p.supply = true;
    for (double n :
         {0.5, 1.e20, std::numeric_limits<double>::quiet_NaN(),
          std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()}) {
        p.output = n;
        p.forms.integer.put(8, n);
        both();
    }
    p.output = -1;
    reject([&] { reader.count(key); });
    p.output = 0;
    p.forms.integer.put(8, 1.);
    reject([&] { reader.variable(plate, p.slot); });
}

void checkTargets() {
    Probe p;
    const Reader reader(lookup, item, variable);
    for (Word missing : {0x14u, key}) {
        p.missing = missing;
        reject([&] { reader.count(key); });
    }
    for (Word missing : {plate, p.base, p.scriptId}) {
        p.missing = missing;
        reject([&] { reader.variable(plate, p.slot); });
    }
    p.missing = 0;
    p.forms.player.form(0x14, 0x31);
    reject([&] { reader.count(key); });
    p.forms.player.form(0x14, 0x32);
    p.forms.keyBase.form(key, 0x31);
    reject([&] { reader.count(key); });
    p.forms.keyBase.form(key + 1, 0x27);
    reject([&] { reader.count(key); });
    for (auto bad : {0u, 3u, 5u, 0xffffffffu})
        reject([&] { reader.variable(plate, bad); });
    assert(p.itemCalls == 0 && p.scriptCalls == 0);
    refuseRef([](auto &f) { f.ref.form(plate, 0x32); });
    refuseRef([](auto &f) { f.ref.form(plate + 1, 0x31); });
    refuseRef([](auto &f) { f.ref.put(0x50, std::uintptr_t{}); });
    refuseRef([](auto &f) { f.model.form(0x4bc6e, 0x18); });
    refuseRef([](auto &f) { f.ref.put(0x9a, std::uint8_t{}); });
    refuseRef([](auto &f) { f.ref.put(0x9c, std::uint8_t{4}); });
    refuseRef([](auto &f) { f.other.put(0x10, f.other.ptr()); });
    refuseRef([](auto &f) { f.extra.put(8, std::uint8_t{0x13}); });
    refuseRef([](auto &f) { f.extra.put(0x20, std::uintptr_t{}); });
    refuseRef([](auto &f) { f.locals.put(0, std::uintptr_t{}); });
    refuseRef([](auto &f) { f.script.form(0x4bc6f, 0x3b); });
    refuseRef([](auto &f) { f.locals.put(0x18, std::uintptr_t{}); });
    refuseRef([](auto &f) { f.last.put(0, std::uintptr_t{}); });
    refuseRef([](auto &f) { f.first.put(8, f.first.ptr()); });
    refuseRef([](auto &f) { f.floating.put(0, 1u); });
    refuseRef([](auto &f) { f.integer.put(0x10, std::uint8_t{}); });
}

// The latch lives in the engine's own local, which a load replaces.
void checkSavedSwitch() {
    Probe p;
    const Reader reader(lookup, item, variable);
    const native::SavedSwitch latch(reader, plate);
    auto sync = [&](double n) {
        p.forms.integer.put(8, n);
        p.output = n;
    };
    assert(!latch.read());
    auto expected = p.forms;
    expected.integer.put(8, 1.);
    // The fake getter reports the local that the adapter just wrote.
    p.follow = true;
    latch.unlock();
    assert(p.forms == expected && latch.read());
    // Revert frees the old list. A later read must resolve the new one.
    Block<0x18> reverted;
    reverted.put(0, 1u);
    reverted.put(0x10, std::uint8_t{1});
    p.forms.last.put(0, reverted.ptr());
    p.follow = false;
    p.output = 0;
    assert(!latch.read());
    const auto old = p.forms.integer;
    p.followed = &reverted;
    latch.unlock();
    double written{};
    std::memcpy(&written, reverted.data.data() + 8, sizeof(written));
    assert(written == 1 && p.forms.integer == old);
    p.followed = nullptr;
    p.forms.last.put(0, p.forms.integer.ptr());
    for (double bad : {2., -1., 0.5}) {
        sync(bad);
        reject([&] { latch.read(); });
        const auto before = p.forms;
        reject([&] { latch.unlock(); });
        assert(p.forms == before);
    }
    // Opening twice would hide a missed state change.
    sync(1);
    reject([&] { latch.unlock(); });
    sync(0);
    p.forms.integer.put(0x10, std::uint8_t{});
    const auto before = p.forms;
    reject([&] { latch.unlock(); });
    assert(p.forms == before);
    p.forms.integer.put(0x10, std::uint8_t{1});
    // The engine disagrees with the write.
    reject([&] { latch.unlock(); });
}

void checkTable() {
    reject([] { Reader(nullptr, item, variable); });
    reject([] { Reader(lookup, nullptr, variable); });
    reject([] { Reader(lookup, item, nullptr); });
    reject([] { Reader::fromGame(0); });
    Block<0x50 * 0x50> commands;
    const auto image = reinterpret_cast<std::uintptr_t>(commands.ptr()) - 0x08fba4a0;
    auto put = [&](Word opcode, const char *name, Word params, Word handler) {
        auto entry = (opcode - 0x1000) * 0x50;
        commands.put(entry, name);
        commands.put(entry + 0x10, opcode);
        commands.put(entry + 0x22, static_cast<std::uint16_t>(params));
        commands.put(entry + 0x40, image + handler);
    };
    put(0x102f, "GetItemCount", 1, 0x068ca1d0);
    put(0x1035, "GetScriptVariable", 2, 0x068cb120);
    put(0x104f, "GetQuestVariable", 2, 0x068cb120);
    Reader::fromGame(image);
    const auto valid = commands;
    for (auto index : {0x2f, 0x35}) {
        auto entry = index * 0x50;
        for (auto offset : {0, 0x10, 0x22, 0x40}) {
            commands.put(entry + offset, std::uintptr_t{});
            reject([&] { Reader::fromGame(image); });
            commands = valid;
        }
    }
    put(0x1035, "GetQuestVariable", 2, 0x068cb120);
    reject([&] { Reader::fromGame(image); });
}
} // namespace

int main() {
    checkTable();
    checkSavedSwitch();
    checkReads();
    checkTargets();
    checkResults();
}
