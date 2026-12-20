#pragma once
#include "arrays.hpp"
#include "generator_slots.hpp"
#include <algorithm>
namespace bridge {
class HostSlots final : public QuestSlots {
    std::array<double, generator::slots.size()> locals{};
    static std::size_t index(Word slot) {
        auto it = std::find(generator::slots.begin(), generator::slots.end(), slot);
        require(it != generator::slots.end(), "bad slot");
        return it - generator::slots.begin();
    }

  public:
    Word id() const override { return 0x0e000ed3; }
    double read(Word slot) const override { return locals[index(slot)]; }
    void write(Word slot, double value) override { locals[index(slot)] = value; }
};
} // namespace bridge
