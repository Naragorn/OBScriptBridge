#include "storage.hpp"
#include "native_fields.hpp"
#include <charconv>
#include <cstring>

namespace bridge::native {
namespace {
constexpr Word changeScript = 1u << 27;
constexpr Word count = static_cast<Word>(persistence::Image{}.size());
using Records = std::array<void *, count>;
Records collect(void *node, bool definition) {
    Records result{};
    for (Word i = 0; i < count; ++i) {
        auto *entry = pointer(node, 0);
        auto id = field<Word>(entry, 0);
        require(id >= 1 && id <= count && !result[id - 1], "invalid or duplicate storage ID");
        require(field<unsigned char>(entry, 0x10) == 0, "invalid storage type");
        if (definition) {
            char name[16] = {'v'};
            auto end = std::to_chars(name + 1, name + 15, id);
            require(end.ec == std::errc{} && named(pointer(entry, 0x18), name),
                    "wrong storage name");
        }
        result[id - 1] = entry;
        node = pointer(node, 8);
    }
    require(!node, "unexpected storage variables");
    return result;
}
} // namespace

Storage::Storage(Word primary, Lookup find, AddChange notify)
    : id(primary + 2), lookup(find), mark(notify) {
    require(lookup && mark && (primary & 0xffffff) == 0xed3 && (primary >> 24) > 0 &&
                (primary >> 24) < 255,
            "invalid bridge quest");
}

Storage Storage::fromGame(std::uintptr_t base, Word primary) {
    // See PHASE3.md for the two sources behind the virtual method and change bit.
    require(base != 0, "missing game module");
    auto find = reinterpret_cast<Lookup>(base + 0x066114b0);
    auto *quest = find(primary + 2);
    checkForm(quest, primary + 2, 0x3b);
    auto *table = pointer(quest, 0);
    auto notify = field<AddChange>(table, 0x10 * sizeof(void *));
    require(reinterpret_cast<std::uintptr_t>(table) == base + 0x086352f0 &&
                reinterpret_cast<std::uintptr_t>(notify) == base + 0x06610450,
            "unexpected storage quest dispatch");
    return {primary, find, notify};
}

Storage::Fields Storage::inspect() const {
    void *quest = lookup(id), *script = lookup(id + 1);
    checkForm(quest, id, 0x3b);
    checkForm(script, id + 1, 0x0d);
    require(named(pointer(quest, 0xc0), "OBScriptBridgeStorage") && pointer(quest, 0x38) == script,
            "wrong storage quest");
    require(field<Word>(script, 0x34) == 0 && field<Word>(script, 0x38) == 4 &&
                field<Word>(script, 0x3c) == count && field<unsigned char>(script, 0x40) == 1 &&
                field<Word>(pointer(script, 0x50), 0) == 0x1d,
            "wrong storage script");
    void *locals = pointer(quest, 0xb0);
    require(pointer(locals, 0) == script, "storage owner changed");
    const auto defs = collect(static_cast<char *>(script) + 0x78, true);
    auto rows = collect(pointer(locals, 0x18), false);
    for (Word i = 0; i < count; ++i)
        require(defs[i] != rows[i], "template used as save storage");
    return {quest, rows};
}
persistence::Image Storage::read() const {
    const auto fields = inspect();
    persistence::Image result{};
    for (Word i = 0; i < count; ++i)
        result[i] = field<double>(fields.values[i], 8);
    return result;
}
void Storage::replace(const persistence::Image &values) {
    persistence::validate(values);
    // Finish all validation before the first write. This is a synchronous
    // game-thread transaction. Let TESQuest serialize the numeric values.
    const auto fields = inspect();
    for (Word i = 0; i < count; ++i)
        std::memcpy(static_cast<char *>(fields.values[i]) + 8, &values[i], sizeof(double));
    mark(fields.quest, changeScript);
}
} // namespace bridge::native
