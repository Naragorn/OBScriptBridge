#include "object_command.hpp"
#include <cassert>
#include <vector>

using namespace bridge;
using namespace bridge::udf;
namespace {
using Code = std::vector<std::uint8_t>;
template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe model comparison");
}
constexpr Word ref = 0xfe004567, base = 0x81004567;
constexpr Mapping links[]{{1, ref}, {2, base}, {3, 0xfd000001}};
constexpr Local locals[]{{3, 0}, {4, 1}};
constexpr Link refs[]{{true, 3}, {false, 2}, {false, 3}};
struct Models : ObjectSource {
    mutable Word last{}, reads{};
    Model model(Word id) const override {
        ++reads;
        last = id;
        require(id == ref || id == base, "unavailable object");
        return {base, R"(Test\Path\Test.NIF.bak)"};
    }
};
void append(Code &a, const Code &b) {
    a.insert(a.end(), b.begin(), b.end());
}
Code command(std::string_view text, Code target = {}) {
    Code args{std::uint8_t(target.empty() ? 1 : 2), 0, std::uint8_t(text.size()), 0};
    args.insert(args.end(), text.begin(), text.end());
    append(args, target);
    return args;
}
Code function(Code body) {
    append(body, {0x11, 0, 0, 0});
    Code code{0x1d, 0, 0, 0, 0x10, 0, 12, 0, 7, 0, std::uint8_t(body.size()),
              0,    0, 0, 1, 1,    3, 0,  4, 0};
    append(code, body);
    return code;
}
Code expression(Word receiver, Code args, bool extended = false, Word opcode = 0x153b) {
    Code cmd;
    if (extended)
        cmd = {'X', std::uint8_t(receiver), 0};
    else {
        cmd = {' '};
        if (receiver)
            append(cmd, {'r', std::uint8_t(receiver), 0});
        cmd.push_back('X');
    }
    append(cmd, {std::uint8_t(opcode), std::uint8_t(opcode >> 8),
                 std::uint8_t(args.size() + (extended ? 2 : 0)), 0});
    append(cmd, args);
    if (extended) {
        Code result{0x84, 0x18, std::uint8_t(cmd.size() + 3), 0, 1, std::uint8_t(cmd.size() + 2),
                    0};
        append(result, cmd);
        return function(result);
    }
    Code set{0x15, 0, std::uint8_t(cmd.size() + 5), 0, 's', 4, 0, std::uint8_t(cmd.size()), 0};
    append(set, cmd);
    append(set, {0x84, 0x18, 9, 0, 1, 8, 0, 'V', 1, 0, 0, 4, 0});
    return function(set);
}
double run(const Environment &env, const Code &code, Form arg) {
    Script f{{0x1234, 0, 4, code}, locals, refs};
    return call(env, f, {arg}).number();
}
void matches() {
    Models source;
    Environment env(links, {}, &source);
    auto placed = env.resolve(1);
    auto object = env.resolve(2);
    for (bool extended : {false, true}) {
        auto body = expression(1, command(R"(\test.nif)"), extended);
        assert(run(env, body, placed) == 1 && source.last == ref);
        if (extended) {
            reject([&] { run(env, body, object); });
            reject([&] { run(env, body, Form{}); });
            reject([&] { run(env, expression(1, command("", {'r', 2, 0}), true), object); });
            reject([&] { run(env, expression(1, command("path", {'r', 2, 0}), true), Form{}); });
        } else {
            assert(run(env, body, object) == 0);
            auto count = source.reads;
            assert(run(env, body, Form{}) == 0 && source.reads == count);
        }
        assert(run(env, expression(1, command("/test.nif"), extended), placed) == 0);
        auto count = source.reads;
        assert(run(env, expression(1, command(""), extended), placed) == 0);
        assert(source.reads == count + unsigned(extended));
        assert(run(env, expression(0, command("path", {'r', 2, 0}), extended), placed) == 1);
        assert(source.last == base);
        assert(run(env, expression(0, command("path", {'f', 3, 0}), extended), placed) == 1);
        assert(source.last == ref);
        assert(run(env, expression(1, command("path", {'r', 2, 0}), extended), placed) == 1);
        assert(source.last == base);
        assert(run(env, expression(0, command("path"), extended), placed) == 0);
        reject([&] { run(env, body, env.resolve(3)); });
        reject([&] { run(env, expression(4, command("path"), extended), placed); });
        reject([&] { run(env, expression(1, command("path"), extended, 0x153c), placed); });
    }
}
void errors() {
    Models objects;
    Environment env(links, {}, &objects);
    auto form = env.resolve(1);
    for (auto invalid :
         {Code{0, 0}, Code{1, 0, 2, 0, 'a'}, Code{1, 0, 1, 0, 'a', 1}, Code{1, 0, 2, 0, 'a', 0},
          Code{3, 0, 1, 0, 'a'}, command("$dynamic"), command("a", {'z', 1, 0}),
          command("a", {'f', 4, 0}), command("a", {'r', 0, 0})}) {
        for (bool extended : {false, true})
            reject([&] { run(env, expression(1, invalid, extended), form); });
    }
    Script f{{0x1234, 0, 4, {}}, locals, refs};
    Activation frame(env, f);
    frame.write(3, form);
    Code oversized{1, 0, 0, 1};
    oversized.resize(260, 'a');
    reject([&] { objectCommand(frame, 1, compareModelPath, {oversized}); });
    assert(objects.reads == 0);
    Environment other(links);
    auto code = expression(1, command("test"));
    reject([&] { run(other, code, form); });
    reject([&] { run(other, code, other.resolve(1)); });
}
} // namespace
int main() {
    matches();
    errors();
}
