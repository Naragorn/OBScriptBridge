#include "suite.hpp"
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
} // namespace
std::string hashFile(const fs::path &path, std::size_t limit) {
    return digest(read(path, limit));
}
void suite(const fs::path &root, Word pid, Word runtime, Word message) {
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
    for (Word i = 0; i < n; ++i) {
        auto number = [&] { return std::bit_cast<std::int32_t>(input.u32()); };
        Case c{number(), number(), number(), input.u32(), input.u32(), input.u32()};
        Result r = run(pair, c);
        int expected = number();
        int calls = number();
        out << i << " " << r.value << " " << r.count;
        for (auto point : r.visits)
            out << " " << point.x << " " << point.y;
        out << "\n";
        require(r.value == expected && r.count == calls, "result or call count mismatch");
    }
    input.end();
    out << "PASS " << n << "\n";
    out.close();
}
} // namespace bridge
