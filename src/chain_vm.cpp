#include "chain.hpp"
#include "frame.hpp"
#include <algorithm>
#include <string_view>

namespace bridge::chain {
namespace {
constexpr Word initializer = 0x014bf478, dig = 0x014c986f, eventIds = 0x01513625,
               alcove = 0x0151bf48;
constexpr Word first = 392, after = 5959;
int integer(double value) {
    require(value >= -32768 && value <= 32767 && value == static_cast<int>(value),
            "expected short value");
    return static_cast<int>(value);
}
size_t indexOf(Word slot) {
    auto it = std::find(slots.begin(), slots.end(), slot);
    require(it != slots.end(), "unknown chain slot");
    return it - slots.begin();
}

enum class Kind { number, local, scalar, root, child, cell, constructed };
struct Value {
    Kind kind;
    int data;
    int key = 0;
};
Value constant(int n) {
    return {Kind::number, n};
}

struct Stack {
    std::array<Value, 16> stack{};
    unsigned count{};
    void push(Value v) {
        require(count < stack.size(), "too many operands");
        stack[count++] = v;
    }
    Value pop() {
        require(count != 0, "missing operand");
        return stack[--count];
    }
    Value finish() {
        require(count == 1, "unbalanced expression");
        return pop();
    }
};

struct Machine {
    Session &s;
    Frame f;
    std::span<const int> rolls;
    Trace trace{};

    Word questRef() const { return f.script.id == initializer ? 4 : 1; }
    int number(Value v) {
        switch (v.kind) {
        case Kind::number:
            return v.data;
        case Kind::local:
            return f.local(v.data);
        case Kind::scalar:
            return integer(s.host.read(v.data));
        case Kind::cell:
            return integer(s.arrays.get(v.data, v.key));
        default:
            throw Error("not numeric");
        }
    }
    Word array(Value v) const {
        if (v.kind == Kind::root)
            return s.root(v.data);
        require(v.kind == Kind::child, "expected packed array");
        return s.arrays.row(v.data, v.key);
    }
    Value subscript(Value v, int key) const {
        auto id = array(v);
        bool parent = v.kind == Kind::root && indexOf(v.data) < 3;
        return {parent ? Kind::child : Kind::cell, static_cast<int>(id), key};
    }
    Value variable(Reader &in) const {
        auto type = in.byte(), ref = in.u16(), slot = in.u16();
        if (type == 1 && !ref)
            return {Kind::local, static_cast<int>(slot)};
        require(ref == questRef(), "wrong quest reference");
        bool root = indexOf(slot) < 9;
        require(type == (root ? 3u : 1u), "wrong variable type");
        return {root ? Kind::root : Kind::scalar, static_cast<int>(slot)};
    }
    void assign(Value target, Value value) {
        if (value.kind == Kind::constructed) {
            if (target.kind == Kind::root) {
                require(!s.root(target.data), "occupied array slot");
                s.host.write(target.data, value.data);
                require(s.root(target.data) == static_cast<Word>(value.data),
                        "array readback failed");
            } else {
                require(target.kind == Kind::child, "expected child destination");
                s.arrays.append(target.data, target.key, value.data);
            }
            return;
        }
        int n = number(value);
        if (target.kind == Kind::local)
            f.local(target.data) = n;
        else if (target.kind == Kind::cell) {
            s.arrays.put(target.data, target.key, n);
            ++trace.writes;
        } else
            throw Error("invalid assignment");
    }
    Value nested(Reader &in) {
        require(in.u16() == 0, "unexpected command reference");
        auto op = in.u16();
        auto args = in.field();
        if (op == 0x1767) {
            args.expect(1);
            auto tokens = args.field();
            tokens.expect('V');
            auto ref = variable(tokens);
            tokens.end();
            args.end();
            return constant(s.arrays.packedSize(array(ref)));
        }
        require(op == 0x1766 && args.u16() == 1 && args.u16() == 5, "expected ar_Construct Array");
        for (char c : std::string_view("Array"))
            args.expect(c);
        args.end();
        ++trace.constructs;
        return {Kind::constructed, static_cast<int>(s.arrays.construct())};
    }
    static int binary(Word op, int left, int right) {
        switch (op) {
        case 0x02:
            return left && right;
        case 0x04:
            return left == right;
        case 0x05:
            return left != right;
        case 0x0a:
            return left | right;
        case 0x0e:
            return integer(left + right);
        case 0x0f:
            return integer(left - right);
        default:
            throw Error("unsupported extended operation");
        }
    }
    Value extended(Reader in, bool assignment = false) {
        Stack st;
        while (in.more()) {
            auto op = in.byte();
            if (op == 'V')
                st.push(variable(in));
            else if (op == 'B')
                st.push(constant(in.byte()));
            else if (op == 'X')
                st.push(nested(in));
            else if (op == 0x14)
                st.push(constant(-number(st.pop())));
            else if (op == 0x18) {
                auto key = number(st.pop());
                st.push(subscript(st.pop(), key));
            } else if (!op) {
                require(assignment, "unexpected assignment");
                in.end();
                auto value = st.pop();
                assign(st.finish(), value);
                return constant(0);
            } else {
                int right = number(st.pop());
                st.push(constant(binary(op, number(st.pop()), right)));
            }
        }
        require(!assignment, "missing assignment");
        return st.finish();
    }
    void resize(Reader &in) {
        in.expect(3);
        auto id = array(extended(in.field()));
        auto size = number(extended(in.field()));
        auto pad = number(extended(in.field()));
        in.end();
        s.arrays.resize(id, size, pad);
        ++trace.resizes;
    }
    int invoke(Reader &in) {
        require(f.script.id == alcove && !trace.direction, "unexpected nested call");
        in.expect(1);
        auto target = in.field();
        target.expect('R');
        require(target.u16() == 2 && f.script.ref == s.pair.caller.id, "wrong sides reference");
        target.end();
        in.expect(3);
        int x = number(extended(in.field()));
        int y = number(extended(in.field()));
        int dir = number(extended(in.field()));
        require(dir != 0, "invalid sides direction");
        trace.direction = dir;
        trace.sides = run(s.pair, {x, y, dir}, s.quest);
        return trace.sides.value;
    }
    int command(Word op, Reader args) {
        int result;
        if (op == 0x1769) {
            args.expect(1);
            result = number(extended(args.field()));
        } else if (op == 0x1883)
            result = invoke(args);
        else {
            require(op == 0x104d && !rolls.empty(), "missing percent input or bad command");
            result = rolls.front();
            require(result >= 0 && result < 100, "invalid percent input");
            rolls = rolls.subspan(1);
            ++trace.draws;
        }
        args.end();
        return result;
    }
    static int classic(Word op, int a, int b, Reader &in) {
        switch (op) {
        case '=':
            in.expect('=');
            return a == b;
        case '<':
            return a < b;
        case '>':
            return a > b;
        case '+':
            return integer(a + b);
        case '-':
            return integer(a - b);
        default:
            throw Error("unsupported classic operator");
        }
    }
    int expression(Reader &line) {
        Reader in{line.take(line.u16())};
        Stack st;
        while (in.more()) {
            in.expect(' ');
            auto op = in.byte();
            if (op == 's')
                st.push(constant(f.local(in.u16())));
            else if (op == 'r') {
                require(in.u16() == questRef(), "wrong scalar quest");
                in.expect('s');
                auto id = in.u16();
                require(indexOf(id) >= 9, "not a scalar");
                st.push(constant(integer(s.host.read(id))));
            } else if (op == 'X') {
                auto cmd = in.u16();
                st.push(constant(command(cmd, {in.take(in.u16())})));
            } else if (op >= '0' && op <= '9') {
                int n = op - '0';
                while (in.more() && in.tail.front() >= '0' && in.tail.front() <= '9')
                    n = integer(n * 10 + int(in.byte()) - '0');
                st.push(constant(n));
            } else {
                auto right = number(st.pop());
                st.push(constant(classic(op, number(st.pop()), right, in)));
            }
        }
        return number(st.finish());
    }
    void set(Reader &line) {
        auto op = line.byte();
        if (op == 's') {
            auto slot = line.u16();
            f.local(slot) = expression(line);
            return;
        }
        require(f.script.id == eventIds && op == 'r' && line.u16() == 1,
                "unexpected set destination");
        line.expect('s');
        Word slot = line.u16();
        require(indexOf(slot) >= 10, "unexpected event ID slot");
        int n = expression(line);
        s.host.write(slot, n);
        require(s.host.read(slot) == n, "event code readback");
    }
    // Branch lengths count statements, including nested branches. An endif
    // inside the skipped body is not a valid destination for its parent.
    static Reader branchTarget(Reader body, Word count) {
        unsigned depth = 0;
        while (count--) {
            auto op = body.u16();
            require(op != 0x11, "branch crosses function end");
            body.take(body.u16());
            if (op == 0x16)
                ++depth;
            else if (op >= 0x17 && op <= 0x19) {
                require(depth > 0, "branch passes its end");
                if (op == 0x19)
                    --depth;
            }
        }
        auto label = body;
        auto next = label.u16();
        require(!depth && next >= 0x17 && next <= 0x19, "invalid branch target");
        return body;
    }
    void execute(Reader body, std::span<const int> args) {
        const bool block = f.script.id == initializer || f.script.id == eventIds;
        if (block)
            require(args.empty(), "fragment has no arguments");
        else
            f.bind(body, args);
        struct Branch {
            bool taken{}, fallback{};
        };
        std::array<Branch, 8> branches{};
        unsigned depth = 0;
        while (body.more()) {
            auto op = body.u16();
            Reader line{body.take(body.u16())};
            if (op == 0x16 || op == 0x17 || op == 0x18) {
                if (op == 0x16) {
                    require(depth < branches.size(), "branch depth exceeded");
                    branches[depth++] = {};
                }
                require(depth && !branches[depth - 1].fallback, "misplaced branch");
                auto &b = branches[depth - 1];
                b.fallback = op == 0x17;
                auto jump = branchTarget(body, line.u16());
                if (!b.taken && (b.fallback || expression(line)))
                    b.taken = true;
                else {
                    line.take(line.tail.size());
                    body = jump;
                }
            } else if (op == 0x19) {
                require(depth, "misplaced endif");
                --depth;
            } else if (op == 0x15)
                set(line);
            else if (op == 0x1765) {
                line.expect(1);
                extended(line.field(), true);
            } else if (op == 0x18a2)
                resize(line);
            else if (op == 0x1e) {
                require(!block, "return inside initializer");
                line.end();
                return;
            } else if (op == 0x11) {
                require(!block && !depth, "invalid function end");
                line.end();
                body.end();
                return;
            } else
                throw Error("unknown chain statement");
            line.end();
        }
        require(block && !depth, "incomplete chain fragment");
    }
};
} // namespace

Word Session::root(Word slot) const {
    require(indexOf(slot) < 9, "not an array variable");
    auto id = integer(host.read(slot));
    require(id >= 0 && (!id || arrays.packedSize(id) >= 0), "unknown chain array");
    return static_cast<Word>(id);
}

Trace Session::execute(const Function &script, std::initializer_list<int> args,
                       std::initializer_list<int> rolls) {
    for (int value : args)
        integer(value);
    Machine vm{*this, Frame{script}, rolls};
    vm.execute({script.code}, args);
    return vm.trace;
}

Program decode(Bytes raw, Bytes tunnel, Bytes events, const Pair &pair) {
    Reader in{raw}, movement{tunnel};
    require(in.u32() == 0x34434f4d && in.u32() == initializer && in.u32() == pair.quest &&
                in.u32() == 4 && in.u32() == first && in.u32() == after,
            "invalid initializer layout");
    require(in.u32() == alcove && in.u32() == pair.caller.id && in.u32() == 775,
            "bad alcove links");
    auto init = in.take(7608);
    auto caller = in.take(775);
    in.end();
    auto writer = function(movement);
    movement.end();
    require(writer.id == dig && writer.ref == pair.quest && writer.locals == 16 &&
                writer.code.size() == 577 && events.size() == 45 && pair.caller.id == 0x0151bf49 &&
                pair.callee.id == 0x0151bf4a,
            "unexpected chain dependency");
    return {{initializer, pair.quest, 1, init.subspan(first, after - first)},
            writer,
            {eventIds, pair.quest, 0, events},
            {alcove, pair.caller.id, 4, caller}};
}
} // namespace bridge::chain
