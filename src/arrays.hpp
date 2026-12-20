#pragma once
#include "vm.hpp"
#include <cmath>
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
    };
    std::vector<Entry> entries;
    const Entry &lookup(Word id) const {
        if (!id || id > entries.size())
            throw InvalidHandle("unknown array ID");
        return entries[id - 1];
    }

  public:
    Word create(Word size) {
        require(size && size <= 30 && entries.size() + size + 1 <= 256, "array capacity");
        auto root = static_cast<Word>(entries.size() + 1);
        entries.emplace_back();
        for (Word i = 0; i < size; ++i) {
            entries.emplace_back().numbers.resize(size);
            entries[root - 1].children.push_back(static_cast<Word>(entries.size()));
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
    void set(Word id, int x, int y, double value) {
        Word r = row(id, x);
        require(y >= 0 && static_cast<Word>(y) < entries[r - 1].numbers.size() &&
                    std::isfinite(value),
                "bad cell");
        entries[r - 1].numbers[y] = value;
    }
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
