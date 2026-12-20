#include "gate_plan.hpp"
#include <algorithm>
#include <cassert>
#include <limits>
#include <numbers>
#include <vector>

namespace {
using bridge::gate::Pose;
using bridge::world::Tile;
using Grid = std::vector<Tile>;

// The two original diggers leave a westward branch and a single south room.
Grid sample(int seed) {
    const bool gold = seed == 1871;
    const int left = gold ? 4 : 1, right = gold ? 8 : 6, bottom = gold ? 21 : 22;
    const int door = gold ? 5 : 4;
    Grid cells;
    for (int x = left; x <= right; ++x) {
        const int horizontal = x == left ? 96 : x == right ? 144 : 240;
        for (int y = bottom; y <= 26; ++y) {
            const int vertical = y == bottom ? 48 : y == 26 ? 192 : 240;
            const int mask = x == door && y == 26 ? 196 : horizontal & vertical;
            cells.push_back({x, y, mask + 2048, 0, 0});
        }
    }
    cells.push_back({door, 27, 5, 0, 39});
    for (int x = 0; x < 15; ++x) {
        const int event = x == 0 ? 4 : x == door - 2 ? 37 : x == door - 1 ? (gold ? 44 : 43) : 0;
        cells.push_back({x, 28, x == 0 ? 2 : x == door ? 14 : 10, 0, event});
    }
    for (int y = 23; y <= 29; ++y)
        cells.push_back({15, y, y == 23 ? 1 : y == 28 ? 13 : y == 29 ? 4 : 5, 0, y == 29 ? 4 : 0});
    std::sort(cells.begin(), cells.end(),
              [](const Tile &a, const Tile &b) { return a.x * 30 + a.y < b.x * 30 + b.y; });
    return cells;
}

Tile &at(Grid &cells, int x, int y) {
    auto found =
        std::find_if(cells.begin(), cells.end(), [&](Tile t) { return t.x == x && t.y == y; });
    assert(found != cells.end());
    return *found;
}

void expect(Pose pose, float x, float y, float z, int turns) {
    assert(pose.x == x && pose.y == y && pose.z == z);
    assert(pose.pitch == 0 && pose.roll == 0 && pose.yaw == turns * std::numbers::pi_v<float> / 2);
}

void seeded(int seed, bridge::Word material, float y) {
    auto cells = sample(seed);
    at(cells, 5, 24).event = 17;
    at(cells, 4, 22).event = 40;
    const auto plan = bridge::gate::plan(cells, material);
    expect(plan[0], 0, y, 2122, 2);
    expect(plan[1], 512, y + 88, 2152, 1);
    expect(plan[2], 1024, y - 512, 2025, 0);
    expect(plan[3], 1024, y - 768, 2122, 1);
    expect(plan[4], 1024, y - 256, 2122, 1);
    expect(plan[5], 1024, y, 2096, 2);
    expect(plan[6], 512, y, 2096, 0);
    expect(plan[7], 512, y, 2096, 3);

    // Reindexing the entire grid must not change any in-cell position.
    for (auto &cell : cells) {
        cell.x += 3;
        cell.y -= 7;
    }
    const auto moved = bridge::gate::plan(cells, material);
    for (std::size_t i = 0; i < plan.size(); ++i)
        assert(moved[i].x == plan[i].x && moved[i].y == plan[i].y && moved[i].z == plan[i].z &&
               moved[i].yaw == plan[i].yaw);
}

void reject(const Grid &cells, bridge::Word material = 44) {
    try {
        bridge::gate::plan(cells, material);
        assert(false);
    } catch (const bridge::Error &) {
    }
}

void refusals() {
    const auto original = sample(1871);
    reject({});
    reject(original, 43);
    reject(sample(66468), 44);
    reject(original, 0xffffffffu);
    for (int event : {37, 39, 43, 44, 45, 4}) {
        auto cells = original;
        at(cells, 2, 28).event = event;
        reject(cells);
    }
    for (std::size_t i = 0; i < original.size(); ++i) {
        auto cells = original;
        if (cells[i].event) {
            cells[i].event = 0;
            reject(cells);
        }
        cells.erase(cells.begin() + i);
        reject(cells);
    }
    auto cells = original;
    std::swap(at(cells, 3, 28).event, at(cells, 4, 28).event);
    reject(cells);
    cells = original;
    std::swap(at(cells, 3, 28).event, at(cells, 2, 28).event);
    reject(cells);
    cells = original;
    std::swap(at(cells, 5, 27).event, at(cells, 15, 27).event);
    reject(cells);
    cells = original;
    std::swap(at(cells, 4, 28).event, at(cells, 6, 28).event);
    reject(cells);
    cells = original;
    at(cells, 5, 28).terrain = 10;
    reject(cells);
    cells = original;
    at(cells, 5, 27).height = 1;
    reject(cells);
    cells = original;
    cells.front().x = std::numeric_limits<int>::max();
    reject(cells);
    reject(sample(1871), 42);
}
} // namespace

int main() {
    seeded(1871, 44, 4096);
    seeded(66468, 43, 3584);
    refusals();
}
