#pragma once
#include "arrays.hpp"

namespace bridge {
class HostSlots final : public QuestSlots {
    double map = 0, events = 0;

  public:
    Word id() const override { return 0x0e000ed3; }
    double read(Word slot) const override {
        require(slot == 1465 || slot == 1694, "bad slot");
        return slot == 1465 ? map : events;
    }
    void write(Word slot, double value) override {
        require(slot == 1465 || slot == 1694, "bad slot");
        (slot == 1465 ? map : events) = value;
    }
};
} // namespace bridge
