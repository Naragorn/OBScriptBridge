#include "suite.hpp"
#include "activate_probe.hpp"
#include "chain.hpp"
#include "effect_probe.hpp"
#include "fixture.hpp"
#include "generator.hpp"
#include "inventory_probe.hpp"
#include "live.hpp"
#include "ref_fixture.hpp"
#include "rooms.hpp"
#include "world_generation.hpp"
#include <bit>
#include <fstream>
#include <vector>
#ifdef _WIN32
#include <Windows.h>
#include <bcrypt.h>
#else
#include <openssl/sha.h>
#endif

namespace bridge {
namespace fs = std::filesystem;
namespace {
std::vector<std::uint8_t> read(const fs::path &path, std::size_t limit) {
    auto size = fs::file_size(path);
    require(size && size <= limit, "invalid input size");
    std::vector<std::uint8_t> b(static_cast<std::size_t>(size));
    std::ifstream file(path, std::ios::binary);
    require(bool(file.read(reinterpret_cast<char *>(b.data()), b.size())), "input read failed");
    return b;
}
std::string digest(Bytes bytes) {
    unsigned char hash[32]{};
#ifdef _WIN32
    BCRYPT_ALG_HANDLE alg{};
    require(BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0,
            "SHA-256 unavailable");
    auto status = BCryptHash(alg, nullptr, 0, const_cast<PUCHAR>(bytes.data()),
                             static_cast<ULONG>(bytes.size()), hash, sizeof(hash));
    BCryptCloseAlgorithmProvider(alg, 0);
    require(status == 0, "SHA-256 failed");
#else
    require(SHA256(bytes.data(), bytes.size(), hash) != nullptr, "SHA-256 failed");
#endif
    std::string hex;
    for (auto byte : hash) {
        constexpr char digits[] = "0123456789abcdef";
        hex += digits[byte >> 4];
        hex += digits[byte & 15];
    }
    return hex;
}
std::string nonce(const fs::path &root) {
    auto buf = read(root / "nonce.txt", 33);
    if (buf.back() == '\n')
        buf.pop_back();
    std::string value(buf.begin(), buf.end());
    require(value.size() == 32 && value.find_first_not_of("0123456789abcdef") == std::string::npos,
            "bad nonce");
    return value;
}
void replay(Reader &input, Word n, const Pair &pair, Arrays &arrays, QuestArrays &quest,
            std::ostream &out) {
    struct Roots {
        Word a, b;
    };
    std::array<Roots, 6> roots{};
    for (Word side = 1; side <= 5; ++side)
        roots[side] = {arrays.create(side), arrays.create(side)};
    for (Word i = 0; i < n; ++i) {
        auto number = [&] { return std::bit_cast<std::int32_t>(input.u32()); };
        Case c{{number(), number(), number()}, input.u32(), input.u32(), input.u32()};
        require(c.side >= 1 && c.side <= 5, "invalid case side");
        auto [a, b] = roots[c.side];
        applyCase(arrays, a, b, c);
        quest.bind(a, b);
        Result r = run(pair, c.args, quest);
        int expected = number();
        int calls = number();
        out << i << " " << r.value << " " << r.count;
        for (auto point : r.visits)
            out << " " << point.x << " " << point.y;
        out << "\n";
        require(r.value == expected && r.count == calls, "result or call count mismatch");
    }
    input.end();
}
void checkRefs(const fs::path &root, const std::string &id, Word pid, const Pair &pair,
               QuestSlots &slots) {
    auto input = root / "refs.bin", proof = root / "refs.txt";
    require(!fs::exists(proof), "previous reference trace");
    if (!fs::exists(input))
        return;
    auto raw = read(input, 1253);
    require(digest(raw) == "c357c1d9a568d784e806570cf845afd17b10a58772fa07736e1babcf59a90d9c",
            "unexpected reference bytecode");
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(proof, std::ios::binary);
    out << "REF13 " << id << ' ' << pid << ' ' << slots.id() << '\n';
    probe::exercise(raw, pair.quest, slots.id(), out);
    out.close();
}
void checkModel(const fs::path &root, const std::string &id, Word pid, QuestSlots &slots) {
    auto input = root / "model.bin", proof = root / "model.txt";
    auto items = root / "inventory.bin", results = root / "inventory.txt";
    const bool inventory = fs::exists(items);
    require(!fs::exists(root / "effects.txt"), "previous effect trace");
    require(!fs::exists(root / "play.txt"), "previous opening trace");
    require(!fs::exists(root / "search.txt"), "previous search trace");
    require(!fs::exists(root / "activate.txt"), "previous activation trace");
    require(!fs::exists(results), "previous inventory trace");
    require(!inventory || fs::exists(input), "missing model probe");
    require(!fs::exists(proof), "previous model trace");
    if (!fs::exists(input))
        return;
    require(fs::exists(root / "refs.bin"), "missing reference probes");
    auto raw = read(input, 300);
    require(digest(raw) == "2a9c1e2f64b16ce2ae1a985b72926de6d4d314c582c80323934b5e836458a3df",
            "unexpected key selector bytecode");
    std::vector<std::uint8_t> opener;
    if (inventory)
        opener = readOpener(items);
#ifndef _WIN32
    // Validate before the first host trace is written.
    std::vector<std::uint8_t> events;
    if (inventory)
        events = readActivate(root / "activate.bin");
#endif
    native::Lookup lookup = nullptr;
    native::Condition count = nullptr;
#ifdef _WIN32
    auto content = root;
    for (int i = 0; i < 5; ++i)
        content = content.parent_path();
    auto esp = content / "Content" / "Dev" / "ObvData" / "Data" / "OBScriptBridge.esp";
    auto base = reinterpret_cast<std::uintptr_t>(GetModuleHandleW(nullptr));
    require(pid, "missing game process");
    if (inventory) {
        require(hashFile(esp, 11533) ==
                    "61b64a6f3b198f2cc173199f29e40587e5af66fbe592df40219e625b6792a26a",
                "unexpected inventory overlay");
        count = native::itemCountForBuild(base);
    } else {
        require(hashFile(esp, 10377) ==
                    "923f8dea8c5ef4723645b2dc1929ed5b5aa4f789131a64948bfa45ee38edc606",
                "unexpected model overlay");
    }
    lookup = native::lookupForBuild(base);
#else
    require(!pid, "host cannot claim native model evidence");
#endif
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(proof, std::ios::binary);
    out << "MODEL14 " << id << ' ' << pid << ' ' << slots.id()
        << (lookup ? " native\n" : " host\n");
    probe::selection::exercise(raw, slots.id(), lookup, out);
    out.close();
    if (inventory) {
        out.open(results, std::ios::binary);
        out << "INVENTORY15 " << id << ' ' << pid << ' ' << slots.id()
            << (count ? " native\n" : " host\n");
        probe::inventory::exercise(raw, opener, {slots.id(), lookup, count}, out);
        out.close();
#ifndef _WIN32
        out.open(root / "effects.txt", std::ios::binary);
        out << "EFFECT16 " << id << " 0 " << slots.id() << " host\n";
        probe::effects::host(opener, slots.id(), out);
        out.close();
        out.open(root / "play.txt", std::ios::binary);
        out << "PLAY17 " << id << " 0 " << slots.id() << " host\n";
        auto searchCode = readSearch(root / "search.bin");
        std::ofstream trace;
        trace.exceptions(std::ios::badbit | std::ios::failbit);
        trace.open(root / "search.txt", std::ios::binary);
        trace << "SEARCH18 " << id << " 0 0 " << slots.id() << '\n';
        probe::play::host(opener, slots.id(), out, searchCode, trace);
        trace.close();
        out.close();
        out.open(root / "activate.txt", std::ios::binary);
        out << "ACTIVATE19 " << id << " 0 " << slots.id() << " host\n";
        probe::activate::host(events, opener, slots.id(), out, searchCode);
        out.close();
#endif
    }
}
void checkChain(const fs::path &root, const std::string &id, Word pid, const Pair &pair,
                QuestSlots &slots, world::Inputs *inputs) {
    auto bank = root / "chain.bin", moves = root / "tunnel.bin", ids = root / "events.bin";
    auto proof = root / "chain.txt";
    auto input = root / "generator.bin", output = root / "generator.txt";
    auto roomFile = root / "rooms.bin", roomTrace = root / "rooms.txt";
    require(!fs::exists(roomTrace), "previous room trace");
    require(!fs::exists(roomFile) || fs::exists(input), "missing generator for rooms");
    require(!fs::exists(output), "previous generator trace");
    require(!fs::exists(proof), "previous chain trace");
    if (!fs::exists(bank) && !fs::exists(moves) && !fs::exists(ids) && !fs::exists(input))
        return;
    auto raw = read(bank, 8419), tunnel = read(moves, 593), events = read(ids, 45);
    require(
        digest(raw) == "fb3baa2eb99e776ddfea24b533d146c530965b0fb2e1c931512bdcd5d1556203" &&
            digest(tunnel) == "b88e52fdda2ed91d63ffd03ea4664d0a7c746460a74236ece9fc28449bedd10e" &&
            digest(events) == "6caff5d90d0049a7614ea5376e11a9cd01f9c24ce24dc24c9d2fb8f4f18914b9",
        "unexpected chain bytecode");
    auto program = chain::decode(raw, tunnel, events, pair);
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(proof, std::ios::binary);
    out << "CHAIN4 " << id << " " << pid << " " << slots.id() << " ";
    chain::exercise(program, pair, slots, out);
    out.close();
    if (!fs::exists(input))
        return;
    auto payload = read(input, 18436);
    require(digest(payload) == "7da345b495943af901ca52912684cac88dae42b50f35faacb0a09b9b998b0b55",
            "unexpected generator bytecode");
    auto generatorProgram = generator::decode(payload, raw, program);
    out.open(output, std::ios::binary);
    out << "GEN5 " << id << " " << pid << " " << slots.id() << " ";
    generator::exercise(generatorProgram, pair, slots, out);
    out.close();
    if (!fs::exists(roomFile))
        return;
    auto data = read(roomFile, 8007);
    require(digest(data) == "e62546114f01636aa9f8d90e712a73c714811cd9c85a0a4044b791410c698335",
            "unexpected room bytecode");
    auto roomProgram = rooms::decode(data, raw);
    out.open(roomTrace, std::ios::binary);
    out << "ROOM6 " << id << " " << pid << " " << slots.id() << " ";
    rooms::exercise(roomProgram, generatorProgram, pair, slots, out);
    out.close();
    if (inputs)
        *inputs = {std::move(raw), std::move(tunnel), std::move(events), std::move(payload),
                   std::move(data)};
}
} // namespace
std::string hashFile(const fs::path &path, std::size_t limit) {
    return digest(read(path, limit));
}
std::vector<std::uint8_t> readActivate(const fs::path &path) {
    auto code = read(path, 486);
    require(digest(code) == "f60dd94113f52cd46a60717383afc4d1fc7d0727de4810ce9e662155bbf0716b",
            "unexpected activation bytecode");
    return code;
}
std::vector<std::uint8_t> readSearch(const fs::path &path) {
    auto code = read(path, 488);
    require(digest(code) == "5a3c3110ced17083e71149841a83bc494fc68d2109f6b010fda13e5b49b50ed1",
            "unexpected gate search bytecode");
    return code;
}
std::vector<std::uint8_t> readOpener(const fs::path &path) {
    auto opener = read(path, 498);
    require(digest(opener) == "0ef55132709d1591e4a4af0480f259ef91460a852bdf15c3d2863427da03b61d",
            "unexpected keyhole bytecode");
    return opener;
}
bool pairDigest(Bytes bytes) {
    return digest(bytes) == "b7f0c9f9537496f368e1d77476a8c71990b681d1ab968ed71df1e2c87b901167";
}
void suite(const fs::path &root, Word pid, Word runtime, Word message, QuestSlots &slots,
           world::Inputs *inputs) {
    if (inputs)
        *inputs = {};
    auto bytes = read(root / "pair.bin", 568);
    auto hash = digest(bytes);
    require(hash == "b7f0c9f9537496f368e1d77476a8c71990b681d1ab968ed71df1e2c87b901167",
            "unexpected MOO pair");
    Pair pair = parse(bytes);
    auto data = read(root / "cases.bin", 3200008);
    Reader input{data};
    require(input.u32() == 0x31434f4d, "bad cases header");
    auto n = input.u32();
    require(n && input.tail.size() == n * 32ull, "bad case count");
    auto id = nonce(root);
    auto path = root / "result.txt";
    require(!fs::exists(path), "previous result present");
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(path, std::ios::binary);
    out << "OBSB1 " << id << " " << pid << " " << std::hex << runtime << std::dec << " " << message
        << " " << hash << " " << digest(data) << "\n";
    auto evidence = root / "quest.txt";
    require(!fs::exists(evidence), "previous quest evidence present");
    std::ofstream log;
    log.exceptions(std::ios::failbit | std::ios::badbit);
    log.open(evidence, std::ios::binary);
    Arrays arrays;
    QuestArrays quest(pair, slots, arrays);
    log << "QUEST2 " << id << " " << pid << " " << slots.id() << " " << pair.map << " "
        << pair.events << "\n";
    quest.transaction([&] {
        log << "original " << slots.read(pair.map) << " " << slots.read(pair.events) << "\n";
        replay(input, n, pair, arrays, quest, out);
        log << (n == 4935 ? "expanded " : "base ") << n << " " << quest.reads.map << " "
            << quest.reads.events << "\n";
        LiveChecks{pair, slots, quest, arrays, log}.execute();
    });
    log << "restored " << slots.read(pair.map) << " " << slots.read(pair.events) << "\nPASS 12\n";
    log.close();
    out << "PASS " << n << "\n";
    out.close();
    checkRefs(root, id, pid, pair, slots);
    checkModel(root, id, pid, slots);
    checkChain(root, id, pid, pair, slots, inputs);
}
} // namespace bridge
