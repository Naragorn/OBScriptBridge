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
    Word quest{};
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

void buildWorld(std::uintptr_t base, native::Lookup lookup, Word seed) {
    require(!driver.inputs.data.empty() && !driver.published, "missing or consumed room inputs");
    auto content = driver.root;
    for (int i = 0; i < 5; ++i)
        content = content.parent_path();
    const auto esp = content / "Content" / "Dev" / "ObvData" / "Data" / "OBScriptBridge.esp";
    require(hashFile(esp, 28040) ==
                "1f84141e02fa0f60edd1b2866929b57a08918d6aab84a315af37fa97cedaf052",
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
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(driver.root / "world.txt", std::ios::binary | std::ios::app);
    out << "INSPECT " << driver.published->size() << "\n";
    out.close();
}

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
        ++driver.index;
        return;
    }
    if (command == "position") {
        require(!driver.published || driver.index > 2, "inspect world before walk");
        record(native::positionStep(lookup, driver.index, GetTickCount64()));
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
void CALLBACK tick(HWND, UINT, UINT_PTR timer, DWORD) noexcept {
    if (!driver.timer || driver.timer != timer || driver.busy)
        return;
    driver.busy = true;
    try {
        process();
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
    driver.busy = false;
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
                !fs::exists(root / "pool.log") && !fs::exists(root / "step-1.txt"),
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
