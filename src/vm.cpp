#include "arrays.hpp"

namespace bridge {
namespace {
enum class Kind { number, grid, row };
struct Value {
    double data;
    Kind kind;
    Value(double value = 0, Kind type = Kind::number) : data(value), kind(type) {}
    Value(int value, Kind type = Kind::number) : data(value), kind(type) {}
    double numeric() const {
        require(kind == Kind::number, "expected number");
        return data;
    }
    int number() const {
        double n = numeric();
        require(n >= -32768 && n <= 32767 && n == static_cast<int>(n), "expected short");
        return static_cast<int>(n);
    }
};
struct Stack {
    std::array<Value, 16> values{};
    unsigned size = 0;
    void push(Value v) {
        require(size < values.size(), "stack overflow");
        values[size++] = v;
    }
    Value pop() {
        require(size > 0, "empty stack");
        return values[--size];
    }
    Value finish() {
        require(size == 1, "unbalanced expression");
        return pop();
    }
};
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

struct Machine {
    const Pair &pair;
    QuestArrays &quest;
    Result trace;

    Value variable(Frame &f, Reader &in) const {
        auto type = in.byte();
        auto ref = in.u16();
        auto slot = in.u16();
        if (type == 1 && !ref)
            return {f.local(slot)};
        require(type == 3 && ref == 1 && f.script.ref == pair.quest, "quest reference");
        return {static_cast<int>(quest.resolve(slot)), Kind::grid};
    }
    Value index(Value array, int key) const {
        require(array.kind == Kind::grid || array.kind == Kind::row, "expected array");
        Word id = static_cast<Word>(array.data);
        if (array.kind == Kind::grid)
            return {static_cast<int>(quest.arrays.row(id, key)), Kind::row};
        return {quest.arrays.get(id, key)};
    }
    Value extended(Frame &f, Reader tokens) const {
        Stack st;
        while (tokens.more()) {
            switch (tokens.byte()) {
            case 'B':
                st.push({static_cast<int>(tokens.byte())});
                break;
            case 'V':
                st.push(variable(f, tokens));
                break;
            case 0x18: {
                int key = st.pop().number();
                st.push(index(st.pop(), key));
                break;
            }
            case 0x04: {
                // xOBSE Eval_Eq_Number compares float operands using a strict epsilon.
                float right = static_cast<float>(st.pop().numeric());
                float left = static_cast<float>(st.pop().numeric());
                st.push({std::fabs(left - right) < 0.0001f});
                break;
            }
            case 0x02: {
                int right = st.pop().number();
                st.push({st.pop().number() && right});
                break;
            }
            default:
                throw Error("unknown extender token");
            }
        }
        return st.finish();
    }
    int invoke(Frame &f, Reader &in) {
        require(&f.script == &pair.caller && f.script.ref == pair.callee.id, "call target");
        in.expect(1);
        auto target = in.field();
        target.expect('R');
        require(target.u16() == 1, "reference index");
        target.end();
        in.expect(2);
        std::array<int, 2> args{};
        for (int &arg : args)
            arg = extended(f, in.field()).number();
        in.end();
        require(trace.count < 2, "call budget");
        trace.visits[trace.count++] = {args[0], args[1]};
        return execute(pair.callee, args);
    }
    int command(Frame &f, Word opcode, Reader args) {
        if (opcode == 0x1883)
            return invoke(f, args);
        args.expect(1);
        auto v = extended(f, args.field());
        args.end();
        if (opcode == 0x1767) {
            require(v.kind == Kind::grid, "ar_Size type");
            return static_cast<int>(quest.arrays.size(static_cast<Word>(v.data)));
        }
        require(opcode == 0x1769 || opcode == 0x1884, "unexpected command");
        return v.number();
    }
    static int binary(Word op, int a, int b, Reader &in) {
        switch (op) {
        case '=':
            in.expect('=');
            return a == b;
        case '>':
            in.expect('=');
            return a >= b;
        case '|':
            in.expect('|');
            return a || b;
        case '<':
            return a < b;
        case '+':
        case '-': {
            auto sum = std::int64_t(a) + (op == '+' ? std::int64_t(b) : -std::int64_t(b));
            require(sum >= -32768 && sum <= 32767, "short overflow");
            return static_cast<int>(sum);
        }
        default:
            throw Error("unsupported operation");
        }
    }
    int expression(Frame &f, Reader &line) {
        Reader in{line.take(line.u16())};
        Stack st;
        while (in.more()) {
            in.expect(' ');
            auto op = in.byte();
            if (op == 's')
                st.push({f.local(in.u16())});
            else if (op >= '0' && op <= '9')
                st.push({static_cast<int>(op - '0')});
            else if (op == 'X') {
                auto id = in.u16();
                st.push({command(f, id, {in.take(in.u16())})});
            } else {
                int right = st.pop().number();
                st.push({binary(op, st.pop().number(), right, in)});
            }
        }
        return st.finish().number();
    }
    int execute(const Function &script, std::span<const int> args) {
        Frame f{script};
        Reader body{script.code};
        f.bind(body, args);
        bool inBranch = false, taken = false, seenElse = false, returned = false;
        int result = 0;
        while (body.more()) {
            Word op = body.u16();
            Reader line{body.take(body.u16())};
            if (op == 0x11) {
                require(returned && !inBranch, "missing return or endif");
                line.end();
                body.end();
                return result;
            }
            require(!returned, "unexpected statement after return");
            if (op == 0x15) {
                line.expect('s');
                auto slot = line.u16();
                f.local(slot) = expression(f, line);
            } else if (op == 0x16 || op == 0x18 || op == 0x17) {
                require(!seenElse && (inBranch == (op != 0x16)), "invalid branch");
                inBranch = true;
                seenElse = op == 0x17;
                Word skip = line.u16();
                if (!taken && (seenElse || expression(f, line)))
                    taken = true;
                else {
                    // Count complete statements. An untaken elseif must not read its arrays.
                    line.take(line.tail.size());
                    while (skip--) {
                        require(body.u16() == 0x15, "unsupported branch body");
                        body.take(body.u16());
                    }
                }
            } else if (op == 0x19) {
                require(inBranch, "unpaired endif");
                inBranch = taken = seenElse = false;
            } else if (op == 0x1884) {
                result = command(f, op, line);
                returned = true;
                continue;
            } else
                throw Error("unsupported statement");
            line.end();
        }
        throw Error("missing end block");
    }
};
} // namespace
Result run(const Pair &pair, const Arguments &input, QuestArrays &quest) {
    require(input.direction == 0 || input.direction == 1 || input.direction == 2 ||
                input.direction == 4 || input.direction == 8,
            "invalid direction");
    for (int v : {input.x, input.y, input.direction})
        require(v >= -1000 && v <= 1000, "input range");
    Machine vm{pair, quest, {}};
    std::array args{input.x, input.y, input.direction};
    vm.trace.value = input.direction ? vm.execute(pair.caller, args)
                                     : vm.execute(pair.callee, std::span(args).first(2));
    return vm.trace;
}
} // namespace bridge
