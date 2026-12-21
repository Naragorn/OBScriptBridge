#pragma once
#include "ref_fixture.hpp"
#include <filesystem>
#include <fstream>

namespace bridge::audit {
// Bind distinct, typed sentinel values using the production binder. Read
// every parameter back from its declared slot without entering the body.
inline bool bind(const udf::Environment &env, const udf::Script &script) {
    using namespace udf;
    std::array<Datum, maxArgs> args{};
    std::array<Word, maxArgs> slots{};
    auto bytes = script.body.code;
    if (bytes.size() < 17 || bytes[15] > maxArgs)
        return false;
    auto count = bytes[15];
    Reader header{bytes.subspan(16)};
    for (Word i = 0; i < count; ++i) {
        slots[i] = header.u16();
        auto tag = header.byte();
        args[i] = tag == 4 ? Datum(env.resolve(i + 1)) : Datum(i + (tag == 0 ? 1.25 : 1.0));
    }
    Activation frame(env, script);
    Reader body{bytes};
    frame.bind(body, std::span(args).first(count));
    for (Word i = 0; i < count; ++i) {
        auto value = frame.read(slots[i]);
        require(value.isForm() == args[i].isForm() && value.equals(args[i]),
                "parameter readback failed");
    }
    return true;
}

inline void bindings(const std::filesystem::path &root) {
    auto output = root / "bindings.txt";
    require(!std::filesystem::exists(output), "previous binding results");
    std::ifstream file(root / "bindings.bin", std::ios::binary);
    require(bool(file), "missing binder inputs");
    std::vector<std::uint8_t> bytes(std::istreambuf_iterator<char>(file), {});
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(output, std::ios::binary);
    std::array<udf::Mapping, udf::maxArgs> forms{};
    for (Word i = 0; i < forms.size(); ++i)
        forms[i] = {i + 1, 0x80123456u + (i << 24)};
    const udf::Environment env(forms);
    probe::eachScript(bytes, 1899, [&](const udf::Script &script) {
        bool ok = false;
        try {
            ok = bind(env, script);
        } catch (const Error &) {
            // Python independently checks the exact set of expected refusals.
        }
        out << script.body.id << ' ' << ok << '\n';
    });
    out.close();
}
} // namespace bridge::audit
