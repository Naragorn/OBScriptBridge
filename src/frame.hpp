#pragma once
#include "vm.hpp"
namespace bridge {
struct Frame {
    const Function &script;
    std::array<int, 16> vars{};
    int &local(Word slot) {
        require(slot && slot <= script.locals && slot <= vars.size(), "invalid local");
        return vars[slot - 1];
    }
    void bind(Reader &body, std::span<const int> args) {
        require(body.u16() == 0x1d && body.u16() == 0 && body.u16() == 0x10, "script header");
        Reader block{body.take(body.u16())};
        require(block.u16() == 7 && block.u32() == body.tail.size(), "function block");
        block.expect(1);
        require(block.byte() == args.size(), "arity");
        for (int arg : args) {
            local(block.u16()) = arg;
            block.expect(1);
        }
        block.expect(0);
        block.end();
    }
};

} // namespace bridge
