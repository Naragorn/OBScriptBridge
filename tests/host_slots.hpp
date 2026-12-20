#pragma once
#include "arrays.hpp"
#include "rooms_slots.hpp"
#include <algorithm>
namespace bridge {
class HostSlots final : public QuestSlots {
    std::array<double, rooms::slots.size()> locals{};
    static std::size_t index(Word slot) {
        auto it = std::find(rooms::slots.begin(), rooms::slots.end(), slot);
        require(it != rooms::slots.end(), "bad slot");
        return it - rooms::slots.begin();
    }

  public:
    Word id() const override { return 0x0e000ed3; }
    double read(Word slot) const override { return locals[index(slot)]; }
    void write(Word slot, double value) override { locals[index(slot)] = value; }
};
} // namespace bridge
