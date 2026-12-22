#include "gate_state.hpp"
#include <cassert>
#include <map>
#include <string>

using namespace bridge;
struct Inputs {
    std::map<std::pair<Word, Word>, int> values;
    int count(Word id) const { return values.at({id, 0}); }
    int variable(Word id, Word slot) const { return values.at({id, slot}); }
};
int main() {
    constexpr Word a = 0x17000000;
    Inputs in;
    auto index = 1;
    auto add = [&](Word id, Word slot) {
        in.values.emplace(std::make_pair(a + id, slot), index++);
    };
    add(0xf40, 0);
    add(0xf41, 0);
    for (auto slot : {1, 2, 3})
        add(0xf32, slot);
    add(0xf31, 2);
    add(0xf33, 10);
    add(0xf34, 2);
    add(0xf35, 3);
    for (auto slot : {6, 7, 5})
        add(0xf33, slot);
    add(0xf3a, 1);
    add(0xf3b, 1);
    for (auto slot : {1, 2, 3})
        add(0xf39, slot);
    assert(gate::snapshot(in, a + 0xed3, 44) == " 1 2 3 4 5 6 7 8 9 10 11 12 13 14");
    assert(gate::snapshot(in, a + 0xed3, 43) == " 1 2 15 16 17 6 7 8 9 10 11 12 13 14");
    add(0xf42, 0);
    add(0xf43, 0);
    assert(gate::snapshot(in, a + 0xed3, 44, 4) == " 1 2 3 4 5 6 7 8 9 10 11 12 13 14 18 19");
    for (auto material : {37, 39, 41, 42, 45}) {
        try {
            gate::snapshot(in, a + 0xed3, material);
            assert(false);
        } catch (const Error &) {
        }
    }
}
