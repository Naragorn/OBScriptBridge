#include "chain.hpp"
#include <bitset>
#include <string_view>

namespace bridge::chain {
Snapshot Session::inspect(bool requireZero) const {
    Snapshot state;
    std::bitset<257> seen;
    size_t index = 0;
    auto remember = [&](Word id) {
        require(id && id < seen.size() && !seen[id] && index < state.ids.size(),
                "duplicate packed ID");
        seen[id] = true;
        state.ids[index++] = id;
        require(arrays.packedSize(id) == 30, "wrong packed length");
    };
    auto values = [&](Word id) {
        for (int i = 0; i < 30; ++i) {
            auto v = arrays.get(id, i);
            require(v >= 0 && v <= 255 && v == static_cast<Word>(v), "cell outside test domain");
            require(!requireZero || !v, "expected empty numeric array");
            state.digest = (state.digest ^ static_cast<Word>(v)) * 16777619u;
            ++state.cells;
        }
    };
    for (int i = 0; i < 9; ++i) {
        auto id = root(slots[i]);
        remember(id);
        if (i >= 3)
            values(id);
        else
            for (int x = 0; x < 30; ++x) {
                auto row = arrays.row(id, x);
                remember(row);
                values(row);
            }
    }
    require(index == state.ids.size() && state.cells == 2880, "incomplete initialization");
    return state;
}

Observation walk(const Program &program, const Pair &pair, QuestSlots &host, const Case &step) {
    Session s(pair, host);
    Observation observed{};
    transaction(host, [&] {
        auto init = s.execute(program.init);
        require(init.constructs == 99 && init.resizes == 96, "unexpected initializer operations");
        auto fresh = s.inspect(true);
        s.execute(program.events);
        // This is the chance in the tested MOO INI. The original event script
        // supplies all three event IDs. No test code writes a map cell.
        host.write(1819, 20);
        auto scalar = [&](Word slot) {
            auto value = host.read(slot);
            require(value >= 0 && value <= 100 && value == static_cast<int>(value),
                    "bad scalar input");
            return static_cast<int>(value);
        };
        observed.normal = scalar(1735);
        observed.secret = scalar(1737);
        observed.marker = scalar(1736);
        observed.chance = scalar(1819);
        require(observed.chance == 20, "chance readback failed");
        for (char d : step.path) {
            require(d == '1' || d == '2' || d == '4' || d == '8', "invalid tunnel direction");
            s.execute(program.tunnel, {0, d - '0'});
        }
        auto action = s.execute(program.alcove, {0, step.x, step.y}, {step.roll, step.secret});
        auto state = s.inspect(false);
        require(state.ids == fresh.ids, "array identity changed");
        observed.setup = init;
        observed.action = action;
        observed.cells = fresh.cells;
        observed.digest = state.digest;
        observed.center = static_cast<int>(s.cell(1694, step.x, step.y));
        auto repeat = s.execute(program.init);
        require(!repeat.constructs && !repeat.resizes && s.inspect(false) == state,
                "second initializer changed live arrays");
        if (action.writes) {
            auto blocked = s.execute(program.alcove, {0, step.x, step.y});
            require(!blocked.direction && !blocked.writes && !blocked.draws &&
                        s.inspect(false) == state,
                    "occupied event changed");
        }
    });
    return observed;
}

std::ostream &operator<<(std::ostream &out, const Observation &observed) {
    const auto &t = observed.action;
    return out << t.draws << " " << t.direction << " " << t.sides.count << " "
               << (t.direction ? t.sides.value : -1) << " " << t.writes << " " << observed.center
               << " " << observed.digest;
}

void exercise(const Program &program, const Pair &pair, QuestSlots &host, std::ostream &out) {
    constexpr Case cases[] = {
        {"11", 0, 1, 19, 32},    {"22", 1, 0, 19, 33},    {"211", 1, 1, 19, 33},
        {"122", 1, 1, 19, 32},   {"211", 1, 1, 20, 0},    {"12", 0, 1, 0, 0},
        {"111", 0, 0, 0, 0},     {"121", 1, 1, 0, 0},     {"1124411", 1, 1, 0, 0},
        {"2214811", 1, 1, 0, 0}, {"2218822", 1, 1, 0, 0}, {"1128422", 1, 1, 0, 0}};
    bool first = true;
    for (const auto &step : cases) {
        auto result = walk(program, pair, host, step);
        if (first) {
            out << result.setup.constructs << " " << result.setup.resizes << " " << result.cells
                << " " << result.normal << " " << result.secret << " " << result.marker << " "
                << result.chance << "\n";
            first = false;
        }
        out << "case " << step.path << " " << step.x << " " << step.y << " " << step.roll << " "
            << step.secret << " " << result << "\n";
    }
    out << "restored " << slots.size() << "\nPASS " << std::size(cases) << "\n";
}
} // namespace bridge::chain
