#pragma once
#include "vm.hpp"
namespace bridge {
template <class Visitor> void parameters(Reader &body, std::size_t count, Visitor visit) {
    require(body.u16() == 0x1d && body.u16() == 0 && body.u16() == 0x10, "script header");
    Reader block{body.take(body.u16())};
    require(block.u16() == 7 && block.u32() == body.tail.size(), "function block");
    block.expect(1);
    require(block.byte() == count, "arity");
    for (Word i = 0; i < count; ++i) {
        auto slot = block.u16();
        visit(i, slot, block.byte());
    }
    block.expect(0);
    block.end();
}

// An object event without a filter. The block carries no arguments and must
// span the rest of the script, so other blocks cannot be skipped unnoticed.
inline void eventBlock(Reader &body, Word type) {
    require(body.u16() == 0x1d && body.u16() == 0 && body.u16() == 0x10, "script header");
    Reader block{body.take(body.u16())};
    require(block.u16() == type && block.u32() == body.tail.size() && !block.u16(), "event block");
    block.end();
}

template <class T, std::size_t Capacity> struct LocalFrame {
    const Function &script;
    std::array<T, Capacity> vars{};
    T &local(Word slot) {
        require(slot && slot <= script.locals && slot <= vars.size(), "invalid local");
        return vars[slot - 1];
    }
    using FloatSlot = bool (*)(Word, Word);
    void bind(Reader &body, std::span<const T> args, FloatSlot isFloat = nullptr) {
        parameters(body, args.size(), [&](Word i, Word slot, Word type) {
            require(type == (isFloat && isFloat(script.id, slot) ? 0u : 1u), "wrong argument type");
            local(slot) = args[i];
        });
    }
};
using Frame = LocalFrame<int, 16>;

} // namespace bridge
