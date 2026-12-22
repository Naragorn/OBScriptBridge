#include "encounter_place.hpp"
#include "encounter_trial.hpp"
#include "gate_native.hpp"
#include "gate_place.hpp"
#include "gate_state.hpp"
#include "player_activate.hpp"
#include "player_effects.hpp"
#include "player_inventory.hpp"
#include "player_play.hpp"
#include "position.hpp"
#include "storage.hpp"
#include "suite.hpp"
#include "trial.hpp"
#include "world_generation.hpp"
#include "world_native.hpp"
#include "world_request.hpp"
#include <Windows.h>
#include <filesystem>
#include <fstream>
#include <optional>
#include <sstream>

namespace bridge {
namespace {
namespace fs = std::filesystem;
struct Driver {
    fs::path root;
    std::array<std::uint8_t, 568> raw{};
    world::Inputs inputs;
    std::optional<world::Pool> published;
    std::vector<world::Tile> gates;
    std::vector<std::uint8_t> opener;
    std::vector<std::uint8_t> search;
    std::vector<std::uint8_t> events;
    udf::Instance keyhole;
    int material{};
    Lock lock{};
    encounter::Roster group{};
    Word quest{};
    Word unlocks{};
    Word presses{};
    Word ignored{};
    std::string nonce;
    DWORD thread{};
    UINT_PTR timer{};
    unsigned index = 1;
    bool busy = false;
    bool ready = false;
};
Driver driver;

std::string line(const fs::path &file) {
    require(fs::file_size(file) <= 80, "invalid test request size");
    std::ifstream input(file);
    std::string content;
    require(bool(std::getline(input, content)) && input.peek() == EOF, "invalid test request");
    return content;
}
void record(const std::string &text) {
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(driver.root / "state.log", std::ios::binary | std::ios::app);
    out << driver.nonce << " " << GetCurrentProcessId() << " " << GetCurrentThreadId() << " "
        << text << "\n";
    out.close();
}
void stop() noexcept {
    if (driver.timer)
        KillTimer(nullptr, driver.timer);
    driver.timer = 0;
}

void publishGates(native::Lookup lookup, world::Layout &layout, std::ostream &diagnostics) {
    std::ofstream out;
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.open(driver.root / "gate.txt", std::ios::binary);
    out << "GATE9 " << driver.nonce << " " << GetCurrentProcessId() << " " << driver.thread << " "
        << driver.quest << "\n";
    auto placement = gate::placement(lookup, driver.quest, layout.cells, out);
    placement.commit();
    try {
        out.close();
        driver.published = world::publish(lookup, driver.quest, layout.pieces, diagnostics);
    } catch (...) {
        placement.rollback();
        throw;
    }
    driver.gates = std::move(layout.cells);
    for (auto &tile : driver.gates)
        if (tile.event == 43 || tile.event == 44)
            driver.material = tile.event;
}

void publishEncounter(native::Lookup lookup, world::Layout &layout, std::ostream &diagnostics) {
    std::ofstream out;
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.open(driver.root / "actor.txt", std::ios::binary);
    auto group = driver.group;
    out << "ACTOR10 " << driver.nonce << " " << GetCurrentProcessId() << " " << driver.thread << " "
        << driver.quest << " " << group.seed << "\n";
    auto actors = encounter::placement(lookup, driver.quest, layout.cells, out, group.boss, 0x1e5ec,
                                       group.grunt, group.count);
    actors.commit();
    try {
        out.close();
        publishGates(lookup, layout, diagnostics);
    } catch (...) {
        actors.rollback();
        throw;
    }
}

// The overlays of player_overlay.py --lock, one per kind and in that order.
Lock overlayLock(const std::string &digest) {
    constexpr std::string_view known[]{
        "44ddbeb142539810dd59846c54eca7249d2319f405dca7cd740eaf400ef5a08a",
        "840782ecbfb744063bf3bf5d356ece37569a33f6dbcc4165af4d65971d4d8efc",
        "6d7ca1c7b98c2db83db75768b9e7b1cd361fd942a8c95b512a77492665e4845c",
        "09a4d2f841e8e507eb706fdc59573fe69282291f4c0ce53d4e5f928c8206e31b"};
    for (Word i = 0; i < std::size(known); ++i)
        if (digest == known[i])
            return {i, 4};
    return {};
}

void buildWorld(std::uintptr_t base, native::Lookup lookup, Word seed) {
    require(!driver.inputs.data.empty() && !driver.published, "missing or consumed room inputs");
    auto content = driver.root;
    for (int i = 0; i < 5; ++i)
        content = content.parent_path();
    const auto esp = content / "Content" / "Dev" / "ObvData" / "Data" / "OBScriptBridge.esp";
    const auto digest = hashFile(esp, 65536);
    driver.lock = overlayLock(digest);
    const bool activating =
        driver.lock.keys == 4 ||
        digest == "ea48ed59e76679ad684427ec34e8c79edcbf2645dc840eeae901e4fc8389ea5b";
    require(activating == fs::exists(driver.root / "activate.bin"), "wrong activation overlay");
    if (activating)
        driver.events = readActivate(driver.root / "activate.bin");
    const bool searching =
        activating ||
        digest == "743f40778219e055c87866bdc11b67c1f60638aafbd4776e05f31f8f8dbf3817" ||
        digest == "225e405a17e75e6436fa84b5d5f8369ae210bb6fd568700b5063b157b03df359";
    require(searching == fs::exists(driver.root / "search.bin"), "wrong search overlay");
    if (searching)
        driver.search = readSearch(driver.root / "search.bin");
    if (searching || digest == "0da4370685291483122c4a1fe3806a6f2e051f3f110e81373e01656d61c61819") {
        require(seed == 1871, "wrong player key trial seed");
        driver.opener = readOpener(driver.root / "player.bin");
    }
    driver.group = encounter::fixture(digest, seed);
    const bool interactive =
        driver.group.count || !driver.opener.empty() ||
        digest == "0c7d520cbd06efc6b3b4ffeec9c0e7e85cf4ed1cf6ea1c21f8f76245a9d45bc5";
    require(interactive ||
                digest == "1f84141e02fa0f60edd1b2866929b57a08918d6aab84a315af37fa97cedaf052",
            "expected parked world fixture");
    std::ostringstream identity;
    NativeQuest slots(base, identity);
    auto layout = world::generate(driver.inputs, parse(driver.raw), slots, seed);
    driver.quest = slots.id();
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(driver.root / "world.txt", std::ios::binary);
    out << "WORLD8 " << driver.nonce << " " << GetCurrentProcessId() << " " << driver.thread << " "
        << driver.quest << " " << seed << "\n";
    out << "roots";
    for (auto root : layout.roots)
        out << " " << root;
    out << "\n";
    for (const auto &tile : layout.cells)
        out << "tile " << tile.x << " " << tile.y << " " << tile.terrain << " " << tile.height
            << " " << tile.event << "\n";
    out.flush();

    std::ofstream diagnostics(driver.root / "pool.log");
    if (driver.group.count)
        publishEncounter(lookup, layout, diagnostics);
    else if (interactive)
        publishGates(lookup, layout, diagnostics);
    else
        driver.published = world::publish(lookup, driver.quest, layout.pieces, diagnostics);
    Word id = (driver.quest & 0xff000000u) | 0xed6;
    out << std::setprecision(std::numeric_limits<float>::max_digits10);
    for (const auto &part : *driver.published)
        out << "ref " << id++ << " " << part.base << " " << part.x << " " << part.y << " " << part.z
            << " " << part.yaw << "\n";
    out << "PASS " << driver.published->size() << "\n";
    out.close();
}

void inspectWorld(std::uintptr_t base, native::Lookup lookup) {
    require(driver.index == 2 && driver.published, "no fresh world to inspect");
    std::ostringstream identity;
    NativeQuest slots(base, identity);
    require(slots.id() == driver.quest, "different world owner");
    std::ofstream diagnostics(driver.root / "pool.log", std::ios::app);
    world::inspect(lookup, driver.quest, *driver.published, diagnostics);
    if (!driver.search.empty())
        probe::play::preflight(base, driver.quest);
    if (driver.material) {
        std::ofstream gateLog;
        gateLog.exceptions(std::ios::badbit | std::ios::failbit);
        gateLog.open(driver.root / "gate.txt", std::ios::binary | std::ios::app);
        gate::inspect(lookup, driver.quest, driver.gates, gateLog);
        gateLog.close();
    }
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(driver.root / "world.txt", std::ios::binary | std::ios::app);
    out << "INSPECT " << driver.published->size() << "\n";
    out.close();
}

void recordSearch(const std::string &evidence) {
    if (evidence.empty())
        return;
    std::ofstream trace;
    trace.exceptions(std::ios::failbit | std::ios::badbit);
    trace.open(driver.root / "search.txt", std::ios::binary);
    trace << "SEARCH18 " << driver.nonce << ' ' << GetCurrentProcessId() << ' ' << driver.thread
          << ' ' << driver.quest << '\n'
          << evidence << '\n';
    trace.close();
}

void *trialPlayer(native::Lookup lookup) {
    require(driver.index > 2 && driver.material == 44 && !driver.opener.empty(),
            "missing player key trial");
    auto *player = lookup(0x14);
    native::checkForm(player, 0x14, 0x32);
    auto *cell = lookup(0x302f4);
    native::checkForm(cell, 0x302f4, 0x30);
    require(native::pointer(player, 0x80) == cell, "player outside test cell");
    // The older overlays lack the bronze key, the last of the four.
    auto last = (driver.quest & 0xff000000) | (0xf3f + driver.lock.keys);
    native::checkForm(lookup(last), last, 0x27);
    return player;
}

void playerStep(std::uintptr_t base, native::Lookup lookup, const std::string &step,
                const std::string &command) {
    auto *player = trialPlayer(lookup);
    if (command == "keys") {
        record(step + " keys " +
               probe::player::snapshot(driver.opener, driver.quest, gate::Reader::fromGame(base)));
        return;
    }
    // Only a pinned player overlay and a separate launch-specific opt-in
    // may perform effects. The timer stops on any error, with no retry.
    require((command == "activate") == !driver.events.empty(), "wrong command for this overlay");
    if (command == "activate") {
        require(driver.lock.keys == 3 && !fs::exists(driver.root / "effects16.txt") &&
                    !fs::exists(driver.root / "play17.txt") &&
                    !fs::exists(driver.root / "activate22.txt") &&
                    line(driver.root / "activate19.txt") == driver.nonce,
                "missing activation authorization");
        std::string evidence;
        auto result =
            probe::activate::live(driver.events, driver.opener, driver.quest, driver.unlocks, base,
                                  player, driver.search, driver.keyhole, evidence);
        recordSearch(evidence);
        ++driver.unlocks;
        record(step + " " + result);
        return;
    }
    require(!fs::exists(driver.root / "activate19.txt"), "unexpected activation authorization");
    if (command == "unlock gold") {
        require(!fs::exists(driver.root / "effects16.txt") &&
                    line(driver.root / "play17.txt") == driver.nonce,
                "missing gate authorization");
        std::string evidence;
        auto result = probe::play::live(driver.opener, driver.quest, driver.unlocks, base, player,
                                        driver.search, evidence);
        recordSearch(evidence);
        ++driver.unlocks;
        record(step + " " + result);
        return;
    }
    require(!fs::exists(driver.root / "play17.txt") &&
                line(driver.root / "effects16.txt") == driver.nonce,
            "missing effect authorization");
    record(probe::effects::live(driver.opener, driver.quest, driver.index, command, base));
}

void listen(std::uintptr_t base);

void process() {
    require(GetCurrentThreadId() == driver.thread, "wrong game thread");
    if (!driver.ready) {
        record("ready");
        driver.ready = true;
    }
    const auto step = std::to_string(driver.index);
    const auto path = driver.root / ("step-" + step + ".txt");
    if (!fs::exists(path))
        return;
    auto request = line(path);
    auto prefix = driver.nonce + " ";
    require(request.starts_with(prefix), "stale request");
    auto command = request.substr(prefix.size());
    if (command == "stop") {
        record(step + " stop");
        stop();
        return;
    }
    auto base = reinterpret_cast<std::uintptr_t>(GetModuleHandleW(nullptr));
    require(base, "missing executable");
    auto lookup = reinterpret_cast<native::Lookup>(base + 0x066114b0);
    if (command.starts_with("build ") || command == "inspect") {
        if (command == "inspect")
            inspectWorld(base, lookup);
        else
            buildWorld(base, lookup, world::seedFrom(command, driver.index));
        record(step + " " + command + " " + std::to_string(driver.published->size()));
        if (command == "inspect")
            listen(base);
        ++driver.index;
        return;
    }
    if (command == "keys" || command.starts_with("effect ") || command == "unlock gold" ||
        command == "activate") {
        playerStep(base, lookup, step, command);
        ++driver.index;
        return;
    }
    if (command == "position" || command == "sample") {
        require(!driver.published || driver.index > 2, "inspect world before walk");
        auto reading = native::positionStep(lookup, driver.index, GetTickCount64());
        if (command == "sample") {
            require(driver.material && driver.index > 2, "missing gate trial");
            reading.replace(step.size() + 1, 8, command);
            const auto gates = gate::Reader::fromGame(base);
            reading += gate::snapshot(gates, driver.quest, driver.material, driver.lock.keys);
            if (driver.group.count)
                reading += encounter::snapshot(encounter::Reader::fromGame(base), gates,
                                               driver.quest, driver.group);
        }
        record(reading);
        ++driver.index;
        return;
    }
    require(!driver.published, "storage disabled in world trial");
    auto action = persistence::trialAction(command);
    std::ostringstream identity;
    NativeQuest slots(base, identity);
    auto store = native::Storage::fromGame(base, slots.id());
    std::ostringstream results;
    results << step << " " << command << " " << slots.id() << " ";
    const auto before = store.read();
    if (action == persistence::Action::query && persistence::empty(before))
        results << "empty";
    else {
        auto observed = persistence::trial(parse(driver.raw), slots, store, action);
        auto after = store.read();
        persistence::validate(after);
        require(action != persistence::Action::query || before == after, "query changed state");
        require(persistence::trial(parse(driver.raw), slots, store, persistence::Action::query) ==
                    observed,
                "fresh binding disagrees");
        results << observed << " " << persistence::checksum(after);
    }
    record(results.str());
    ++driver.index;
}
// Any error ends the trial. Nothing may escape into the game.
template <class Work> void guarded(Work work) noexcept {
    const bool outer = driver.busy;
    driver.busy = true;
    try {
        work();
    } catch (const std::exception &e) {
        stop();
        try {
            record(std::string("error ") + e.what());
        } catch (...) {
            OutputDebugStringA("OBScriptBridge state error");
        }
    } catch (...) {
        stop();
        OutputDebugStringA("OBScriptBridge unknown state error");
    }
    driver.busy = outer;
}

// The game activated the switch. No request file takes part.
void onPress(void *ref) noexcept {
    if (!driver.timer)
        return; // The trial ended. The lock stays inert.
    const bool nested = driver.busy;
    guarded([&] {
        require(!nested && GetCurrentThreadId() == driver.thread, "activation outside game thread");
        const auto tick = GetTickCount64();
        const auto base = reinterpret_cast<std::uintptr_t>(GetModuleHandleW(nullptr));
        auto lookup = native::lookupForBuild(base);
        const Word button = (driver.quest & 0xff000000) | 0xf32;
        require(lookup(button) == ref, "activated a stale switch");
        // MOO's script shows a message only to the player. Another activator
        // without the key changes nothing. One with the key would open the
        // gate in MOO. That case is not supported and does nothing here.
        const auto *actor = native::actionRef(ref);
        if (actor != lookup(0x14)) {
            // Name the gate that the trial uses, and nothing else. The other
            // pointer may be null or stale, so never read through it.
            const Word gate = button - 1;
            record("ignored " + std::to_string(++driver.ignored) + " " + std::to_string(tick) +
                   " " + std::to_string(actor && actor == lookup(gate) ? gate : 0));
            return;
        }
        auto *player = trialPlayer(lookup);
        std::string evidence;
        auto result = probe::activate::engine(driver.events, driver.opener, driver.quest, base,
                                              player, ref, driver.search, driver.lock, evidence);
        recordSearch(evidence);
        record("press " + std::to_string(++driver.presses) + " " + std::to_string(tick) + " " +
               result);
    });
}

// Listen for the player's own activations instead of requests.
void listen(std::uintptr_t base) {
    require(!fs::exists(driver.root / "activate20.txt") &&
                !fs::exists(driver.root / "activate21.txt"),
            "expired listener authorization");
    const auto token = driver.root / "activate22.txt";
    if (!fs::exists(token))
        return;
    require(driver.lock.keys == 4 && !driver.events.empty() && line(token) == driver.nonce &&
                !fs::exists(driver.root / "effects16.txt") &&
                !fs::exists(driver.root / "play17.txt") &&
                !fs::exists(driver.root / "activate19.txt"),
            "missing listener authorization");
    const Word button = (driver.quest & 0xff000000) | 0xf32;
    // A press on the closed lock before this point ran the attached private
    // script. The loaded save may already contain an open lock.
    probe::play::unused(driver.quest, base, driver.lock);
    native::ActivationBlock::fromGame(base, button, onPress);
    record("listen " + std::to_string(button));
}

void CALLBACK tick(HWND, UINT, UINT_PTR timer, DWORD) noexcept {
    if (driver.timer && driver.timer == timer && !driver.busy)
        guarded(process);
}
} // namespace
// Only a private test host with a fresh nonce opts into the one-second timer.
void armTrial(const fs::path &root, world::Inputs &&inputs) {
    if (!fs::exists(root / "trial.txt"))
        return;
    driver.root = root;
    driver.inputs = std::move(inputs);
    driver.thread = GetCurrentThreadId();
    driver.nonce = line(root / "nonce.txt");
    require(driver.nonce.size() == 32 && line(root / "trial.txt") == driver.nonce &&
                !fs::exists(root / "state.log") && !fs::exists(root / "world.txt") &&
                !fs::exists(root / "pool.log") && !fs::exists(root / "step-1.txt") &&
                !fs::exists(root / "gate.txt") && !fs::exists(root / "actor.txt"),
            "stale trial files");
    std::ifstream input(root / "pair.bin", std::ios::binary);
    require(bool(input.read(reinterpret_cast<char *>(driver.raw.data()), driver.raw.size())) &&
                input.peek() == EOF && pairDigest(driver.raw),
            "trial pair changed");
    driver.timer = SetTimer(nullptr, 0, 1000, tick);
    require(driver.timer != 0, "game-thread timer failed");
    record("armed");
}
} // namespace bridge
