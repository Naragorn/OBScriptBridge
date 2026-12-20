#pragma once
#include "vm.hpp"
#include <algorithm>
#include <bit>
#include <cmath>
#include <limits>

namespace bridge::chain {
// Classic Set converts at the destination. The keyhole ratings are squared
// before normalization and can exceed 16 bits even on the default settings.
inline int localInteger(double value) {
    require(value >= std::numeric_limits<std::int32_t>::min() &&
                value <= std::numeric_limits<std::int32_t>::max(),
            "integer local out of range");
    return static_cast<std::int32_t>(value);
}
inline double real(Reader &in) {
    std::uint64_t bits = in.u32();
    bits |= static_cast<std::uint64_t>(in.u32()) << 32;
    auto n = std::bit_cast<double>(bits);
    require(std::isfinite(n), "invalid literal");
    return n;
}
inline double decimal(Reader &in) {
    auto digits = [&] {
        Word n = 0, base = 1;
        while (in.more() && in.tail.front() >= '0' && in.tail.front() <= '9') {
            require(base < 1000000000, "numeric token too long");
            n = n * 10 + in.byte() - '0';
            base *= 10;
        }
        require(base > 1, "missing digits");
        return std::pair{n, base};
    };
    double n = digits().first;
    if (in.more() && in.tail.front() == '.') {
        in.expect('.');
        auto [fraction, scale] = digits();
        n += static_cast<double>(fraction) / scale;
    }
    return n;
}
inline double rangeDraw(double min, double max, double fraction) {
    require(fraction >= 0 && fraction < 1, "invalid Rand fraction");
    for (double n : {min, max})
        require(std::abs(n) <= std::numeric_limits<float>::max(), "invalid Rand bound");
    float lo = static_cast<float>(min), hi = static_cast<float>(max);
    if (hi < lo)
        std::swap(hi, lo);
    const float range = hi - lo;
    require(std::isfinite(range), "Rand range overflow");
    return lo + fraction * range;
}
inline double classic(Word op, double a, double b, Reader &in) {
    switch (op) {
    case '=':
        in.expect('=');
        return a == b;
    case '!':
        in.expect('=');
        return a != b;
    case '&':
        in.expect('&');
        return a && b;
    case '|':
        in.expect('|');
        return a || b;
    case '*':
        return a * b;
    case '/':
        require(b != 0, "division by zero");
        return a / b;
    case '<':
    case '>':
        if (in.more() && in.tail.front() == '=') {
            in.expect('=');
            return op == '<' ? a <= b : a >= b;
        }
        return op == '<' ? a < b : a > b;
    case '+':
        return a + b;
    case '-':
        return a - b;
    default:
        throw Error("unsupported classic operator");
    }
}
} // namespace bridge::chain
