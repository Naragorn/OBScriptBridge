#pragma once
#include "chain_numbers.hpp"
#include "frame.hpp"
#include <atomic>
#include <initializer_list>
#include <map>
#include <set>
#include <string_view>
#include <variant>
#include <vector>

namespace bridge::udf {
constexpr Word maxLocals = 96, maxArgs = 10;
struct Local {
    Word slot, integer;
};
struct Link {
    bool variable; // SCRV local slot, otherwise SCRO source FormID.
    Word value;
};
// A borrowed view. Keep code, declarations and links alive and unchanged
// through the last call using this script or its Environment.
struct Script {
    Function body;
    std::span<const Local> declarations;
    std::span<const Link> links;
};
struct Mapping {
    Word source, loaded;
};

// Handles belong to a single immutable load snapshot. Only its explicit
// source-to-loaded map can mint a non-null handle. Never retain a game pointer.
class Form {
    friend class Environment;
    std::uint64_t epoch{};
    Word loaded{};
    Form(std::uint64_t epoch, Word id) : epoch(epoch), loaded(id) {}

  public:
    Form() = default;
    Word id() const { return loaded; }
    bool operator==(const Form &) const = default;
};

class Datum {
    std::variant<double, Form> value;

  public:
    Datum() = default;
    Datum(double n) : value(n) { require(std::isfinite(n), "nonfinite argument"); }
    Datum(Form form) : value(form) {}
    bool isForm() const { return std::holds_alternative<Form>(value); }
    double number() const {
        require(!isForm(), "expected number");
        return std::get<double>(value);
    }
    Form form() const {
        require(isForm(), "expected form");
        return std::get<Form>(value);
    }
    Form nullable() const {
        if (isForm())
            return form();
        require(number() == 0, "cannot convert nonzero number to form");
        return {};
    }
    bool equals(Datum other) const {
        if (isForm() == other.isForm())
            return value == other.value;
        auto ref = isForm() ? form() : other.form();
        return !ref.id() && (isForm() ? other : *this).number() == 0;
    }
    bool truth() const { return isForm() ? form().id() != 0 : number() != 0; }
};

// A source resolves a loaded identity to its base and borrowed model path.
// A base resolves to itself. An empty path represents a known object without
// a model. Missing identities must throw instead of selecting a default key.
struct Model {
    Word base;
    std::string_view path;
};
struct ObjectSource {
    virtual Model model(Word loaded) const = 0;

  protected:
    ~ObjectSource() = default;
};

// Owns no game pointers. The source must validate both kinds of form before
// querying inventory. A failed lookup must never be reported as an empty stack.
struct InventorySource {
    virtual int itemCount(Word container, Word item) const = 0;

  protected:
    ~InventorySource() = default;
};

// Explicit capability for this invocation. Read-only callers retain the
// pending-command boundary. Implementations must reject unknown bindings.
struct EffectSink {
    virtual std::string_view formName(Word item) const = 0;
    virtual void message(std::string_view text) = 0;
    virtual void remove(Word container, Word item, Word quantity) = 0;

  protected:
    ~EffectSink() = default;
};

// A synchronous caller can supply a calling reference, an explicit external
// function binding and quest variables. No implicit player fallback.
class Environment;
struct World {
    virtual Form caller(const Environment &env) const = 0;
    // GetActionRef. Only a world handling an activation supplies one.
    virtual Form actor(const Environment &) const;
    virtual void play(Word owner, Word group, Word flags) = 0;
    virtual bool binds(Word source) const = 0;
    virtual Datum invoke(const Environment &env, Word source, std::span<const Datum> args) = 0;
    virtual int scalar(Word owner, Word slot) const = 0;

  protected:
    ~World() = default;
};

inline Form World::actor(const Environment &) const {
    throw Error("missing activating reference");
}

// Carries only value identities. A caller can distinguish reaching the next
// unsupported statement from a completed function or a decoding error.
struct PendingCommand final : Error {
    Word script, offset, opcode, receiver;
    PendingCommand(Word id, Word pos, Word op, Word owner)
        : Error("unsupported reference statement"), script(id), offset(pos), opcode(op),
          receiver(owner) {}
};

class Environment {
    static inline std::atomic<std::uint64_t> next{1};
    const std::uint64_t epoch = next.fetch_add(1, std::memory_order_relaxed);
    std::map<Word, Word> loaded;
    std::map<Word, Script> functions;
    const ObjectSource *objects;
    const InventorySource *inventory;
    EffectSink *effects;
    World *world;

  public:
    explicit Environment(std::span<const Mapping> forms, std::span<const Script> scripts = {},
                         const ObjectSource *source = nullptr,
                         const InventorySource *items = nullptr, EffectSink *commands = nullptr,
                         World *context = nullptr)
        : objects(source), inventory(items), effects(commands), world(context) {
        require(epoch != 0, "invalid reference generation");
        std::set<Word> unique;
        for (auto [source, id] : forms)
            require(source && id && loaded.emplace(source, id).second && unique.insert(id).second,
                    "invalid form mapping");
        for (const auto &s : scripts)
            require(s.body.id && functions.emplace(s.body.id, s).second, "ambiguous function");
    }
    Environment(const Environment &) = delete;
    Environment &operator=(const Environment &) = delete;
    bool canApplyEffects() const { return effects != nullptr; }
    bool hasWorld() const { return world != nullptr; }
    World &context() const {
        require(world, "missing calling context");
        return *world;
    }
    EffectSink &sink() const {
        require(effects, "unbound effect");
        return *effects;
    }
    Form resolve(Word source) const {
        if (!source)
            return {};
        auto it = loaded.find(source);
        require(it != loaded.end(), "unmapped form");
        return Form(epoch, it->second);
    }
    void check(Form v) const { require(!v.id() || v.epoch == epoch, "stale reference"); }
    Form fromLoaded(Word id) const {
        for (auto [source, value] : loaded)
            if (value == id)
                return resolve(source);
        throw Error("unbound loaded reference");
    }
    int itemCount(Form receiver, Form item) const {
        check(receiver);
        check(item);
        require(inventory && receiver.id() && item.id(), "missing inventory binding");
        auto count = inventory->itemCount(receiver.id(), item.id());
        require(count >= 0, "negative inventory count");
        return count;
    }
    Model model(Form target) const {
        check(target);
        require(objects && target.id(), "no object binding");
        auto result = objects->model(target.id());
        require(result.base && result.path.find('\0') == std::string_view::npos,
                "invalid base or model path");
        return result;
    }
    const Script &lookup(Word source) const {
        auto it = functions.find(source);
        require(it != functions.end(), "unbound function");
        return it->second;
    }
};

// Locals of one script on one placed reference, kept between events. Forms
// are stored as loaded IDs. Each later Environment must bind them again.
class Instance {
    friend class Activation;

  public:
    using Value = std::variant<double, Word>;

  private:
    Word script{}, owner{};
    std::vector<Value> values;
    const Value &at(Word slot) const {
        require(slot && slot <= values.size(), "unknown instance local");
        return values[slot - 1];
    }

  public:
    Instance() = default;
    // Locals kept outside the interpreter, one entry per slot.
    Instance(Word source, Word reference, std::vector<Value> locals)
        : script(source), owner(reference), values(std::move(locals)) {
        require(script && owner && !values.empty(), "invalid saved instance");
    }
    bool empty() const { return !script; }
    double number(Word slot) const {
        auto *n = std::get_if<double>(&at(slot));
        require(n, "expected numeric instance local");
        return *n;
    }
    Word form(Word slot) const {
        auto *id = std::get_if<Word>(&at(slot));
        require(id, "expected form instance local");
        return *id;
    }
};

enum class Type : std::uint8_t { real = 0, integer = 1, form = 4, missing = 255 };

class Activation {
    LocalFrame<Datum, maxLocals> frame;
    std::array<Type, maxLocals> types{};
    const Script &script;
    const Link &link(Word index) const {
        require(index && index <= script.links.size(), "invalid reference index");
        return script.links[index - 1];
    }
    Type &declared(Word slot) {
        frame.local(slot);
        return types[slot - 1];
    }

  public:
    const Environment &env;
    Datum result{};
    Activation(const Environment &env, const Script &script)
        : frame{script.body}, script(script), env(env) {
        require(script.body.locals <= maxLocals, "too many function locals");
        types.fill(Type::missing);
        for (auto [slot, flag] : script.declarations) {
            require(flag <= 1, "invalid local flag");
            auto &t = declared(slot);
            auto type = flag ? Type::integer : Type::real;
            require(t == Type::missing || t == type, "conflicting local declarations");
            t = type;
        }
        for (auto [variable, slot] : script.links) {
            if (!variable)
                continue;
            auto &t = declared(slot);
            require(t == Type::real, "invalid reference local");
            t = Type::form;
            frame.local(slot) = Form{};
        }
    }
    Type type(Word slot) {
        auto t = declared(slot);
        require(t != Type::missing, "undeclared local");
        return t;
    }
    Datum read(Word slot) {
        type(slot);
        return frame.local(slot);
    }
    void write(Word slot, Datum arg, bool classicSet = false) {
        auto t = type(slot);
        if (t == Type::form) {
            auto value = arg.nullable();
            env.check(value);
            frame.local(slot) = value;
        } else {
            auto n = arg.number();
            frame.local(slot) =
                t == Type::integer ? chain::localInteger(classicSet ? n : std::floor(n)) : n;
        }
    }
    void checkIndex(Word index) const { link(index); }
    Form reference(Word index) {
        auto entry = link(index);
        return entry.variable ? read(entry.value).form() : env.resolve(entry.value);
    }
    Word target(Word index) const {
        auto entry = link(index);
        require(!entry.variable && entry.value, "dynamic or missing function target");
        return entry.value;
    }
    void restore(const Instance &from, Form owner) {
        env.check(owner);
        require(owner.id(), "missing event owner");
        if (from.empty())
            return;
        require(from.script == script.body.id && from.owner == owner.id() &&
                    from.values.size() == script.body.locals,
                "instance of another script or reference");
        for (Word slot = 1; slot <= script.body.locals; ++slot) {
            if (types[slot - 1] == Type::missing)
                continue;
            if (types[slot - 1] == Type::form) {
                auto id = from.form(slot);
                write(slot, id ? env.fromLoaded(id) : Form{});
            } else
                write(slot, from.number(slot));
        }
    }
    // Publish only after the whole event returned.
    void store(Instance &to, Form owner) {
        std::vector<Instance::Value> values;
        for (Word slot = 1; slot <= script.body.locals; ++slot) {
            const auto &value = frame.local(slot);
            if (value.isForm())
                values.emplace_back(value.form().id());
            else
                values.emplace_back(value.number());
        }
        to.values = std::move(values);
        to.script = script.body.id;
        to.owner = owner.id();
    }
    void bind(Reader &body, std::span<const Datum> args) {
        require(args.size() <= maxArgs, "argument limit");
        std::array<bool, maxLocals> assigned{};
        parameters(body, args.size(), [&](Word i, Word slot, Word tag) {
            require(static_cast<Word>(type(slot)) == tag, "parameter type mismatch");
            require(!assigned[slot - 1], "repeated parameter slot");
            assigned[slot - 1] = true;
            write(slot, args[i]);
        });
    }
};
Datum call(const Environment &, const Script &, std::span<const Datum>);
void event(const Environment &, const Script &, Instance &, Word type);
inline Datum call(const Environment &env, const Script &script, std::initializer_list<Datum> args) {
    return call(env, script, std::span(args));
}
} // namespace bridge::udf
