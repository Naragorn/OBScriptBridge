#include "ref_fixture.hpp"
#include <cassert>
#include <vector>

using namespace bridge;
using namespace bridge::udf;
using Code = std::vector<std::uint8_t>;

template <class Fn> void reject(Fn attempt) {
    try {
        attempt();
    } catch (const Error &) {
        return;
    }
    throw Error("unsafe Ref accepted");
}

void append(Code &a, const Code &b) {
    a.insert(a.end(), b.begin(), b.end());
}
Code record(unsigned op, Code args = {}) {
    Code out{std::uint8_t(op), std::uint8_t(op >> 8), std::uint8_t(args.size()), 0};
    append(out, args);
    return out;
}
Code field(Code body) {
    Code value{std::uint8_t(body.size() + 2), 0};
    append(value, body);
    return value;
}
Code expr(unsigned op, Code tokens) {
    Code line{1};
    append(line, field(tokens));
    return record(op, line);
}
Code functionBody(Code params, Code body) {
    append(body, record(0x11));
    Code begin{7, 0, std::uint8_t(body.size()), 0, 0, 0, 1, std::uint8_t(params.size() / 3)};
    append(begin, params);
    begin.push_back(0);
    auto code = record(0x1d);
    append(code, record(0x10, begin));
    append(code, body);
    return code;
}
constexpr Word item = 0x01123456, other = 0x02123456;
constexpr Mapping links[]{{item, 0xfd123456}, {other, 0x81123456}};
constexpr Local locals[]{{1, 0}, {2, 0}, {3, 1}};
constexpr Link refs[]{{true, 2}, {false, item}, {true, 1}, {false, other}};
const Code refVar{'V', 4, 0, 0, 2, 0};
const Code signature{2, 0, 4};
const Code literal{'R', 2, 0};
const Code arg{'R', 1, 0};
Script script(const Code &code, Word id = 100) {
    return {{id, 0, 3, code}, locals, refs};
}

void identity() {
    Environment env(links);
    auto a = env.resolve(item), b = env.resolve(other);
    assert(a != b && a.id() == 0xfd123456 && b.id() == 0x81123456);
    auto copy = functionBody(signature, expr(0x1884, refVar));
    auto f = script(copy);
    for (auto v : {a, b, Form{}})
        assert(call(env, f, {v}).form() == v);
    assert(call(env, f, {0.0}).form() == Form{});
    reject([&] { call(env, f, {1.0}); });
    reject([&] { call(env, f, {}); });
    reject([&] { call(env, f, {a, b}); });
    reject([&] { call(env, f, {a}).number(); });
    constexpr Mapping moved[]{{item, 0x81123456}, {other, 0xfd123456}};
    Environment reload(moved);
    reject([&] { call(reload, f, {a}); });
    auto c = reload.resolve(item);
    assert(c.id() == b.id() && c != b);
    assert(call(reload, f, {c}).form() == c);
    reject([&] { env.resolve(3); });
    reject([&] {
        Environment empty({});
        call(empty, f, {a});
    });
    constexpr Mapping alias[]{{item, 123}, {other, 123}};
    reject([&] { Environment invalid(alias); });
    constexpr Mapping ambiguous[]{{item, 1}, {item, 2}};
    reject([&] { Environment invalid(ambiguous); });
}

void assignment() {
    Environment env(links);
    auto a = env.resolve(item), b = env.resolve(other);
    auto run = [&](Code tokens, Form value) {
        auto body = functionBody(signature, expr(0x1884, tokens));
        return call(env, script(body), {value});
    };
    assert(run({'R', 1, 0, 'B', 1, 2}, a).number() == 1);
    assert(run({'R', 1, 0, 'B', 1, 2}, Form{}).number() == 0);
    assert(run({'R', 1, 0, 'B', 0, 1}, a).number() == 1);
    assert(run({'R', 1, 0, 0x15}, Form{}).number() == 1);
    assert(run({'R', 1, 0, 0x15}, b).number() == 0);
    assert(run({'R', 1, 0, 'B', 0, 4}, Form{}).number() == 1);
    assert(run({'R', 1, 0, 'B', 0, 5}, a).number() == 1);
    assert(run(arg, a).form() == a);
    assert(run(literal, b).form() == a);
    assert(run({'R', 3, 0}, b).form() == Form{});
    for (auto value : {a, b, Form{}}) {
        auto eq = refVar;
        append(eq, literal);
        eq.push_back(4);
        assert(run(eq, value).number() == (value == a));
        eq.back() = 5;
        assert(run(eq, value).number() == (value != a));
    }
    auto set = [&](Code rhs) {
        auto tokens = refVar;
        append(tokens, rhs);
        tokens.push_back(0);
        return expr(0x1765, tokens);
    };
    auto lines = set(literal);
    append(lines, expr(0x1884, refVar));
    append(lines, set({'B', 0}));
    auto code = functionBody(signature, lines);
    assert(call(env, script(code), {b}).form() == a);
    auto clear = set({'B', 0});
    append(clear, expr(0x1884, refVar));
    auto reset = functionBody(signature, clear);
    assert(call(env, script(reset), {b}).form() == Form{});
    auto bad = functionBody(signature, set({'B', 1}));
    reject([&] { call(env, script(bad), {b}); });
    reject([&] { run({'R', 0, 0}, a); });
    reject([&] { run({'R', 5, 0}, a); });
    reject([&] { run({'V', 4, 1, 0, 2, 0}, a); });
    reject([&] { run({'V', 1, 0, 0, 2, 0}, a); });
    reject([&] { run({'R', 1, 0, 'B', 1, 0x0e}, a); });
    reject([&] { run({'R', 1, 0, 'B', 1, 0x06}, a); });
}

void forwarding() {
    auto pass = functionBody(signature, expr(0x1884, refVar));
    const Script scripts[]{script(pass, item)};
    Environment env(links, scripts);
    auto a = env.resolve(item), b = env.resolve(other);
    Code params{1};
    append(params, field(literal));
    params.push_back(1);
    append(params, field(refVar));
    Code invocation{'X', 0, 0, 0x83, 0x18};
    append(invocation, field(params));
    auto parent = functionBody(signature, expr(0x1884, invocation));
    for (auto value : {a, b, Form{}})
        assert(call(env, script(parent), {value}).form() == value);
    Code deep = refVar;
    for (int i = 0; i < 10; ++i) {
        Code outer{1};
        append(outer, field(literal));
        outer.push_back(1);
        append(outer, field(deep));
        deep = {'X', 0, 0, 0x83, 0x18};
        append(deep, field(outer));
    }
    auto nested = functionBody(signature, expr(0x1884, deep));
    reject([&] { call(env, script(nested), {a}); });
    Environment empty(links);
    reject([&] { call(empty, script(parent), {empty.resolve(item)}); });
    const Script recursive[]{script(parent, item)};
    Environment cycle(links, recursive);
    reject([&] { call(cycle, recursive[0], {cycle.resolve(item)}); });
    auto numeric = functionBody({3, 0, 1}, expr(0x1884, {'V', 1, 0, 0, 3, 0}));
    reject([&] { call(env, script(numeric), {a}); });
    assert(call(env, script(numeric), {31.0}).number() == 31);
    assert(call(env, script(numeric), {-1.25}).number() == -2);
    auto dup = functionBody({2, 0, 4, 2, 0, 4}, expr(0x1884, refVar));
    reject([&] { call(env, script(dup), {a, b}); });
    auto wrong = functionBody({2, 0, 0}, expr(0x1884, refVar));
    reject([&] { call(env, script(wrong), {0.0}); });
}

// Classic Set uses a byte count after X Call, unlike an extended X token.
// Exercise a Ref argument and a distinct implicit local for the return.
void classicForwarding() {
    auto pass = functionBody(signature, expr(0x1884, refVar));
    const Script scripts[]{script(pass, item)};
    Environment env(links, scripts);
    Code params{1};
    append(params, field(literal));
    params.push_back(1);
    append(params, field(refVar));
    Code invocation{' ', 'X'};
    append(invocation, record(0x1883, params));
    Code set{'f', 1, 0, std::uint8_t(invocation.size()), 0};
    append(set, invocation);
    auto lines = record(0x15, set);
    append(lines, expr(0x1884, {'V', 4, 0, 0, 1, 0}));
    auto parent = functionBody(signature, lines);
    for (auto value : {env.resolve(item), env.resolve(other), Form{}})
        assert(call(env, script(parent), {value}).form() == value);
    auto bad = script(parent);
    const Link dynamic[]{{true, 2}, {true, 1}};
    bad.links = dynamic;
    reject([&] { call(env, bad, {env.resolve(item)}); });
}

void metadata() {
    Environment env(links);
    auto code = functionBody(signature, expr(0x1884, refVar));
    auto f = script(code);
    auto a = env.resolve(item);
    const Local sparse[]{{2, 0}, {2, 0}, {1, 0}};
    f.declarations = sparse;
    assert(call(env, f, {a}).form() == a);
    auto high = f;
    high.body.locals = maxLocals + 1;
    reject([&] { call(env, high, {a}); });
    constexpr Local conflict[]{{2, 0}, {2, 1}, {1, 0}};
    auto bad = f;
    bad.declarations = conflict;
    reject([&] { call(env, bad, {a}); });
    constexpr Link repeated[]{{true, 2}, {true, 2}};
    bad = f;
    bad.links = repeated;
    reject([&] { call(env, bad, {a}); });
    constexpr Link noRef[]{{false, item}};
    bad.links = noRef;
    reject([&] { call(env, bad, {a}); });
    constexpr Link missing[]{{true, 2}, {true, 3}};
    bad.links = missing;
    reject([&] { call(env, bad, {a}); });
    auto constant = functionBody(signature, expr(0x1884, literal));
    Environment empty({});
    reject([&] { call(empty, script(constant), {Form{}}); });
}

void classic() {
    Environment env(links);
    auto a = env.resolve(item);
    auto check = [&](Code expression, Form arg) {
        Code set{'s', 3, 0, std::uint8_t(expression.size()), 0};
        append(set, expression);
        auto lines = record(0x15, set);
        append(lines, expr(0x1884, {'V', 1, 0, 0, 3, 0}));
        auto body = functionBody(signature, lines);
        return call(env, script(body), {arg}).number();
    };
    Code eval{' ', 'X', 0x69, 0x17, 9, 0, 1, 8, 0, 'V', 4, 0, 0, 2, 0};
    assert(check(eval, a) == 1);
    assert(check(eval, Form{}) == 0);
    assert(check({' ', 'f', 2, 0, ' ', '1', ' ', '&', '&'}, a) == 1);
    assert(check({' ', 'f', 2, 0, ' ', '0', ' ', '|', '|'}, Form{}) == 0);
    assert(check({' ', '1', '.', '2', '5', ' ', '~'}, a) == -1);
    reject([&] { check({' ', 's', 2, 0}, a); });
    reject([&] { check({' ', 'Z', 0, 0}, a); });
    Code trailing{0, 0, 0, 0, 1};
    reject([&] { probe::eachScript(trailing, 0, [](const Script &) {}); });
}

int main() {
    classicForwarding();
    metadata();
    classic();
    identity();
    assignment();
    forwarding();
}
