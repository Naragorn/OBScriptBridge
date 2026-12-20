#pragma once
#include "arrays.hpp"
#include "chain_slots.hpp"
#include <algorithm>
namespace bridge {
class HostSlots final : public QuestSlots {
    std::array<double, chain::slots.size()> locals{};
    static std::size_t index(Word slot) {
        auto it = std::find(chain::slots.begin(), chain::slots.end(), slot);
        require(it != chain::slots.end(), "bad slot");
        return it - chain::slots.begin();
    }

  public:
    Word id() const override { return 0x0e000ed3; }
    double read(Word slot) const override { return locals[index(slot)]; }
    void write(Word slot, double value) override { locals[index(slot)] = value; }
};
} // namespace bridge
