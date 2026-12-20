#pragma once
#include "vm.hpp"
#include <cmath>
#include <map>
#include <vector>

namespace bridge {
struct InvalidHandle : Error {
    using Error::Error;
};
struct QuestSlots {
    virtual Word id() const = 0;
    virtual double read(Word slot) const = 0;
    virtual void write(Word slot, double value) = 0;

  protected:
    ~QuestSlots() = default;
};

// Every row and its parent have separate array IDs. The registry owns them
// until the quest's references have been restored at the end of the callback.
class Arrays {
    struct Entry {
        std::vector<Word> children;
        std::vector<double> numbers;
        Word mapIndex{};
    };
    std::vector<Entry> entries;
    std::vector<std::map<int, int>> maps;
    const Entry &lookup(Word id) const {
        if (!id || id > entries.size())
            throw InvalidHandle("unknown array ID");
        return entries[id - 1];
    }

  public:
    Word construct() {
        require(entries.size() < 256, "array capacity");
        entries.emplace_back();
        return static_cast<Word>(entries.size());
    }
    Word constructMap() {
        auto id = construct();
        maps.emplace_back();
        entries[id - 1].mapIndex = static_cast<Word>(maps.size());
        return id;
    }
    bool isMap(Word id) const { return lookup(id).mapIndex != 0; }
    const std::map<int, int> &numeric(Word id) const {
        auto key = lookup(id).mapIndex;
        require(key, "expected numeric map");
        return maps[key - 1];
    }
    bool hasKey(Word id, int key) const { return numeric(id).contains(key); }
    void putKey(Word id, int key, int value) {
        auto index = lookup(id).mapIndex;
        require(index, "expected numeric map");
        maps[index - 1].insert_or_assign(key, value);
    }
    int packedSize(Word id) const {
        if (!id || id > entries.size())
            return -1;
        const auto &entry = lookup(id);
        require(!entry.mapIndex, "expected packed array");
        return static_cast<int>(entry.children.size() + entry.numbers.size());
    }
    // Only the append form of packed child assignment is needed by this initializer.
    void append(Word parent, int key, Word child) {
        const auto &entry = lookup(parent);
        require(!entry.mapIndex && !isMap(child) && parent != child &&
                    lookup(child).children.empty() && entry.numbers.empty() && key >= 0 &&
                    key < 30 && static_cast<Word>(key) == entry.children.size(),
                "invalid child append");
        entries[parent - 1].children.push_back(child);
    }
    void resize(Word row, int length, double pad) {
        require(!isMap(row) && lookup(row).children.empty() && length >= 0 && length <= 30 &&
                    std::isfinite(pad),
                "invalid numeric resize");
        entries[row - 1].numbers.resize(length, pad);
    }
    void put(Word row, int key, double value) {
        require(key >= 0 && static_cast<Word>(key) < lookup(row).numbers.size() &&
                    std::isfinite(value),
                "bad cell");
        entries[row - 1].numbers[key] = value;
    }
    Word create(Word size) {
        require(size && size <= 30 && entries.size() + size + 1 <= 256, "array capacity");
        auto root = construct();
        for (Word i = 0; i < size; ++i) {
            auto child = construct();
            append(root, static_cast<int>(i), child);
            resize(child, static_cast<int>(size), 0);
        }
        return root;
    }
    Word size(Word id) const {
        const auto &v = lookup(id).children;
        require(!v.empty(), "not a nested array");
        return static_cast<Word>(v.size());
    }
    Word row(Word id, int index) const {
        require(index >= 0 && static_cast<Word>(index) < size(id), "bad row index");
        return lookup(id).children[index];
    }
    double get(Word id, int index) const {
        const auto &v = lookup(id).numbers;
        require(index >= 0 && static_cast<Word>(index) < v.size(), "bad cell index");
        return v[index];
    }
    void set(Word id, int x, int y, double value) { put(row(id, x), y, value); }
};

struct Reads {
    Word map = 0, events = 0;
};
class QuestArrays {
    const Pair &pair;
    QuestSlots &slots;
    void assign(Word slot, Word handle) {
        if (!handle || slots.read(slot) != handle)
            slots.write(slot, handle);
        require(slots.read(slot) == handle, "quest write mismatch");
    }
    void restore() {
        // Attempt both restorations even if the first write or readback failed.
        try {
            assign(pair.map, 0);
        } catch (...) {
            assign(pair.events, 0);
            throw;
        }
        assign(pair.events, 0);
    }

  public:
    const Arrays &arrays;
    Reads reads;
    QuestArrays(const Pair &p, QuestSlots &s, const Arrays &a) : pair(p), slots(s), arrays(a) {
        require(pair.quest == 0x01000ed3 && (slots.id() & 0xffffff) == (pair.quest & 0xffffff) &&
                    (slots.id() >> 24) > 0 && (slots.id() >> 24) < 255 && pair.map == 1465 &&
                    pair.events == 1694,
                "quest mapping");
    }
    Word resolve(Word slot) {
        require(slot == pair.map || slot == pair.events, "unbound quest slot");
        ++(slot == pair.map ? reads.map : reads.events);
        double value = slots.read(slot);
        if (!(value >= 1 && value <= 0xffffffffu && value == static_cast<Word>(value)))
            throw InvalidHandle("invalid quest array ID");
        Word handle = static_cast<Word>(value);
        arrays.size(handle);
        return handle;
    }
    void bind(Word map, Word events) {
        assign(pair.map, map);
        assign(pair.events, events);
    }
    template <class F> void transaction(F work) {
        require(slots.read(pair.map) == 0 && slots.read(pair.events) == 0,
                "test quest already in use");
        try {
            work();
        } catch (...) {
            restore();
            throw;
        }
        restore();
    }
};
} // namespace bridge
