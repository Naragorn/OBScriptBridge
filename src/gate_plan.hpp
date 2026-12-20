#pragma once
#include "world_plan.hpp"
#include <array>
#include <numbers>
#include <span>

namespace bridge::gate {
struct Pose {
    float pitch, roll, yaw, x, y, z;
};
using Plan = std::array<Pose, 8>;

namespace detail {
// Recognize only the single keyed side room and its two straight diggers.
// The world anchor has already checked bounds, ordering, room shape and links.
struct Passage {
    const world::Tile *door = nullptr, *plate = nullptr, *junction = nullptr;
    const world::Tile *lock = nullptr, *button = nullptr, *branch = nullptr;
    const world::Tile *west = nullptr, *north = nullptr, *start = nullptr;

    static void take(const world::Tile *&slot, const world::Tile &tile) {
        require(!slot, "duplicate gate landmark");
        slot = &tile;
    }

    void add(const world::Tile &t, int material) {
        if (t.terrain & 2048) {
            require(!t.event || t.event == 40 || (t.event >= 16 && t.event <= 19),
                    "unexpected event inside room");
            if (t.terrain == 2244)
                take(door, t);
            return;
        }
        switch (t.terrain) {
        case 5:
            require(!t.event || t.event == 39, "unexpected vertical event");
            if (t.event)
                take(plate, t);
            return;
        case 10:
            if (t.event == 37)
                take(lock, t);
            else if (t.event == material)
                take(button, t);
            else
                require(!t.event, "unexpected gate material or event");
            return;
        case 2:
        case 4:
            require(t.event == 4, "missing red teleporter");
            take(t.terrain == 2 ? west : north, t);
            return;
        case 14:
        case 13:
        case 1:
            require(!t.event, "obstructed junction or start");
            take(t.terrain == 14 ? junction : t.terrain == 13 ? branch : start, t);
            return;
        default:
            throw Error("unsupported gate passage");
        }
    }

    void validate() const {
        require(door && plate && junction && lock && button && branch && west && north && start,
                "incomplete gate passage");
        require(door->x == plate->x && door->y + 1 == plate->y && plate->x == junction->x &&
                    plate->y + 1 == junction->y,
                "plate must connect the door and junction");
        require(west->x < lock->x && lock->x + 1 == button->x && button->x < junction->x &&
                    west->y == junction->y && lock->y == junction->y && button->y == junction->y,
                "wrong gate or switch approach");
        require(branch->x > junction->x && branch->y == junction->y && start->x == branch->x &&
                    north->x == branch->x && start->y < branch->y && branch->y < north->y,
                "unexpected digger endpoints");
    }
};
} // namespace detail

inline Plan plan(std::span<const world::Tile> cells, Word material) {
    require(material == 43 || material == 44, "expected silver or gold keyhole");
    const auto anchor = world::detail::anchor(cells);
    detail::Passage path;
    for (const auto &t : cells)
        path.add(t, static_cast<int>(material));
    path.validate();

    auto x = [&](const world::Tile *t) { return 1024.f + 512.f * (t->x - anchor.x); };
    auto y = [&](const world::Tile *t) { return 1024.f + 512.f * (t->y - anchor.y); };
    constexpr float south = std::numbers::pi_v<float>, quarter = south / 2;
    const float gx = x(path.lock), sx = x(path.button), py = y(path.plate);
    const float px = x(path.plate), ty = y(path.junction);

    // Upright ARGate01 at 0.86 scale (000C6922), plate (00085640).
    // The test switch faces -Y on the north wall. Last three are headings.
    return {{
        {0, 0, south, gx, ty, 2122},
        {0, 0, quarter, sx, ty + 88, 2152},
        {0, 0, 0, px, py, 2025},
        {0, 0, quarter, px, py - 256, 2122},
        {0, 0, quarter, px, py + 256, 2122},
        {0, 0, south, px, ty, 2096},
        {0, 0, 0, sx, ty, 2096},
        {0, 0, quarter * 3, sx, ty, 2096},
    }};
}
} // namespace bridge::gate
