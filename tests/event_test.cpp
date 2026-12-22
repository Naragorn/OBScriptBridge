#include "ref_fixture.hpp"
#include <cassert>
#include <fstream>
#include <iterator>

using namespace bridge;
using namespace bridge::udf;
namespace {
using Code = std::vector<std::uint8_t>;
constexpr Word getKey = 0x01517a98, open = 0x01521173, activate = 0x0151aa8c;
constexpr Word self = 0x0d000f32, other = 0x0d000f39, actor = 0x14, key = 0x0d000f40;
constexpr Mapping links[]{{1, self}, {2, other}, {0x14, actor}, {3, key}};
constexpr Link refs[]{{true, 2}, {false, getKey}, {false, open}};
constexpr Local locals[]{{2, 0}, {5, 1}};

template <class F> void reject(F attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe event accepted");
}
// Answers both calls itself. The event may only see what the caller binds.
struct Context : World {
    Word owner = 1, key = 3, selections{}, openings{};
    double result{};
    Form caller(const Environment &env) const override { return env.resolve(owner); }
    Form actor(const Environment &env) const override { return env.resolve(0x14); }
    void play(Word, Word, Word) override { throw Error("unexpected animation"); }
    bool binds(Word id) const override { return id == getKey || id == open; }
    Datum invoke(const Environment &env, Word id, std::span<const Datum> args) override {
        if (id == getKey) {
            assert(args.size() == 1 && args[0].form() == caller(env));
            ++selections;
            return env.resolve(key);
        }
        assert(args.size() == 3 && args[0].form() == actor(env) && args[1].form() == caller(env) &&
               args[2].form() == env.resolve(key));
        ++openings;
        return result;
    }
    int scalar(Word, Word) const override { throw Error("unexpected scalar"); }
};
void fire(const Script &script, Context &context, Instance &state) {
    Environment env(links, {}, nullptr, nullptr, nullptr, &context);
    event(env, script, state, 2);
}
void latch(const Script &script) {
    Context context;
    Instance state, second;
    reject([&] { state.number(5); });
    fire(script, context, state);
    fire(script, context, state);
    assert(context.selections == 2 && context.openings == 2 && state.number(5) == 0);
    context.result = 1;
    fire(script, context, state);
    assert(context.openings == 3 && state.number(5) == 1 && state.form(2) == key);
    // Every activation gets a fresh Environment. The latch must survive it,
    // while the key is still selected again before the guard.
    fire(script, context, state);
    assert(context.selections == 4 && context.openings == 3 && state.number(5) == 1);
    // Another placed reference owns separate locals.
    context.owner = 2;
    reject([&] { fire(script, context, state); });
    assert(context.selections == 4);
    fire(script, context, second);
    assert(context.openings == 4 && second.number(5) == 1);
}
void rollback(const Script &script) {
    Context context;
    Instance state;
    fire(script, context, state);
    // Failure in the second Set must not publish the selected key either.
    struct Failing : Context {
        Datum invoke(const Environment &env, Word id, std::span<const Datum> args) override {
            if (id == open)
                throw Error("callee failed");
            return Context::invoke(env, id, args);
        }
    } failing;
    failing.key = 2;
    reject([&] { fire(script, failing, state); });
    assert(state.form(2) == key && state.number(5) == 0);
}
// A body with only End leaves every restored local as it was.
void restored(const Script &script) {
    Context context;
    Instance state;
    context.result = 1;
    fire(script, context, state);
    const Code idle{0x1d, 0, 0, 0, 0x10, 0, 8, 0, 2, 0, 4, 0, 0, 0, 0, 0, 0x11, 0, 0, 0};
    Script empty = script;
    empty.body.code = idle;
    fire(empty, context, state);
    assert(state.form(2) == key && state.number(5) == 1);
    empty.body.id = open;
    reject([&] { fire(empty, context, state); });
    empty.body.id = activate;
    empty.body.locals = 6;
    reject([&] { fire(empty, context, state); });
    empty.body.locals = 5;
    // The stored key must be bound again. Never reuse an unknown loaded ID.
    Environment fewer(std::span<const Mapping>(links).first(3), {}, nullptr, nullptr, nullptr,
                      &context);
    reject([&] { event(fewer, empty, state, 2); });
    Context nobody;
    nobody.owner = 0;
    Instance fresh;
    reject([&] { fire(empty, nobody, fresh); });
    assert(fresh.empty() && state.form(2) == key);
    for (auto offset : {0, 2, 4}) {
        Code header = idle;
        header[offset] ^= 1;
        empty.body.code = header;
        reject([&] { fire(empty, context, state); });
    }
    Code longer{0x1d, 0, 0, 0, 0x10, 0, 9, 0, 2, 0, 4, 0, 0, 0, 0, 0, 0, 0x11, 0, 0, 0};
    empty.body.code = longer;
    reject([&] { fire(empty, context, state); });
}
void malformed(Script script) {
    auto original = script.body.code;
    auto bad = [&](std::size_t offset, std::uint8_t byte, Word selections) {
        Code changed(original.begin(), original.end());
        assert(changed.at(offset) != byte);
        changed[offset] = byte;
        script.body.code = changed;
        Context context;
        Instance state;
        reject([&] { fire(script, context, state); });
        assert(context.selections == selections && !context.openings);
        reject([&] { state.number(5); });
    };
    bad(8, 7, 0);      // Function block.
    bad(8, 3, 0);      // Another event.
    bad(10, 0x6d, 0);  // Block length.
    bad(14, 1, 0);     // Filtered event.
    bad(41, 1, 0);     // Reference index on GetSelf.
    bad(43, 0xcf, 0);  // Neither GetSelf nor GetActionRef.
    bad(45, 5, 0);     // Longer arguments than the expression.
    bad(47, 1, 0);     // Argument count.
    bad(35, 1, 0);     // Local variable as function target.
    bad(118, 0x15, 1); // Missing EndIf.
}
void contained(const Script &script) {
    // An event never binds as a function, and a function never as an event.
    Context context;
    Environment env(links, {}, nullptr, nullptr, nullptr, &context);
    reject([&] { call(env, script, {}); });
    Instance state;
    reject([&] { event(env, script, state, 7); });
    Environment bare(links);
    reject([&] { event(bare, script, state, 2); });
    // SetFunctionValue has no caller inside an event.
    const Code code{0x1d, 0,    0,    0,     0x10, 0, 8, 0, 2,   0, 12,   0, 0, 0, 0,
                    0,    0x84, 0x18, 4 + 1, 0,    1, 4, 0, 'B', 1, 0x11, 0, 0, 0};
    Code sized = code;
    sized[10] = static_cast<std::uint8_t>(code.size() - 16);
    Script value{{activate, 0, 5, sized}, locals, refs};
    reject([&] { event(env, value, state, 2); });
}
} // namespace
int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream in(argv[1], std::ios::binary);
    Code raw{std::istreambuf_iterator<char>(in), {}};
    Word seen = 0;
    probe::eachScript(raw, 2, [&](const Script &script) {
        if (script.body.id != activate)
            return;
        ++seen;
        latch(script);
        rollback(script);
        restored(script);
        malformed(script);
        contained(script);
    });
    assert(seen == 1);
}
