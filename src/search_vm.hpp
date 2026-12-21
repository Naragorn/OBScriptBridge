#pragma once
#include "ref_fixture.hpp"
#ifdef OBSB_AUDIT
#include "dispatch.hpp"
#endif

namespace bridge::search {
namespace detail {
// Keep form handles distinct from signed short locals and numeric array indexes.
enum class Kind { number, form, array };
struct Value {
    Kind kind;
    std::int64_t data;
    Word slot{};
    std::int64_t number() const {
        require(kind == Kind::number, "expected search number");
        return data;
    }
    Word id(Kind expected) const {
        require(kind == expected && data >= 0 && data <= 0xffffffff, "invalid search identity");
        return static_cast<Word>(data);
    }
};
struct Stack {
    std::array<Value, 8> values{};
    Word size{};
    void push(Value value) {
        require(size < values.size(), "search expression overflow");
        values[size++] = value;
    }
    Value pop() {
        require(size, "missing search operand");
        return values[--size];
    }
    Value finish() {
        require(size == 1, "unbalanced search expression");
        return pop();
    }
};

template <class Backend> class Machine {
    const udf::Script &script;
    Backend &game;
    std::array<Value, 6> vars{};
    bool scanning{};

    Value local(Word slot, Kind expected) const {
        require(slot && slot < vars.size() && vars[slot].kind == expected, "invalid search local");
        return vars[slot];
    }
    Value variable(Reader &in) const {
        auto type = in.byte(), link = in.u16(), slot = in.u16();
        if (link) {
            require(type == 3 && link == 4 &&
                        (slot == 1706 || slot == 1707 || (slot >= 1717 && slot <= 1720)),
                    "invalid search array");
            return {Kind::array, slot};
        }
        require(type == 1 || type == 4, "unexpected search variable");
        return local(slot, type == 4 ? Kind::form : Kind::number);
    }
    void assign(Value target, Value rhs) {
        require(target.slot && target.kind == rhs.kind, "invalid search assignment");
        if (target.kind == Kind::number)
            require(rhs.data >= -32768 && rhs.data <= 32767, "search short overflow");
        vars[target.slot].data = rhs.data;
    }
    Value extended(Reader in, bool let = false) {
        Stack st;
        while (in.more()) {
            auto token = in.byte();
            if (token == 'V')
                st.push(variable(in));
            else if (token == 'B')
                st.push({Kind::number, in.byte()});
            else if (token == 'X') {
                require(!in.u16() && in.u16() == 0x1767, "expected array size");
                Reader args = in.field();
                args.expect(1);
                Reader name = args.field();
                name.expect('V');
                auto id = variable(name).id(Kind::array);
                name.end();
                args.end();
                st.push({Kind::number, game.size(id)});
            } else {
                auto right = st.pop(), left = st.pop();
                if (token == 0) {
                    require(let && !st.size, "unexpected search assignment");
                    in.end();
                    assign(left, right);
                    return right;
                }
                if (token == 0x18) {
                    auto i = right.number();
                    require(i >= 0 && i <= 32767, "invalid search array index");
                    st.push({Kind::form, game.at(left.id(Kind::array), static_cast<Word>(i))});
                } else if (token == 4) {
                    st.push({Kind::number, left.id(Kind::form) == right.id(Kind::form)});
                } else if (token == 1) {
                    auto a = left.number(), b = right.number();
                    st.push({Kind::number, a || b});
                } else if (token == 7)
                    st.push({Kind::number, left.number() < right.number()});
                else {
                    require(token == 0xf, "unexpected search operator");
                    st.push({Kind::number, left.number() - right.number()});
                }
            }
        }
        require(!let, "missing search assignment");
        return st.finish();
    }
    Value command(Reader &in, Word receiver) {
        auto op = in.u16();
        Reader args{in.take(in.u16())};
        if (receiver) {
            require(op == 0x1450 && receiver <= 3, "expected GetBaseObject");
            args.end();
            auto ref = local(script.links[receiver - 1].value, Kind::form).id(Kind::form);
            require(ref, "missing search receiver");
            return {Kind::form, game.base(ref)};
        }
        if (op == 0x1769) {
            args.expect(1);
            auto tokens = args.field();
            args.end();
            return extended(tokens);
        }
        if (op == 0x1608) {
            require(args.u16() == 1, "invalid GetFirstRef arity");
            args.expect('n');
            auto type = args.u32();
            args.end();
            require(type == 18 && !scanning, "unexpected search scope");
            scanning = true;
            return {Kind::form, game.first(type)};
        }
        require(op == 0x1609 && scanning, "unexpected GetNextRef");
        args.end();
        return {Kind::form, game.next()};
    }
    Value classic(Reader &line) {
        Reader in{line.take(line.u16())};
        Stack st;
        while (in.more()) {
            in.expect(' ');
            auto op = in.byte();
            if (op == 's' || op == 'f')
                st.push(local(in.u16(), op == 's' ? Kind::number : Kind::form));
            else if (op == 'r') {
                auto receiver = in.u16();
                require(receiver, "empty reference prefix");
                in.expect('X');
                st.push(command(in, receiver));
            } else if (op == 'X')
                st.push(command(in, 0));
            else if (op >= '0' && op <= '9')
                st.push({Kind::number, op - '0'});
            else if (op == '+') {
                auto b = st.pop().number();
                st.push({Kind::number, st.pop().number() + b});
            } else {
                require(op == '=', "unknown search comparison");
                in.expect('=');
                auto b = st.pop().id(Kind::form);
                st.push({Kind::number, st.pop().id(Kind::form) == b});
            }
        }
        return st.finish();
    }
    static void skip(Reader &body, Word count) {
        for (; count; --count) {
            auto op = body.u16();
            require(op == 0x15 || op == 0x1765 || op == 0x176e, "unexpected skipped statement");
            body.take(body.u16());
        }
        Reader target = body;
        require(target.u16() == 0x19 && !target.u16(), "bad search branch");
    }

  public:
    Machine(const udf::Script &input, Backend &source) : script(input), game(source) {
        require(input.body.id == 0x0151a3b5 && input.body.locals == 5 &&
                    input.declarations.size() == 5 && input.links.size() == 4,
                "unexpected search metadata");
        for (auto [slot, flag] : input.declarations) {
            require(slot && slot < vars.size() && !vars[slot].slot &&
                        flag == (slot == 3 || slot == 4),
                    "invalid search declaration");
            vars[slot] = {flag ? Kind::number : Kind::form, 0, slot};
        }
        constexpr Word bindings[] = {1, 5, 2, 0x01000ed3};
        for (Word i = 0; i < 4; ++i)
            require(input.links[i].variable == (i < 3) && input.links[i].value == bindings[i],
                    "unexpected search reference");
    }

    Word execute(Word button) {
        auto &f = script.body;
        Reader body{f.code};
        parameters(body, 1, [&](Word, Word slot, Word type) {
            require(type == 4 && slot == 1 && button, "invalid search argument");
            vars[slot].data = button;
        });
#ifdef OBSB_AUDIT
        audit::FrameTrace observed(f);
#endif
        Reader start{}, exit{};
        bool loop = false, branch = false, returned = false;
        Word result{};
        for (Word budget = 65536; budget; --budget) {
            auto before = body;
            auto op = body.u16();
            Reader line{body.take(body.u16())};
#ifdef OBSB_AUDIT
            observed.visit(before);
#endif
            if (op == 0x1765) {
                line.expect(1);
                extended(line.field(), true);
            } else if (op == 0x15) {
                auto tag = line.byte();
                require(tag == 's' || tag == 'f', "invalid Set type");
                auto lhs = local(line.u16(), tag == 's' ? Kind::number : Kind::form);
                assign(lhs, classic(line));
            } else if (op == 0x176b) {
                auto end = line.u32();
                require(!loop && !branch && end <= f.code.size() &&
                            end >= f.code.size() - body.tail.size() + 4,
                        "bad search loop");
                Reader back{f.code.subspan(end - 4, 4)};
                require(back.u16() == 0x176c && !back.u16(), "missing Loop");
                start = before;
                exit = {f.code.subspan(end)};
                line.expect(1);
                loop = extended(line.field()).data != 0;
                if (!loop)
                    body = exit;
            } else if (op == 0x176c || op == 0x176e) {
                require(loop, "search loop underflow");
                if (op == 0x176c)
                    require(!branch && body.tail.size() == exit.tail.size(), "wrong Loop");
                body = op == 0x176c ? start : exit;
                loop = branch = false;
            } else if (op == 0x16) {
                require(!branch, "nested search branch");
                branch = true;
                auto count = line.u16();
                if (!classic(line).number())
                    skip(body, count);
            } else if (op == 0x19) {
                require(branch, "misplaced EndIf");
                branch = false;
            } else if (op == 0x1884) {
                require(!returned && !loop && !branch, "misplaced search result");
                line.expect(1);
                result = extended(line.field()).id(Kind::form);
                returned = true;
            } else {
                require(op == 0x11 && returned && !branch && !loop, "invalid search statement");
                line.end();
                body.end();
                return result;
            }
            line.end();
        }
        throw Error("search budget exhausted");
    }
};
} // namespace detail

template <class Backend> Word run(Bytes raw, Word button, Backend &game) {
    Word result{};
    probe::eachScript(raw, 1, [&](const udf::Script &script) {
        result = detail::Machine<Backend>(script, game).execute(button);
    });
    return result;
}
} // namespace bridge::search
