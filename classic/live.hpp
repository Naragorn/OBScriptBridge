#pragma once

// A, B and C are separate 30x30 packed arrays. S has a single cell.
// The two numeric columns describe the only cells that can change.
struct LiveStep {
    const char *name;
    char terrain, events;
    int x, y, direction;
    double aValue, bValue;
};

inline constexpr LiveStep liveSteps[] = {
    {"clear", 'A', 'B', 28, 29, 0, 0, 0},
    {"terrain", 'A', 'B', 28, 29, 0, 7.5, 0},
    {"replace", 'C', 'B', 28, 29, 0, 7.5, 0},
    {"event", 'A', 'B', 29, 29, 0, 7.5, -2.25},
    {"replaceEvent", 'A', 'C', 29, 29, 0, 7.5, -2.25},
    {"smaller", 'S', 'B', 29, 29, 0, 7.5, -2.25},
    {"first", 'A', 'B', 29, 29, 1, 7.5, -2.25},
    {"both", 'C', 'B', 29, 29, 1, 7.5, -2.25},
    {"second", 'A', 'B', 29, 28, 2, 7.5, -2.25},
    {"both2", 'A', 'C', 29, 28, 2, 7.5, -2.25},
    {"cleared", 'A', 'B', 29, 28, 2, 0, 0},
    {"recheck", 'A', 'B', 28, 29, 0, 0, 0},
};

inline bool validGrid(unsigned n, unsigned mask) {
    return n && n <= 30 && (n <= 5 || mask == 0);
}
