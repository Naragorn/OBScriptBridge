#include "suite.hpp"
#include <PluginAPI.h>
#include <Windows.h>
#include <cstring>
#include <fstream>

extern "C" __declspec(dllexport) constinit OBSEPluginVersionData OBSEPlugin_Version{
    1,
    1,
    "OBScriptBridge",
    "Naragorn",
    0,
    OBSEPluginVersionData::kStructureIndependence_NoStructs,
    {0x12000690, 0},
    0,
    0,
    0,
    {}};

namespace {
namespace fs = std::filesystem;
using Messaging = OBSEMessagingInterface;
extern "C" IMAGE_DOS_HEADER __ImageBase;
fs::path root;
bridge::Word runtime;
bool started = false;

fs::path modulePath(HMODULE module) {
    wchar_t path[32768];
    const auto count = GetModuleFileNameW(module, path, 32768);
    bridge::require(count && count < 32768, "module path");
    return fs::path(path);
}
void logLine(const char *line) noexcept {
    try {
        if (!root.empty())
            std::ofstream(root / "bridge.log", std::ios::app)
                << GetCurrentProcessId() << " " << GetCurrentThreadId() << " " << line << "\n";
    } catch (...) {
        OutputDebugStringA("OBScriptBridge could not write log");
    }
}
void onMessage(Messaging::Message *msg) noexcept {
    if (!msg || !msg->sender || std::strcmp(msg->sender, "OBSE") ||
        msg->type != Messaging::kMessage_DataLoaded || started)
        return;
    started = true;
    try {
        logLine("OBSE DataLoaded");
        bridge::suite(root, GetCurrentProcessId(), runtime, msg->type);
        logLine("suite completed");
    } catch (const std::exception &e) {
        logLine(e.what());
    } catch (...) {
        logLine("unknown suite error");
    }
}
} // namespace

extern "C" __declspec(dllexport) bool OBSEPlugin_Load(const OBSEInterface *api) noexcept {
    try {
        root =
            modulePath(reinterpret_cast<HMODULE>(&__ImageBase)).parent_path() / L"OBScriptBridge";
        if (!fs::is_directory(root))
            return false;
        logLine("Load");
        if (!api || api->isEditor || api->runtimeVersion != 0x12000690 ||
            api->interfaceVersion < 1 || !api->QueryInterface || !api->GetPluginHandle)
            return false;
        runtime = api->runtimeVersion;
        const auto exe = modulePath(nullptr);
        bridge::require(exe.filename() == L"OblivionRemastered-Win64-Shipping.exe",
                        "wrong executable");
        bridge::require(bridge::hashFile(exe, 160654648) ==
                            "b7be7e6ebe9424f6fdf274f5e7a59372de103e043ab5b66c60e021c0c89df457",
                        "unsupported EXE hash");
        logLine("verified OblivionRemastered-Win64-Shipping.exe 1.512.105");
        auto *messages = static_cast<Messaging *>(api->QueryInterface(kInterface_Messaging));
        if (!messages || messages->interfaceVersion < 1 || !messages->RegisterListener ||
            !messages->RegisterListener(api->GetPluginHandle(), "OBSE", onMessage))
            return false;
        logLine("registered");
        return true;
    } catch (const std::exception &e) {
        logLine(e.what());
    } catch (...) {
        logLine("unknown plugin error");
    }
    return false;
}
