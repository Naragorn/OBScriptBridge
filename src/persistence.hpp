#pragma once
#include "arrays.hpp"
#include <bit>
#include <limits>

namespace bridge::persistence {
constexpr Word width = 30, cells = width * width, header = 6;
constexpr Word signature = 0x4f425341, format = 1;
using Image = std::array<double, header + 2 * cells>;
static_assert(sizeof(double) == 8 && std::numeric_limits<double>::is_iec559);
static_assert(6 + 6 + 3 + Image{}.size() * 12 < 65536);

struct Roots {
    Word map, events;
};

inline bool empty(const Image &data) {
    for (double value : data)
        if (value != 0)
            return false;
    return true;
}

// The engine drops numeric zero. Canonicalize both signs before hashing.
// FNV-1a is a consistency check for incomplete or stale local records.
inline Word checksum(const Image &data) {
    Word sum = 2166136261u;
    for (std::size_t i = 0; i < data.size(); ++i) {
        if (i == 5)
            continue;
        auto bits = std::bit_cast<std::uint64_t>(data[i] == 0 ? 0. : data[i]);
        for (int byte = 0; byte < 8; ++byte) {
            sum = (sum ^ static_cast<std::uint8_t>(bits)) * 16777619u;
            bits >>= 8;
        }
    }
    return sum;
}

inline void validate(const Image &data) {
    require(data[0] == signature && data[1] == format, "unknown save format");
    require(data[4] == 0 || (data[4] == 1 && data[2] == data[3]), "invalid alias");
    for (Word layer = 0; layer < 2; ++layer) {
        auto side = data[2 + layer];
        require(side >= 1 && side <= width && side == static_cast<Word>(side),
                "invalid saved size");
        for (Word i = 0; i < cells; ++i) {
            auto v = data[header + layer * cells + i];
            require(std::isfinite(v), "nonfinite cell");
            if (i / width >= side || i % width >= side || (layer && data[4]))
                require(v == 0, "unexpected cell outside array");
        }
    }
    require(checksum(data) == data[5], "incomplete array snapshot");
}

inline Image capture(const Arrays &arrays, Roots ids) {
    Image data{signature, format};
    data[4] = ids.map == ids.events;
    for (Word layer = 0; layer < 2; ++layer) {
        auto id = layer ? ids.events : ids.map;
        auto side = arrays.size(id);
        require(side >= 1 && side <= width, "unsupported array size");
        data[2 + layer] = side;
        if (layer && data[4])
            continue;
        for (Word x = 0; x < side; ++x) {
            auto row = arrays.row(id, x);
            for (Word y = 0; y < side; ++y) {
                double value = arrays.get(row, y);
                data[header + layer * cells + x * width + y] = value == 0 ? 0. : value;
            }
        }
    }
    data[5] = checksum(data);
    return data;
}

inline Roots restore(const Image &data, Arrays &fresh) {
    validate(data);
    auto create = [&](Word layer) {
        Word side = static_cast<Word>(data[2 + layer]);
        Word id = fresh.create(side);
        for (Word x = 0; x < side; ++x)
            for (Word y = 0; y < side; ++y)
                fresh.set(id, x, y, data[header + layer * cells + x * width + y]);
        return id;
    };
    Word first = create(0);
    return {first, data[4] ? first : create(1)};
}
} // namespace bridge::persistence
