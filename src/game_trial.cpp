#include "position.hpp"
#include "storage.hpp"
#include "suite.hpp"
#include "trial.hpp"
#include <Windows.h>
#include <filesystem>
#include <fstream>
#include <sstream>

namespace bridge {
namespace {
namespace fs = std::filesystem;
struct Driver {
    fs::path root;
    std::array<std::uint8_t, 568> raw{};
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
    if (command == "position") {
        require(base, "missing executable");
        auto lookup = reinterpret_cast<native::Lookup>(base + 0x066114b0);
        record(native::positionStep(lookup, driver.index, GetTickCount64()));
        ++driver.index;
        return;
    }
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
void armTrial(const fs::path &root) {
    if (!fs::exists(root / "trial.txt"))
        return;
    driver.root = root;
    driver.thread = GetCurrentThreadId();
    driver.nonce = line(root / "nonce.txt");
    require(driver.nonce.size() == 32 && line(root / "trial.txt") == driver.nonce &&
                !fs::exists(root / "state.log"),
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
