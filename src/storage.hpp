#pragma once
#include "persistence.hpp"
#include "quest_native.hpp"

namespace bridge::native {
using AddChange = void (*)(void *, Word);
// Resolve both forms and both lists anew. No pointer to a live local may
// survive Revert, which can replace the entire list.
class Storage {
    Word id;
    Lookup lookup;
    AddChange mark;
    struct Fields {
        void *quest;
        std::array<void *, persistence::Image{}.size()> values{};
    };
    Fields inspect() const;

  public:
    Storage(Word primary, Lookup find, AddChange notify);
    static Storage fromGame(std::uintptr_t base, Word primary);
    persistence::Image read() const;
    void replace(const persistence::Image &values);
};
} // namespace bridge::native
