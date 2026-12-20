#pragma once
#include "vm.hpp"
#include <algorithm>
#include <bit>
#include <numbers>
#include <vector>

namespace bridge::world {
struct Tile {
    int x, y, terrain, height, event;
};
struct Piece {
    std::uint32_t base;
    float x, y, z, yaw;
};

namespace detail {
constexpr int keyed = 2048, doorway = keyed + 196;
constexpr int size = 30, stride = size + 2;
constexpr Word floor = 0x28e57, wall = 0x28d17, corner = 0x2d3b0, arch = 0x2d5d6;
constexpr Word hall = 0x2e4ed, tee = 0x2d4d5, cap = 0x1c088, light = 0x1c615;

// A one-cell border of zeroes rejects any passage leading off the map.
struct Links {
    std::array<unsigned char, stride * stride> masks{};
    static int index(int x, int y) { return (x + 1) * stride + y + 1; }

    void validate(int start, int passages) {
        constexpr std::array steps{1, stride, -1, -stride};
        constexpr int visited = 16;
        std::array<int, size * size> queue;
        queue[0] = start;
        masks[start] = visited | 1; // The room's +Y doorway is the first open edge.
        int count = 1;
        for (int i = 0; i < count; ++i) {
            const int here = queue[i];
            for (int d = 0; d < 4; ++d) {
                if (!(masks[here] & (1 << d)))
                    continue;
                const int next = here + steps[d];
                require(masks[next] & (1 << ((d + 2) % 4)), "unpaired passage");
                if (!(masks[next] & visited)) {
                    masks[next] |= visited;
                    queue[count++] = next;
                }
            }
        }
        require(count == passages + 1, "disconnected passage");
    }
};

inline Point anchor(std::span<const Tile> cells) {
    require(!cells.empty() && cells.size() <= size * size, "invalid world size");
    Links links;
    Point exit{-1, -1};
    int left = size, bottom = size, right = -1, top = -1;
    int previous = -1, room = 0;
    for (auto t : cells) {
        require(t.x >= 0 && t.x < size && t.y >= 0 && t.y < size, "invalid world coordinates");
        const int index = Links::index(t.x, t.y);
        require(index > previous, "duplicate or unordered world tile");
        previous = index;
        require(t.height == 0, "uneven world");
        if (!(t.terrain & keyed)) {
            require(t.terrain > 0 && t.terrain < 15, "invalid passage mask");
            links.masks[index] = static_cast<unsigned char>(t.terrain);
            continue;
        }
        ++room;
        left = std::min(left, t.x);
        right = std::max(right, t.x);
        bottom = std::min(bottom, t.y);
        top = std::max(top, t.y);
        if (t.terrain == doorway) {
            require(exit.x == -1, "multiple room exits");
            exit = {t.x, t.y};
        }
    }
    require(left < exit.x && exit.x < right && exit.y == top && top - bottom >= 2,
            "missing or misplaced room exit");
    require(room == (right - left + 1) * (top - bottom + 1), "incomplete room");
    for (auto t : cells) {
        if (!(t.terrain & keyed) || t.terrain == doorway)
            continue;
        // The four room quadrants intersect at the corners.
        const int column = t.x == left ? 96 : t.x == right ? 144 : 240;
        const int row = t.y == bottom ? 48 : t.y == top ? 192 : 240;
        require(t.terrain == (keyed | (column & row)), "invalid room mask");
    }
    links.validate(Links::index(exit.x, exit.y), static_cast<int>(cells.size()) - room);
    // Keep the spawn on an interior floor even when the room is shallower than six tiles.
    return {exit.x, std::max(bottom + 1, top - 4)};
}

struct Model {
    Word base;
    int turns = 0, dx = 0, dy = 0;
};
inline Model roomModel(int mask) {
    switch (mask) {
    case 240:
        return {floor};
    case 96:
        return {wall};
    case 192:
        return {wall, 1};
    case 144:
        return {wall, 2};
    case 48:
        return {wall, 3};
    case 64:
        return {corner, 0, 0, -64};
    case 128:
        return {corner, 1, -64, 0};
    case 16:
        return {corner, 2, 0, 64};
    case 32:
        return {corner, 3, 64, 0};
    case 196:
        return {arch, 1};
    default:
        throw Error("unsupported room tile");
    }
}

inline void append(std::vector<Piece> &parts, int mask, int x, int y) {
    auto add = [&](Model model, int dz = 0) {
        parts.push_back({model.base, static_cast<float>(x + model.dx),
                         static_cast<float>(y + model.dy), static_cast<float>(2048 + dz),
                         model.turns * std::numbers::pi_v<float> / 2});
    };
    if (mask & keyed) {
        const auto model = roomModel(mask ^ keyed);
        add(model);
        if (model.base == floor)
            add({light}, 205);
        return;
    }
    // A cap faces away from the single open edge. A T faces away from the missing edge.
    const auto edges = static_cast<unsigned>(mask);
    if (std::has_single_bit(edges)) {
        const int turn = std::countr_zero(edges);
        add({hall, turn % 2});
        constexpr std::array dx{0, -256, 0, 256}, dy{-256, 0, 256, 0};
        add({cap, turn, dx[turn], dy[turn]});
    } else if (std::popcount(edges) == 3) {
        add({tee, std::countr_zero(15u ^ edges)});
    } else {
        require(mask == 5 || mask == 10, "unsupported passage bend");
        add({hall, mask == 10 ? 1 : 0});
    }
    add({light}, 160);
}
} // namespace detail

inline std::vector<Piece> plan(std::span<const Tile> cells) {
    const auto origin = detail::anchor(cells);
    std::vector<Piece> parts;
    parts.reserve(cells.size() * 3);
    for (auto t : cells)
        detail::append(parts, t.terrain, 1024 + (t.x - origin.x) * 512,
                       1024 + (t.y - origin.y) * 512);
    return parts;
}
} // namespace bridge::world
