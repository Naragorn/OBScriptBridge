#pragma once
#include "udf.hpp"
#include <algorithm>
#include <string>

namespace bridge::udf {
constexpr Word playGroup = 0x1013, removeItem = 0x1052, messageEx = 0x160e;

inline bool supportedEffect(const Activation *frame, Word opcode) {
    return frame && frame->env.canApplyEffects() &&
           (opcode == removeItem || opcode == messageEx ||
            (opcode == playGroup && frame->env.hasWorld()));
}

// The current MessageEx subset is a single form-name substitution. Keep
// formatting operators and native message markup out of ordinary text.
inline bool plainText(std::string_view value) {
    return std::all_of(value.begin(), value.end(), [](unsigned char ch) {
        return ch >= 32 && ch <= 126 && ch != '%' && ch != '{' && ch != '}' && ch != '|';
    });
}

inline std::string formatName(std::string_view pattern, std::string_view name) {
    auto at = pattern.find('%');
    require(at != std::string_view::npos && at + 1 < pattern.size() &&
                (pattern[at + 1] == 'n' || pattern[at + 1] == 'N') && !pattern.starts_with('$'),
            "expected one form name");
    auto left = pattern.substr(0, at), right = pattern.substr(at + 2);
    require(!name.empty() && name.size() <= 255 &&
                left.size() + right.size() + name.size() <= 255 && plainText(name) &&
                plainText(left) && plainText(right),
            "unsupported message text");
    std::string result;
    result.reserve(left.size() + right.size() + name.size());
    return result.append(left).append(name).append(right);
}

inline void effectCommand(Activation &frame, Word receiver, Word opcode, Reader args) {
    auto &effects = frame.env.sink();
    require(args.u16() == 2, "unexpected effect arity");
    if (opcode == playGroup) {
        auto group = args.u16();
        args.expect('n');
        auto flags = args.u32();
        args.end();
        auto &world = frame.env.context();
        auto target = receiver ? frame.reference(receiver) : world.caller(frame.env);
        frame.env.check(target);
        require(target.id() && group == 3 && flags == 1, "unsupported PlayGroup");
        world.play(target.id(), group, flags);
        return;
    }
    if (opcode == removeItem) {
        require(receiver, "missing inventory owner");
        args.expect('r');
        auto index = args.u16();
        args.expect('n');
        auto amount = args.u32();
        args.end();
        auto owner = frame.reference(receiver), item = frame.reference(index);
        require(owner.id() && item.id() && amount && amount <= 0x7fffffff, "invalid removal");
        effects.remove(owner.id(), item.id(), amount);
        return;
    }
    require(opcode == messageEx && !receiver, "unsupported message command");
    auto bytes = args.take(args.u16());
    require(!bytes.empty() && bytes.size() <= 255, "invalid message length");
    args.expect('f');
    auto slot = args.u16();
    args.end();
    auto item = frame.read(slot).form();
    frame.env.check(item);
    require(item.id(), "missing message form");
    auto pattern = std::string_view(reinterpret_cast<const char *>(bytes.data()), bytes.size());
    auto text = formatName(pattern, effects.formName(item.id()));
    effects.message(text);
}
} // namespace bridge::udf
