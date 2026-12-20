#include "arrays.hpp"
#include <cassert>
using namespace bridge;

template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("invalid packed operation accepted");
}

int main() {
    Arrays arrays;
    auto root = arrays.construct(), row = arrays.construct(), other = arrays.construct();
    assert(arrays.packedSize(0) == -1 && arrays.packedSize(root) == 0);
    reject([&] { arrays.append(root, 1, row); });
    reject([&] { arrays.append(root, 0, root); });
    arrays.append(root, 0, row);
    arrays.append(root, 1, other);
    assert(arrays.packedSize(root) == 2 && arrays.row(root, 0) == row);
    arrays.resize(row, 2, 4);
    arrays.put(row, 0, 7);
    arrays.resize(row, 3, 5);
    assert(arrays.get(row, 0) == 7 && arrays.get(row, 1) == 4 && arrays.get(row, 2) == 5);
    arrays.resize(row, 1, 0);
    assert(arrays.packedSize(row) == 1 && arrays.packedSize(other) == 0);
    reject([&] { arrays.put(row, -1, 1); });
    reject([&] { arrays.resize(row, 31, 0); });
    reject([&] { arrays.resize(root, 1, 0); });
    reject([&] { arrays.append(row, 0, other); });
    reject([&] { arrays.append(root, 0, other); });
    reject([&] { arrays.put(root, 1, 0); });
}
