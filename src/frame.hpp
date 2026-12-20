#pragma once
#include "vm.hpp"
namespace bridge {
template <class T, std::size_t Capacity> struct LocalFrame {
    const Function &script;
    std::array<T, Capacity> vars{};
    T &local(Word slot) {
        require(slot && slot <= script.locals && slot <= vars.size(), "invalid local");
        return vars[slot - 1];
    }
    using FloatSlot = bool (*)(Word, Word);
    void bind(Reader &body, std::span<const T> args, FloatSlot isFloat = nullptr) {
        require(body.u16() == 0x1d && body.u16() == 0 && body.u16() == 0x10, "script header");
        Reader block{body.take(body.u16())};
        require(block.u16() == 7 && block.u32() == body.tail.size(), "function block");
        block.expect(1);
        require(block.byte() == args.size(), "arity");
        for (T arg : args) {
            auto slot = block.u16();
            block.expect(isFloat && isFloat(script.id, slot) ? 0 : 1);
            local(slot) = arg;
        }
        block.expect(0);
        block.end();
    }
};
using Frame = LocalFrame<int, 16>;

} // namespace bridge
