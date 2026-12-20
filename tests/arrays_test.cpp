#ifdef NDEBUG
#error These tests require assertions
#endif
#include "arrays.hpp"
#include <cassert>
#include <limits>
#include <stdexcept>
using namespace bridge;
namespace {
class TestSlots final : public QuestSlots {
  public:
    double first = 0, second = 0;
    bool fail = false, fault = false;
    Word id() const override { return 0x0e000ed3; }
    double read(Word slot) const override {
        require(slot == 1465 || slot == 1694, "bad slot");
        if (slot == 1465 && fault)
            throw Error("simulated getter failure");
        return slot == 1465 ? first : second;
    }
    void write(Word slot, double value) override {
        if (fail && value && slot == 1694)
            throw Error("simulated write failure");
        (slot == 1465 ? first : second) = value;
    }
};
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("invalid input accepted");
}
} // namespace
int main() {
    TestSlots slots;
    Arrays arrays;
    auto a = arrays.create(30);
    auto b = arrays.create(1);
    auto c = arrays.create(30);
    assert(a != c && arrays.size(a) == 30 && arrays.size(b) == 1);
    assert(arrays.row(a, 0) != arrays.row(a, 1));
    arrays.set(a, 28, 29, -2.25);
    assert(arrays.get(arrays.row(a, 28), 29) == -2.25);
    assert(arrays.get(arrays.row(a, 29), 28) == 0);
    assert(arrays.get(arrays.row(c, 28), 29) == 0);
    reject([&] { arrays.create(0); });
    reject([&] { arrays.create(31); });
    reject([&] { arrays.get(a, 0); });
    reject([&] { arrays.row(a, -1); });
    reject([&] { arrays.row(a, 30); });
    reject([&] { arrays.size(arrays.row(a, 0)); });
    reject([&] { arrays.set(a, 0, 30, 1); });
    reject([&] { arrays.set(a, 0, 0, std::numeric_limits<double>::infinity()); });
    Pair pair{0x01000ed3, 1465, 1694, {}, {}};
    QuestArrays quest(pair, slots, arrays);
    for (double value :
         {0., -1., 0.5, 4294967295., 4294967296., std::numeric_limits<double>::quiet_NaN()}) {
        slots.first = value;
        reject([&] { quest.resolve(1465); });
    }
    slots.first = 0;
    quest.transaction([&] {
        quest.bind(a, b);
        assert(quest.resolve(1465) == a && quest.resolve(1694) == b);
        slots.first = c;
        assert(quest.resolve(1465) == c);
        reject([&] { quest.resolve(1466); });
    });
    assert(slots.first == 0 && slots.second == 0);
    slots.fail = true;
    reject([&] { quest.transaction([&] { quest.bind(a, b); }); });
    assert(slots.first == 0 && slots.second == 0);
    slots.fail = false;
    reject([&] {
        quest.transaction([&] {
            quest.bind(a, b);
            throw Error("fail");
        });
    });
    assert(slots.first == 0 && slots.second == 0);
    reject([&] {
        quest.transaction([&] {
            quest.bind(a, b);
            slots.fault = true;
            throw Error("fail");
        });
    });
    assert(slots.first == 0 && slots.second == 0);
    slots.fault = false;
    slots.first = 55;
    reject([&] { quest.transaction([&] { quest.bind(a, b); }); });
    assert(slots.first == 55 && slots.second == 0);
    slots.first = 0;
    pair.quest++;
    reject([&] { QuestArrays bad(pair, slots, arrays); });
}
