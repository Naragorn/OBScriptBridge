#include "chain.hpp"
#include "chain_numbers.hpp"
#include "frame.hpp"
#ifdef OBSB_AUDIT
#include "dispatch.hpp"
#endif
#include "generator.hpp"
#include "rooms.hpp"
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
bool arraySlot(const Session &s, Word slot) {
    std::span<const Word> ids = slots;
    if (s.runtime && s.runtime->rooms)
        ids = rooms::slots;
    else if (s.runtime)
        ids = generator::slots;
    require(std::find(ids.begin(), ids.end(), slot) != ids.end(), "unknown chain slot");
    return rooms::isArray(slot);
}

enum class Kind { number, local, scalar, root, child, cell, key, constructed };
struct Value {
    Kind kind;
    int data;
    int key = 0;
};
Value constant(int n) {
    return {Kind::number, n};
}

template <class T> struct Stack {
    std::array<T, 16> stack{};
    unsigned count{};
    void push(T v) {
        require(count < stack.size(), "too many operands");
        stack[count++] = v;
    }
    T pop() {
        require(count != 0, "missing operand");
        return stack[--count];
    }
    T finish() {
        require(count == 1, "unbalanced expression");
        return pop();
    }
};

using ScriptFrame = LocalFrame<double, 27>;
struct Machine {
    Session &s;
    ScriptFrame f;
    std::span<const int> rolls;
    Trace trace{};

    unsigned nesting{};
    Word questRef() const {
        if (f.script.id == initializer)
            return 4;
        return (f.script.id == generator::tiles || f.script.id == rooms::position) ? 2 : 1;
    }
    int number(Value v) {
        switch (v.kind) {
        case Kind::number:
            return v.data;
        case Kind::local:
            return integer(f.local(v.data));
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
        if (s.arrays.isMap(id))
            return {Kind::key, static_cast<int>(id), key};
        bool parent = v.kind == Kind::root && (v.data == 1465 || v.data == 1673 || v.data == 1694);
        return {parent ? Kind::child : Kind::cell, static_cast<int>(id), key};
    }
    Value variable(Reader &in) const {
        auto type = in.byte(), ref = in.u16(), slot = in.u16();
        if (!ref) {
            require(type == (rooms::isFloat(f.script.id, slot) ? 0u : 1u), "wrong local type");
            return {Kind::local, static_cast<int>(slot)};
        }
        require(ref == questRef(), "wrong quest reference");
        bool root = arraySlot(s, slot);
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
        } else if (target.kind == Kind::key) {
            s.arrays.putKey(target.data, target.key, n);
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
        if (op == 0x1874) {
            require(s.runtime, "missing map context");
            args.expect(2);
            auto id = array(extended(args.field()));
            auto key = number(extended(args.field()));
            args.end();
            bool present = s.arrays.hasKey(id, key);
            if (!present)
                ++s.runtime->counters.misses;
            return constant(present);
        }
        require(op == 0x1766 && args.u16() == 1, "expected ar_Construct");
        auto text = args.take(args.u16());
        std::string_view kind(reinterpret_cast<const char *>(text.data()), text.size());
        require(kind == "Array" || (s.runtime && kind == "Map"), "unsupported array kind");
        args.end();
        ++trace.constructs;
        auto id = kind == "Map" ? s.arrays.constructMap() : s.arrays.construct();
        return {Kind::constructed, static_cast<int>(id)};
    }
    static int binary(Word op, int left, int right) {
        switch (op) {
        case 0x01:
            return left || right;
        case 0x02:
            return left && right;
        case 0x04:
            return left == right;
        case 0x05:
            return left != right;
        case 0x06:
            return left > right;
        case 0x07:
            return left < right;
        case 0x09:
            return left <= right;
        case 0x0b:
            return left & right;
        case 0x0c:
        case 0x0d:
            require(left >= 0 && right >= 0 && right <= 15, "invalid shift");
            return integer(op == 0x0c ? left << right : left >> right);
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
        Stack<Value> st;
        while (in.more()) {
            auto op = in.byte();
            if (op == 'V')
                st.push(variable(in));
            else if (op == 'B')
                st.push(constant(in.byte()));
            else if (op == 'I')
                st.push(constant(integer(in.u16())));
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
        in.expect(1);
        auto target = in.field();
        target.expect('R');
        Word ref = target.u16();
        target.end();
        auto count = in.byte();
        std::array<double, 7> arguments{};
        require(count <= arguments.size(), "call argument limit");
        for (Word i = 0; i < count; ++i) {
            auto arg = extended(in.field());
            arguments[i] = arg.kind == Kind::local ? f.local(arg.data) : number(arg);
        }
        in.end();
        if (f.script.id == alcove) {
            require(!trace.direction && count == 3 && ref == 2 && f.script.ref == s.pair.caller.id,
                    "wrong sides reference");
            auto dir = integer(arguments[2]);
            require(dir != 0, "invalid sides direction");
            trace.direction = dir;
            trace.sides = run(s.pair, {integer(arguments[0]), integer(arguments[1]), dir}, s.quest);
            return trace.sides.value;
        }
        require(s.runtime && nesting < 8, "unexpected nested call");
        auto &base = s.runtime->scripts;
        auto *ctx = s.runtime->rooms;
        auto &script =
            ctx ? ctx->program.lookup(base, f.script.id, ref) : base.lookup(f.script.id, ref);
        if (f.script.id == generator::scheduler && script.id == generator::parent) {
            int id = integer(arguments[0]), d = integer(arguments[1]);
            require(count == 2 && (ctx ? (id >= 1 && id < 30) : id == 1), "unexpected digger");
            require(d == 1 || d == 2 || d == 4 || d == 8, "unexpected tunnel direction");
            if (ctx)
                ctx->moves.emplace_back(id, d);
            s.runtime->route.push_back(static_cast<char>('0' + d));
        }
        Machine child{s, ScriptFrame{script}, {}};
        child.nesting = nesting + 1;
        child.execute({script.code}, std::span(arguments).first(count));
        return child.trace.result;
    }
    double commandNumber(Reader &args) {
        auto type = args.byte();
        if (type == 'z')
            return real(args);
        auto id = args.u16();
        require(type == (rooms::isFloat(f.script.id, id) ? 'f' : 's'), "bad numeric operand");
        return f.local(id);
    }
    double command(Word op, Reader args) {
        double result;
        if (op == 0x1416 || op == 0x1417) {
            require(s.runtime && s.runtime->rooms, "unexpected room math");
            require(args.u16() == (op == 0x1416 ? 1u : 2u), "invalid math arity");
            double n = commandNumber(args);
            if (op == 0x1416)
                result = std::abs(n);
            else {
                double upper = commandNumber(args);
                result = rangeDraw(n, upper, s.runtime->rooms->fraction(f.script.id));
            }
        } else if (op == 0x1769) {
            args.expect(1);
            result = number(extended(args.field()));
        } else if (op == 0x1767) {
            args.expect(1);
            result = s.arrays.packedSize(array(extended(args.field())));
        } else if (op == 0x1883)
            result = invoke(args);
        else {
            require(op == 0x104d, "unsupported classic command");
            if (s.runtime)
                result = s.runtime->percent(f.script.id, trace.draws);
            else {
                require(!rolls.empty(), "missing percent input");
                result = rolls.front();
                rolls = rolls.subspan(1);
            }
            require(result >= 0 && result < 100, "invalid percent input");
            ++trace.draws;
        }
        args.end();
        return result;
    }
    double expression(Reader &line) {
        Reader in{line.take(line.u16())};
        Stack<double> st;
        while (in.more()) {
            in.expect(' ');
            auto op = in.tail.empty() ? 0 : in.tail.front();
            if (op >= '0' && op <= '9') {
                st.push(decimal(in));
                continue;
            }
            in.byte();
            if (op == 's' || op == 'f') {
                Word slot = in.u16();
                require(rooms::isFloat(f.script.id, slot) == (op == 'f'), "wrong operand type");
                st.push(f.local(slot));
            } else if (op == 'r') {
                require(in.u16() == questRef(), "wrong scalar quest");
                in.expect('s');
                auto id = in.u16();
                require(!arraySlot(s, id), "not a scalar");
                st.push(integer(s.host.read(id)));
            } else if (op == 'X') {
                auto cmd = in.u16();
                st.push(command(cmd, {in.take(in.u16())}));
            } else if (op == '~')
                st.push(-st.pop());
            else {
                auto right = st.pop();
                st.push(classic(op, st.pop(), right, in));
            }
        }
        auto n = st.finish();
        require(std::isfinite(n), "nonfinite expression");
        return n;
    }
    void set(Reader &line) {
        auto op = line.byte();
        if (op == 's' || op == 'f') {
            auto slot = line.u16();
            require(rooms::isFloat(f.script.id, slot) == (op == 'f'), "wrong Set target type");
            auto n = expression(line);
            f.local(slot) = op == 'f' ? n : localInteger(n);
            return;
        }
        require((s.runtime || f.script.id == eventIds) && op == 'r' && line.u16() == questRef(),
                "unexpected set destination");
        line.expect('s');
        Word slot = line.u16();
        require(!arraySlot(s, slot) && (s.runtime || slot != 1819), "invalid scalar destination");
        int n = integer(expression(line));
        if (s.runtime && s.runtime->rooms && slot == 1483) {
            require(n >= 0 && n < 30, "invalid digger count");
            auto &peak = s.runtime->rooms->peak;
            peak = std::max(peak, n);
        }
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
    struct Loops {
        struct Loop {
            Reader start;
            Word end;
            unsigned depth;
        };
        std::array<Loop, 2> frames{};
        unsigned count{};
    };
    void loop(Loops &loops, Word op, Reader start, Reader &line, Reader &body, unsigned depth) {
        bool roomLoop = f.script.id == rooms::fit || f.script.id == rooms::create ||
                        f.script.id == rooms::actors || f.script.id == rooms::treasure;
        require(s.runtime &&
                    (f.script.id == generator::scheduler || (s.runtime->rooms && roomLoop)),
                "unexpected loop");
        auto offset = f.script.code.size() - body.tail.size();
        if (op == 0x176c) {
            require(loops.count, "unpaired loop");
            auto loop = loops.frames[--loops.count];
            require(loop.end == offset && loop.depth == depth, "wrong loop boundary");
            body = loop.start;
            return;
        }
        Word end = line.u32();
        require(loops.count < loops.frames.size() && end >= offset + 4 &&
                    end <= f.script.code.size(),
                "bad while offset");
        Reader back{f.script.code.subspan(end - 4, 4)};
        require(back.u16() == 0x176c && back.u16() == 0, "missing loop terminator");
        line.expect(1);
        if (number(extended(line.field())))
            loops.frames[loops.count++] = {start, end, depth};
        else
            body.take(end - offset);
    }
    void execute(Reader body, std::span<const double> args) {
#ifdef OBSB_AUDIT
        audit::FrameTrace observed(f.script);
#endif
        if (s.runtime)
            s.runtime->enter(f.script.id);
        const bool block = f.script.id == initializer || f.script.id == eventIds ||
                           f.script.id == generator::tiles;
        if (block)
            require(args.empty(), "fragment has no arguments");
        else
            f.bind(body, args, rooms::isFloat);
        struct Branch {
            bool taken{}, fallback{};
        };
        std::array<Branch, 8> branches{};
        unsigned depth = 0;
        Loops loops;
        while (body.more()) {
#ifdef OBSB_AUDIT
            observed.visit(body);
#endif
            if (s.runtime) {
                require(s.runtime->remaining != 0, "generator statement budget exhausted");
                --s.runtime->remaining;
            }
            auto start = body;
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
            } else if (op == 0x176b || op == 0x176c) {
                loop(loops, op, start, line, body, depth);
            } else if (op == 0x1883) {
                invoke(line);
            } else if (op == 0x1884) {
                line.expect(1);
                trace.result = number(extended(line.field()));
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
                require(!block && !depth && !loops.count, "invalid function end");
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
    require(arraySlot(*this, slot), "not an array variable");
    auto id = integer(host.read(slot));
    require(id >= 0 && (!id || arrays.isMap(id) || arrays.packedSize(id) >= 0),
            "unknown chain array");
    return static_cast<Word>(id);
}

Trace Session::execute(const Function &script, std::initializer_list<int> args,
                       std::initializer_list<int> rolls) {
    for (int value : args)
        integer(value);
    Machine vm{*this, ScriptFrame{script}, rolls};
    std::array<double, 7> parameters{};
    require(args.size() <= parameters.size(), "argument limit");
    std::copy(args.begin(), args.end(), parameters.begin());
    vm.execute({script.code}, std::span(parameters).first(args.size()));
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
