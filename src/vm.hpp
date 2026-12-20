#pragma once
#include <array>
#include <cstdint>
#include <span>
#include <stdexcept>

namespace bridge {
using Bytes = std::span<const std::uint8_t>;
using Word = std::uint32_t;
struct Error : std::runtime_error {
    using std::runtime_error::runtime_error;
};
inline void require(bool ok, const char *message) {
    if (!ok)
        throw Error(message);
}

struct Reader {
    Bytes tail;
    Bytes take(std::size_t n) {
        require(n <= tail.size(), "truncated data");
        auto data = tail.first(n);
        tail = tail.subspan(n);
        return data;
    }
    bool more() const { return !tail.empty(); }
    void end() const { require(!more(), "trailing data"); }
    Word byte() { return take(1)[0]; }
    Word u16() {
        auto lo = byte();
        return lo + (byte() << 8);
    }
    Word u32() {
        auto lo = u16();
        return lo + (u16() << 16);
    }
    void expect(Word b) { require(byte() == b, "unexpected token"); }
    Reader field() {
        auto n = u16();
        require(n >= 2, "invalid expression length");
        return {take(n - 2)};
    }
};

struct Function {
    Word id, ref, locals;
    Bytes code;
};
struct Pair {
    Word quest, map, events;
    Function caller, callee;
};
inline Function function(Reader &input) {
    Function f{input.u32(), input.u32(), input.u32(), {}};
    require(f.locals > 0 && f.locals <= 16, "invalid locals");
    f.code = input.take(input.u32());
    return f;
}
inline Pair parse(Bytes bytes) {
    Reader in{bytes};
    require(in.u32() == 0x314F4F4D, "bad pair header");
    Pair p{in.u32(), in.u32(), in.u32(), function(in), function(in)};
    in.end();
    return p;
}

class QuestArrays;
struct Arguments {
    int x, y, direction;
};
struct Point {
    int x, y;
};
struct Result {
    int value = 0, count = 0;
    std::array<Point, 2> visits{};
};
Result run(const Pair &, const Arguments &, QuestArrays &);
} // namespace bridge
