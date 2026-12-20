#ifdef NDEBUG
#error Tests require assertions
#endif
#include "host_slots.hpp"
#include "trial.hpp"
#include <cassert>
#include <fstream>
#include <iostream>

using namespace bridge;
using namespace bridge::persistence;
struct Bank {
    Image contents{};
    int changes = 0;
    Image read() const { return contents; }
    void replace(const Image &value) {
        contents = value;
        ++changes;
    }
};

template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("invalid state accepted");
}

void exercise(const Pair &pair) {
    HostSlots slots;
    Bank bank;
    auto read = [&] {
        int result = -1;
        transact(pair, slots, bank, false, [&](Session &s) { result = s.call({28, 29, 0}).value; });
        return result;
    };
    reject(read);
    assert(bank.changes == 0);
    transact(pair, slots, bank, true, [&](Session &s) {
        s.write(false, 28, 29, 7.5);
        assert(s.call({29, 29, 1}).count == 1);
    });
    Image a = bank.contents;
    assert(bank.changes == 1 && read() == 0 && bank.changes == 1);
    transact(pair, slots, bank, false, [&](Session &s) {
        assert(s.cell(false, 28, 29) == 7.5);
        s.write(false, 28, 29, 0);
        s.write(true, 29, 29, -2.25);
        assert(s.call({29, 28, 2}).value == 0);
    });
    Image b = bank.contents;
    assert(bank.changes == 2 && read() == 1 && a != b);
    bank.contents = a;
    assert(read() == 0);
    reject([&] {
        transact(pair, slots, bank, false, [&](Session &s) {
            s.write(false, 28, 29, 0);
            s.write(true, 30, 1, 1);
        });
    });
    assert(bank.contents == a && bank.changes == 2 && slots.read(1465) == 0 &&
           slots.read(1694) == 0);
    bank.contents = b;
    assert(read() == 1);
    bank.contents[6] = 0.5;
    reject([&] { transact(pair, slots, bank, true, [](Session &) {}); });
    assert(bank.changes == 2);
}

void trialCheck(const Pair &pair) {
    HostSlots slots;
    Bank bank;
    reject([&] { trialAction("edit-x"); });
    reject([&] { trialAction(""); });
    reject([&] { trial(pair, slots, bank, Action::query); });
    auto a = trial(pair, slots, bank, trialAction("edit-a"));
    assert((a == Observation{7.5, 0, 0, 1, 0, 1, 1, 2}));
    auto old = bank.contents;
    auto b = trial(pair, slots, bank, trialAction("edit-b"));
    assert((b == Observation{0, -2.25, 1, 0, 1, 2, 0, 2}));
    assert(trial(pair, slots, bank, trialAction("query")) == b);
    bank.contents = old;
    assert(trial(pair, slots, bank, Action::query) == a);
    assert(bank.changes == 2);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream input(argv[1], std::ios::binary);
    std::array<std::uint8_t, 568> raw{};
    assert(input.read(reinterpret_cast<char *>(raw.data()), raw.size()));
    exercise(parse(raw));
    trialCheck(parse(raw));
    std::cout << "Quest A/B/A and rollback passed\n";
}
