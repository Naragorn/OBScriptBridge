#pragma once
#include "udf.hpp"
#include <algorithm>

namespace bridge::udf {
constexpr Word compareModelPath = 0x153b, getItemCount = 0x102f, getActionRef = 0x10cd,
               getSelf = 0x10ce;

inline bool contextCommand(const Activation *frame, Word receiver, Word opcode) {
    return frame && !receiver && (opcode == getSelf || opcode == getActionRef) &&
           frame->env.hasWorld();
}

// Both take no arguments. The extended token still carries a zero count.
inline Form contextReference(Activation &frame, Word opcode, Reader args) {
    require(args.u16() == 0, "unexpected context command arity");
    args.end();
    const auto &world = frame.env.context();
    auto form = opcode == getSelf ? world.caller(frame.env) : world.actor(frame.env);
    frame.env.check(form);
    return form;
}

inline bool includes(std::string_view path, std::string_view needle) {
    if (needle.empty() || needle.size() > path.size())
        return false;
    auto fold = [](unsigned char ch) {
        return ch >= 'A' && ch <= 'Z' ? ch + ('a' - 'A') : int(ch);
    };
    return std::search(path.begin(), path.end(), needle.begin(), needle.end(),
                       [&](char a, char b) { return fold(a) == fold(b); }) != path.end();
}

inline Form objectArgument(Activation &frame, Reader &args) {
    auto kind = args.byte(), index = args.u16();
    if (kind == 'r')
        return frame.reference(index);
    require(kind == 'f', "unsupported explicit form argument");
    return frame.read(index).form();
}

// Qualified classic expressions supply the REFR through r[index]X. Extended
// X commands carry the index inside X. The optional target takes precedence.
inline int objectCommand(Activation &frame, Word receiver, Word opcode, Reader args,
                         bool extended = false) {
    if (opcode == getItemCount) {
        require(receiver && args.u16() == 1, "expected inventory owner and one item");
        args.expect('r');
        auto index = args.u16();
        frame.checkIndex(index);
        args.end();
        auto owner = frame.reference(receiver);
        if (!owner.id() && !extended)
            return 0;
        return frame.env.itemCount(owner, frame.reference(index));
    }
    require(opcode == compareModelPath, "unsupported object command");
    auto count = args.u16();
    require(count == 1 || count == 2, "model command arity");
    auto bytes = args.take(args.u16());
    std::string_view needle(reinterpret_cast<const char *>(bytes.data()), bytes.size());
    require(needle.size() <= 255 && !needle.starts_with('$') &&
                needle.find('\0') == std::string_view::npos,
            "unsupported model string");
    auto target = count == 2 ? objectArgument(frame, args) : Form{};
    args.end();
    auto caller = receiver ? frame.reference(receiver) : Form{};
    // Extended X validates its calling reference even when an explicit
    // target follows. A null classic SCRV instead yields a numeric zero.
    if (receiver && !caller.id()) {
        require(!extended, "null extended command receiver");
        return false;
    }
    if (needle.empty() && (!receiver || !extended))
        return false;
    Model model{};
    if (caller.id()) {
        model = frame.env.model(caller);
        require(!extended || model.base != caller.id(), "expected placed command receiver");
    }
    if (needle.empty())
        return false;
    if (target.id())
        return includes(frame.env.model(target).path, needle);
    return caller.id() && model.base != caller.id() && includes(model.path, needle);
}
} // namespace bridge::udf
