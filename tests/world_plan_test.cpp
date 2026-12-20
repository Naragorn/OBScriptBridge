#include "world_plan.hpp"
#include <algorithm>
#include <cassert>
#include <limits>
#include <numbers>

namespace {
using namespace bridge::world;
using Grid = std::vector<Tile>;

void sortCells(Grid &cells) {
    std::sort(cells.begin(), cells.end(),
              [](const Tile &a, const Tile &b) { return a.x < b.x || (a.x == b.x && a.y < b.y); });
}

// Independent room masks and hallway runs from the two straight-digger probes.
Grid probe(int left, int bottom, int right, int exitX) {
    Grid cells;
    for (int x = left; x <= right; ++x) {
        const bool west = x == left;
        const bool east = x == right;
        for (int y = bottom; y <= 26; ++y) {
            int mask = west ? 96 : east ? 144 : 240;
            if (y == bottom)
                mask = west ? 32 : east ? 16 : 48;
            if (y == 26)
                mask = west ? 64 : east ? 128 : x == exitX ? 196 : 192;
            cells.push_back({x, y, 2048 + mask, 0, 0});
        }
    }
    cells.push_back({exitX, 27, 5, 0, 39});
    for (int x = 0; x < 15; ++x)
        cells.push_back({x, 28, x == 0 ? 2 : x == exitX ? 14 : 10, 0, 0});
    for (int y = 23; y <= 29; ++y)
        cells.push_back({15, y, y == 23 ? 1 : y == 28 ? 13 : y == 29 ? 4 : 5, 0, 0});
    sortCells(cells);
    return cells;
}

void expect(const std::vector<Piece> &parts, std::uint32_t base, float x, float y, float z,
            int turns = 0) {
    assert(std::count_if(parts.begin(), parts.end(), [&](const Piece &part) {
               return part.base == base && part.x == x && part.y == y && part.z == z &&
                      part.yaw == turns * std::numbers::pi_v<float> / 2;
           }) == 1);
}

void seeded() {
    const auto parts = plan(probe(4, 21, 8, 5));
    assert(parts.size() == 91);
    assert(parts[0].base == 0x2e4ed && parts[1].base == 0x1c088 && parts[2].base == 0x1c615);
    expect(parts, 0x28e57, 1024, 1024, 2048);
    expect(parts, 0x1c615, 1024, 1024, 2253);
    expect(parts, 0x2d3b0, 512, 3008, 2048);
    expect(parts, 0x2d3b0, 2496, 3072, 2048, 1);
    expect(parts, 0x2d3b0, 2560, 576, 2048, 2);
    expect(parts, 0x2d3b0, 576, 512, 2048, 3);
    expect(parts, 0x28d17, 512, 1024, 2048);
    expect(parts, 0x28d17, 2560, 1024, 2048, 2);
    expect(parts, 0x2d5d6, 1024, 3072, 2048, 1);
    expect(parts, 0x2e4ed, 1024, 3584, 2048);
    expect(parts, 0x1c615, 1024, 3584, 2208);
    expect(parts, 0x2d4d5, 1024, 4096, 2048);
    expect(parts, 0x2d4d5, 6144, 4096, 2048, 1);
    expect(parts, 0x1c088, -1792, 4096, 2048, 1);
    expect(parts, 0x1c088, 6144, 1280, 2048);
    expect(parts, 0x1c088, 6144, 4864, 2048, 2);
}

void alternate() {
    const auto parts = plan(probe(1, 22, 6, 4)); // seed 66468
    assert(parts.size() == 91);
    expect(parts, 0x28e57, 1024, 1024, 2048);
    expect(parts, 0x2d5d6, 1024, 2560, 2048, 1);
    expect(parts, 0x2d4d5, 1024, 3584, 2048);
    expect(parts, 0x2d4d5, 6656, 3584, 2048, 1);
    expect(parts, 0x1c088, -1280, 3584, 2048, 1);
}

void rotatedBranches() {
    Grid cells{{4, 4, 2080, 0, 0}, {4, 5, 2144, 0, 0}, {4, 6, 2112, 0, 0}, {5, 4, 2096, 0, 0},
               {5, 5, 2288, 0, 0}, {5, 6, 2244, 0, 0}, {6, 4, 2064, 0, 0}, {6, 5, 2192, 0, 0},
               {6, 6, 2176, 0, 0}, {5, 7, 7, 0, 0},    {5, 8, 4, 0, 0},    {6, 7, 11, 0, 0},
               {6, 8, 4, 0, 0},    {7, 7, 8, 0, 0}};
    sortCells(cells);
    const auto parts = plan(cells);
    expect(parts, 0x2d4d5, 1024, 2048, 2048, 3);
    expect(parts, 0x2d4d5, 1536, 2048, 2048, 2);
    expect(parts, 0x1c088, 2304, 2048, 2048, 3);
}

void reject(const Grid &cells) {
    try {
        plan(cells);
        assert(false);
    } catch (const bridge::Error &) {
    }
}

void invalid() {
    reject({});
    const auto valid = probe(4, 21, 8, 5);
    for (auto mask : {0, 1, 3, 5, 15, 16, -1, 2048 + 196}) {
        auto cells = valid;
        cells.front().terrain = mask;
        reject(cells);
    }
    for (std::size_t i = 0; i < valid.size(); ++i) {
        auto cells = valid;
        cells.erase(cells.begin() + i);
        reject(cells);
    }
    auto cells = valid;
    cells.front().height = -128;
    reject(cells);
    cells = valid;
    cells.front().x = std::numeric_limits<int>::min();
    reject(cells);
    cells = valid;
    cells.back().y = 30;
    reject(cells);
    cells = valid;
    std::swap(cells[0], cells[1]);
    reject(cells);
    cells[0] = cells[1];
    reject(cells);
    cells = valid;
    cells.push_back({16, 0, 2, 0, 0});
    cells.push_back({17, 0, 8, 0, 0});
    reject(cells);
    cells = valid;
    cells.front().terrain = 6;
    cells.insert(cells.begin(), {0, 27, 1, 0, 0});
    reject(cells); // Reciprocal but unsupported elbow.
    cells = valid;
    for (auto &tile : cells)
        if (tile.terrain == 2288)
            tile.terrain = 2240;
    reject(cells);
    cells = valid;
    for (auto &tile : cells)
        if (tile.terrain == 2244)
            tile.terrain = 2240;
    reject(cells);
}
} // namespace

int main() {
    seeded();
    alternate();
    rotatedBranches();
    invalid();
}
