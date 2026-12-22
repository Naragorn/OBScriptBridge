#include "chain.hpp"
#include "chain_numbers.hpp"
#include "effect_command.hpp"
#include "frame.hpp"
#include "object_command.hpp"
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

using udf::Datum;
enum class Kind { direct, number, local, scalar, root, child, cell, key, constructed };
struct Value {
    Kind kind;
    int data;
    int key = 0;
    Datum direct{};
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
    Session *context;
    Session &session() const {
        require(context, "unbound session");
        return *context;
    }
    ScriptFrame f;
    std::span<const int> rolls;
    Trace trace{};

    unsigned nesting{};
    udf::Activation *typed{};
    Word *remaining{};
    bool isEvent{};

    Datum local(Word slot) { return typed ? typed->read(slot) : Datum(f.local(slot)); }
    bool isFloatToken(Word slot) const {
        return typed ? typed->type(slot) != udf::Type::integer : rooms::isFloat(f.script.id, slot);
    }
    Datum scalar(Value v) {
        if (v.kind == Kind::direct)
            return v.direct;
        if (v.kind == Kind::local)
            return local(v.data);
        return number(v);
    }
    static Datum runTyped(const udf::Environment &env, const udf::Script &script,
                          std::span<const Datum> args, unsigned depth, Word &budget) {
        require(depth < 8, "invalid function context or call depth");
        udf::Activation activation(env, script);
        Reader body{script.body.code};
        activation.bind(body, args);
        Machine child{nullptr, ScriptFrame{script.body}, {}};
        child.nesting = depth + 1;
        child.remaining = &budget;
        child.typed = &activation;
        child.execute(body, {});
        return activation.result;
    }
    // Persistent locals change only if the whole event completes.
    static void runEvent(const udf::Environment &env, const udf::Script &script,
                         udf::Instance &state, Word type, Word &budget) {
        udf::Activation activation(env, script);
        auto owner = env.context().caller(env);
        activation.restore(state, owner);
        Reader body{script.body.code};
        eventBlock(body, type);
        Machine vm{nullptr, ScriptFrame{script.body}, {}};
        vm.nesting = 1;
        vm.remaining = &budget;
        vm.typed = &activation;
        vm.isEvent = true;
        vm.execute(body, {});
        activation.store(state, owner);
    }
    Word questRef() const {
        require(!typed, "unbound quest access");
        if (f.script.id == initializer)
            return 4;
        return (f.script.id == generator::tiles || f.script.id == rooms::position) ? 2 : 1;
    }
    int number(Value v) {
        switch (v.kind) {
        case Kind::number:
            return v.data;
        case Kind::direct:
        case Kind::local:
            return integer(scalar(v).number());
        case Kind::scalar:
            return integer(session().host.read(v.data));
        case Kind::cell:
            return integer(session().arrays.get(v.data, v.key));
        default:
            throw Error("not numeric");
        }
    }
    Word array(Value v) const {
        if (v.kind == Kind::root)
            return session().root(v.data);
        require(v.kind == Kind::child, "expected packed array");
        return session().arrays.row(v.data, v.key);
    }
    Value subscript(Value v, int key) const {
        auto id = array(v);
        if (session().arrays.isMap(id))
            return {Kind::key, static_cast<int>(id), key};
        bool parent = v.kind == Kind::root && (v.data == 1465 || v.data == 1673 || v.data == 1694);
        return {parent ? Kind::child : Kind::cell, static_cast<int>(id), key};
    }
    Value variable(Reader &in) const {
        auto type = in.byte(), ref = in.u16(), slot = in.u16();
        if (!ref) {
            auto expected = typed ? static_cast<Word>(typed->type(slot))
                                  : (rooms::isFloat(f.script.id, slot) ? 0u : 1u);
            require(type == expected, "wrong local type");
            return {Kind::local, static_cast<int>(slot)};
        }
        require(ref == questRef(), "wrong quest reference");
        bool root = arraySlot(session(), slot);
        require(type == (root ? 3u : 1u), "wrong variable type");
        return {root ? Kind::root : Kind::scalar, static_cast<int>(slot)};
    }
    void assign(Value target, Value value) {
        if (typed) {
            require(target.kind == Kind::local, "expected local destination");
            typed->write(target.data, scalar(value));
            return;
        }
        if (value.kind == Kind::constructed) {
            if (target.kind == Kind::root) {
                require(!session().root(target.data), "occupied array slot");
                session().host.write(target.data, value.data);
                require(session().root(target.data) == static_cast<Word>(value.data),
                        "array readback failed");
            } else {
                require(target.kind == Kind::child, "expected child destination");
                session().arrays.append(target.data, target.key, value.data);
            }
            return;
        }
        int n = number(value);
        if (target.kind == Kind::local)
            f.local(target.data) = n;
        else if (target.kind == Kind::cell) {
            session().arrays.put(target.data, target.key, n);
            ++trace.writes;
        } else if (target.kind == Kind::key) {
            session().arrays.putKey(target.data, target.key, n);
            ++trace.writes;
        } else
            throw Error("invalid assignment");
    }
    Value nested(Reader &in) {
        auto receiver = in.u16();
        auto op = in.u16();
        auto args = in.field();
        if (typed && (receiver || op == udf::compareModelPath))
            return {Kind::direct, 0, 0, udf::objectCommand(*typed, receiver, op, args, true)};
        require(!receiver, "unexpected command reference");
        if (udf::contextCommand(typed, receiver, op))
            return {Kind::direct, 0, 0, udf::contextReference(*typed, op, args)};
        if (typed) {
            require(op == 0x1883, "unsupported function expression command");
            return {Kind::direct, 0, 0, invoke(args)};
        }
        if (op == 0x1767) {
            args.expect(1);
            auto tokens = args.field();
            tokens.expect('V');
            auto ref = variable(tokens);
            tokens.end();
            args.end();
            return constant(session().arrays.packedSize(array(ref)));
        }
        if (op == 0x1874) {
            require(session().runtime, "missing map context");
            args.expect(2);
            auto id = array(extended(args.field()));
            auto key = number(extended(args.field()));
            args.end();
            bool present = session().arrays.hasKey(id, key);
            if (!present)
                ++session().runtime->counters.misses;
            return constant(present);
        }
        require(op == 0x1766 && args.u16() == 1, "expected ar_Construct");
        auto text = args.take(args.u16());
        std::string_view kind(reinterpret_cast<const char *>(text.data()), text.size());
        require(kind == "Array" || (session().runtime && kind == "Map"), "unsupported array kind");
        args.end();
        ++trace.constructs;
        auto id = kind == "Map" ? session().arrays.constructMap() : session().arrays.construct();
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
            else if (op == 'R' && typed)
                st.push({Kind::direct, 0, 0, typed->reference(in.u16())});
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
            } else if (typed && op == 0x15) {
                st.push(constant(!scalar(st.pop()).truth()));
            } else if (typed && (op == 1 || op == 2)) {
                bool right = scalar(st.pop()).truth();
                bool left = scalar(st.pop()).truth();
                st.push(constant(op == 1 ? left || right : left && right));
            } else if (typed && (op == 4 || op == 5)) {
                auto right = scalar(st.pop());
                st.push(constant(scalar(st.pop()).equals(right) == (op == 4)));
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
        session().arrays.resize(id, size, pad);
        ++trace.resizes;
    }
    Datum invoke(Reader &in) {
        in.expect(1);
        auto target = in.field();
        target.expect('R');
        Word ref = target.u16();
        target.end();
        auto count = in.byte();
        if (typed) {
            // Arguments can contain X Call expressions before the callee starts.
            require(nesting < 8, "nested argument limit");
            auto source = typed->target(ref);
            auto &env = typed->env;
            bool external = env.hasWorld() && env.context().binds(source);
            auto *script = external ? nullptr : &env.lookup(source);
            std::array<Datum, udf::maxArgs> values{};
            require(count <= values.size(), "call argument limit");
            ++nesting;
            for (Word i = 0; i < count; ++i)
                values[i] = scalar(extended(in.field()));
            --nesting;
            in.end();
            auto args = std::span(values).first(count);
            if (script)
                return runTyped(env, *script, args, nesting, *remaining);
            auto result = env.context().invoke(env, source, args);
            if (result.isForm())
                env.check(result.form());
            return result;
        }
        std::array<double, 7> arguments{};
        require(count <= arguments.size(), "call argument limit");
        for (Word i = 0; i < count; ++i) {
            auto arg = extended(in.field());
            arguments[i] = arg.kind == Kind::local ? f.local(arg.data) : number(arg);
        }
        in.end();
        if (f.script.id == alcove) {
            require(!trace.direction && count == 3 && ref == 2 &&
                        f.script.ref == session().pair.caller.id,
                    "wrong sides reference");
            auto dir = integer(arguments[2]);
            require(dir != 0, "invalid sides direction");
            trace.direction = dir;
            trace.sides = run(session().pair, {integer(arguments[0]), integer(arguments[1]), dir},
                              session().quest);
            return trace.sides.value;
        }
        require(session().runtime && nesting < 8, "unexpected nested call");
        auto &base = session().runtime->scripts;
        auto *ctx = session().runtime->rooms;
        auto &script =
            ctx ? ctx->program.lookup(base, f.script.id, ref) : base.lookup(f.script.id, ref);
        if (f.script.id == generator::scheduler && script.id == generator::parent) {
            int id = integer(arguments[0]), d = integer(arguments[1]);
            require(count == 2 && (ctx ? (id >= 1 && id < 30) : id == 1), "unexpected digger");
            require(d == 1 || d == 2 || d == 4 || d == 8, "unexpected tunnel direction");
            if (ctx)
                ctx->moves.emplace_back(id, d);
            session().runtime->route.push_back(static_cast<char>('0' + d));
        }
        Machine child{context, ScriptFrame{script}, {}};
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
    Datum command(Word op, Reader args, Word receiver = 0) {
        if (typed && (receiver || op == udf::compareModelPath))
            return udf::objectCommand(*typed, receiver, op, args);
        if (op == 0x1883)
            return invoke(args);
        if (typed) {
            require(op == 0x1769, "unsupported function command");
            args.expect(1);
            auto value = scalar(extended(args.field()));
            args.end();
            return value.truth();
        }
        double result;
        if (op == 0x1416 || op == 0x1417) {
            require(session().runtime && session().runtime->rooms, "unexpected room math");
            require(args.u16() == (op == 0x1416 ? 1u : 2u), "invalid math arity");
            double n = commandNumber(args);
            if (op == 0x1416)
                result = std::abs(n);
            else {
                double upper = commandNumber(args);
                result = rangeDraw(n, upper, session().runtime->rooms->fraction(f.script.id));
            }
        } else if (op == 0x1769) {
            args.expect(1);
            result = number(extended(args.field()));
        } else if (op == 0x1767) {
            args.expect(1);
            result = session().arrays.packedSize(array(extended(args.field())));
        } else {
            require(op == 0x104d, "unsupported classic command");
            if (session().runtime)
                result = session().runtime->percent(f.script.id, trace.draws);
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
    static Datum combine(Word op, Datum a, Datum b, Reader &in) {
        if (a.isForm() || b.isForm()) {
            if (op == '&' || op == '|') {
                in.expect(op);
                return op == '&' ? (a.truth() && b.truth()) : (a.truth() || b.truth());
            }
            require(op == '=' || op == '!', "unsupported form operator");
            in.expect('=');
            return a.equals(b) == (op == '=');
        }
        return classic(op, a.number(), b.number(), in);
    }
    Datum expression(Reader &line) {
        Reader in{line.take(line.u16())};
        Stack<Datum> st;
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
                require(isFloatToken(slot) == (op == 'f'), "wrong operand type");
                st.push(local(slot));
            } else if (op == 'Z' && typed)
                st.push(typed->reference(in.u16()));
            else if (op == 'r' && typed) {
                auto receiver = in.u16();
                require(receiver, "empty object command receiver");
                auto token = in.byte();
                if (token == 's') {
                    auto owner = typed->reference(receiver);
                    require(owner.id(), "null scalar owner");
                    st.push(typed->env.context().scalar(owner.id(), in.u16()));
                } else {
                    require(token == 'X', "unexpected reference operand");
                    auto cmd = in.u16();
                    st.push(command(cmd, {in.take(in.u16())}, receiver));
                }
            } else if (op == 'r') {
                require(in.u16() == questRef(), "wrong scalar quest");
                in.expect('s');
                auto id = in.u16();
                require(!arraySlot(session(), id), "not a scalar");
                st.push(integer(session().host.read(id)));
            } else if (op == 'X') {
                auto cmd = in.u16();
                st.push(command(cmd, {in.take(in.u16())}));
            } else if (op == '~')
                st.push(-st.pop().number());
            else {
                auto right = st.pop();
                st.push(combine(op, st.pop(), right, in));
            }
        }
        return st.finish();
    }
    void set(Reader &line) {
        auto op = line.byte();
        if (op == 's' || op == 'f') {
            auto slot = line.u16();
            require(isFloatToken(slot) == (op == 'f'), "wrong Set target type");
            auto result = expression(line);
            if (typed)
                typed->write(slot, result, true);
            else {
                auto n = result.number();
                f.local(slot) = op == 'f' ? n : localInteger(n);
            }
            return;
        }
        require((session().runtime || f.script.id == eventIds) && op == 'r' &&
                    line.u16() == questRef(),
                "unexpected set destination");
        line.expect('s');
        Word slot = line.u16();
        require(!arraySlot(session(), slot) && (session().runtime || slot != 1819),
                "invalid scalar destination");
        int n = integer(expression(line).number());
        if (session().runtime && session().runtime->rooms && slot == 1483) {
            require(n >= 0 && n < 30, "invalid digger count");
            auto &peak = session().runtime->rooms->peak;
            peak = std::max(peak, n);
        }
        session().host.write(slot, n);
        require(session().host.read(slot) == n, "event code readback");
    }
    struct Statement {
        Word receiver, opcode;
        Reader args;
    };
    Statement statement(Reader &body) const {
        Word receiver = 0, op = body.u16();
        if (op == 0x1c) {
            require(typed, "unexpected reference prefix");
            receiver = body.u16();
            typed->checkIndex(receiver);
            op = body.u16();
            require(op >= 0x1000, "expected command after reference prefix");
        }
        return {receiver, op, {body.take(body.u16())}};
    }
    // Branch lengths count statements, including nested branches. An endif
    // inside the skipped body is not a valid destination for its parent.
    Reader branchTarget(Reader body, Word count) const {
        unsigned depth = 0;
        while (count--) {
            auto op = statement(body).opcode;
            require(op != 0x11, "branch crosses function end");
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
        require(session().runtime &&
                    (f.script.id == generator::scheduler || (session().runtime->rooms && roomLoop)),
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
        if (context && context->runtime)
            context->runtime->enter(f.script.id);
        const bool block = !typed && (f.script.id == initializer || f.script.id == eventIds ||
                                      f.script.id == generator::tiles);
        if (block)
            require(args.empty(), "fragment has no arguments");
        else if (!typed)
            f.bind(body, args, rooms::isFloat);
        struct Branch {
            bool taken{}, fallback{};
        };
        std::array<Branch, 8> branches{};
        unsigned depth = 0;
        Loops loops;
        while (body.more()) {
            auto start = body;
            auto [receiver, op, line] = statement(body);
            // Stop before an unsupported effect. It must not be counted as dispatched.
            bool effect = udf::supportedEffect(typed, op);
            if (!effect && (receiver || (typed && op >= 0x1000 && op != 0x1883 && op != 0x1884 &&
                                         op != 0x1765))) {
                auto pos = static_cast<Word>(f.script.code.size() - start.tail.size());
                auto owner = receiver ? typed->reference(receiver).id() : 0;
                throw udf::PendingCommand(f.script.id, pos, op, owner);
            }
#ifdef OBSB_AUDIT
            observed.visit(start);
#endif
            if (typed) {
                require(*remaining, "function statement budget exhausted");
                --*remaining;
            } else if (session().runtime) {
                require(session().runtime->remaining != 0, "generator statement budget exhausted");
                --session().runtime->remaining;
            }
            if (effect) {
                udf::effectCommand(*typed, receiver, op, line);
                continue;
            }
            if (op == 0x16 || op == 0x17 || op == 0x18) {
                if (op == 0x16) {
                    require(depth < branches.size(), "branch depth exceeded");
                    branches[depth++] = {};
                }
                require(depth && !branches[depth - 1].fallback, "misplaced branch");
                auto &b = branches[depth - 1];
                b.fallback = op == 0x17;
                auto jump = branchTarget(body, line.u16());
                if (!b.taken && (b.fallback || expression(line).truth()))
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
                require(!isEvent, "function result inside an event");
                line.expect(1);
                auto value = extended(line.field());
                if (typed)
                    typed->result = scalar(value);
                else
                    trace.result = number(value);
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
    Machine vm{this, ScriptFrame{script}, rolls};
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

namespace bridge::udf {
Datum call(const Environment &env, const Script &script, std::span<const Datum> args) {
    Word budget = 10000;
    return chain::Machine::runTyped(env, script, args, 0, budget);
}
void event(const Environment &env, const Script &script, Instance &state, Word type) {
    Word budget = 10000;
    chain::Machine::runEvent(env, script, state, type, budget);
}
} // namespace bridge::udf
