#ifdef NDEBUG
#error Tests require assertions
#endif
#include "host_slots.hpp"
#include "persistence.hpp"
#include <cassert>
#include <limits>
#include <stdexcept>

using namespace bridge;
using namespace bridge::persistence;

template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw std::runtime_error("accepted invalid snapshot");
}

void validateImages() {
    Arrays source;
    auto a = source.create(30);
    auto b = source.create(30);
    source.set(a, 28, 29, 7.5);
    source.set(b, 29, 29, -2.25);
    source.set(a, 0, 1, -0.0);
    Image data = capture(source, {a, b});
    assert(!empty(data));
    assert(empty(Image{}));
    reject([] { validate(Image{}); });
    for (auto index : {0u, 1u, 2u, 3u, 4u, 5u, 6u, 909u, 1805u}) {
        auto changed = data;
        changed.at(index) += 1;
        reject([&] { validate(changed); });
    }
    for (double n :
         {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
        auto changed = data;
        changed.back() = n;
        reject([&] { validate(changed); });
    }
    Arrays destination;
    destination.create(3);
    auto ids = restore(data, destination);
    assert(ids.map != a && ids.events != b);
    assert(destination.get(destination.row(ids.map, 28), 29) == 7.5);
    assert(destination.get(destination.row(ids.events, 29), 29) == -2.25);
    assert(capture(destination, ids) == data);
    auto aliased = restore(capture(source, {b, b}), destination);
    assert(aliased.map == aliased.events);
    auto little = source.create(1);
    auto different = restore(capture(source, {little, b}), destination);
    assert(destination.size(different.map) == 1 && destination.size(different.events) == 30);
    reject([&] { capture(source, {0, a}); });
    reject([&] { capture(source, {source.row(a, 0), b}); });
}
void fullGrid() {
    Arrays a;
    auto terrain = a.create(30), events = a.create(30);
    for (int x = 0; x < 30; ++x)
        for (int y = 0; y < 30; ++y) {
            a.set(terrain, x, y, 0.125 + x * 30 + y);
            a.set(events, x, y, -0.75 - x * 30 - y);
        }
    auto full = capture(a, {terrain, events});
    Arrays b;
    auto ids = restore(full, b);
    assert(capture(b, ids) == full);
    assert(b.get(b.row(ids.events, 29), 29) == -899.75);
}
int main() {
    validateImages();
    fullGrid();
}
