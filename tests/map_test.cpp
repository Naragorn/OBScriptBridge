#include "arrays.hpp"
#include <cassert>
using namespace bridge;
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("invalid map operation accepted");
}
int main() {
    Arrays a;
    auto packed = a.construct(), tiles = a.constructMap(), angles = a.constructMap();
    assert(a.numeric(tiles).empty() && !a.hasKey(tiles, 1));
    a.putKey(tiles, 1, 0);
    a.putKey(tiles, 1028, 29);
    a.putKey(angles, 1, 90);
    assert(a.hasKey(tiles, 1) && !a.hasKey(tiles, 2));
    assert(a.numeric(tiles).at(1) == 0 && a.numeric(angles).at(1) == 90);
    assert(a.numeric(tiles).at(1028) == 29 && a.numeric(tiles).size() == 2);
    a.putKey(tiles, 1028, 7);
    assert(a.numeric(tiles).at(1028) == 7 && a.numeric(tiles).size() == 2);
    reject([&] { a.putKey(packed, 2, 4); });
    reject([&] { a.resize(tiles, 1, 0); });
    reject([&] { a.append(tiles, 0, packed); });
    reject([&] { a.append(packed, 0, angles); });
    reject([&] { a.numeric(0); });
}
