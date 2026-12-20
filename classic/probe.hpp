#pragma once
struct Case {
    int x, y;
    unsigned direction, side, map, events, expected, nested;
};
static_assert(sizeof(Case) == 32);
inline bool valid(const Case &c) {
    unsigned d = c.direction, n = c.side;
    return n >= 1 && n <= 5 && ((c.map | c.events) >> (n * n)) == 0 &&
           (d == 0 || d == 1 || d == 2 || d == 4 || d == 8) && c.expected <= 1 && c.nested <= 2;
}
inline unsigned blocked(unsigned mask, unsigned x, unsigned y, unsigned n) {
    return (mask >> (x * n + y)) & 1;
}
template <class F> bool hold(double *a, double *b, F callback) {
    if (!a || !b || a == b)
        return false;
    struct Restore {
        double *p, *q, x, y;
        ~Restore() {
            *p = x;
            *q = y;
        }
    } restore{a, b, *a, *b};
    return callback();
}
