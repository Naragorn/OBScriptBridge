#pragma once
#include "vm.hpp"
#include <cstring>
namespace bridge::native {
template <class T> T field(const void *p, std::size_t offset) {
    require(p != nullptr, "missing native object");
    T out;
    std::memcpy(&out, static_cast<const char *>(p) + offset, sizeof(out));
    return out;
}
inline void *pointer(const void *p, std::size_t offset) {
    return field<void *>(p, offset);
}
inline bool named(const void *p, const char *name) {
    return p && std::strcmp(static_cast<const char *>(p), name) == 0;
}
inline void checkForm(void *form, Word id, Word type) {
    require(field<unsigned char>(form, 8) == type && field<Word>(form, 0x10) == id,
            "wrong native form");
}
} // namespace bridge::native
