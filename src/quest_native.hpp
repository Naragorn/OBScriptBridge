#pragma once
#include "arrays.hpp"
#include "rooms_slots.hpp"
#include <iosfwd>

namespace bridge {
namespace native {
using Lookup = void *(*)(Word);
inline Lookup lookupForBuild(std::uintptr_t base) {
    require(base, "missing executable");
    return reinterpret_cast<Lookup>(base + 0x066114b0);
}
using Condition = bool (*)(void *, void *, void *, double *);

// Borrows the engine-owned slots for one synchronous operation.
class Binding {
    Word form{};
    void *quest{}, *script{}, *locals{}, *head{};
    std::array<void *, rooms::slots.size()> slots{};
    std::size_t count{};
    Condition condition{};
    Binding() = default;
    void *record(Word slot) const;

  public:
    static Binding discover(void *handler, Lookup lookup, Condition readVariable);
    Word id() const { return form; }
    double read(Word slot) const;
    void write(Word slot, double value);
};
} // namespace native

class NativeQuest final : public QuestSlots {
    native::Binding binding;

  public:
    explicit NativeQuest(std::uintptr_t base, std::ostream &log);
    Word id() const override { return binding.id(); }
    double read(Word slot) const override { return binding.read(slot); }
    void write(Word slot, double value) override { binding.write(slot, value); }
};
} // namespace bridge
