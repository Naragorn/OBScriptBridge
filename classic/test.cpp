#include "probe.hpp"
#include <cassert>
#include <cstdio>
int main() {
    Case item{1, 1, 1, 3, 2, 4, 0, 1};
    assert(valid(item));
    assert(blocked(item.map, 0, 1, 3));
    assert(!blocked(item.map, 1, 0, 3));
    item.map = 512;
    assert(!valid(item));
    item.map = 2;
    item.direction = 3;
    assert(!valid(item));
    item.direction = 0;
    item.side = 6;
    assert(!valid(item));
    double a = 6, b = 7;
    bool ok = hold(&a, &b, [&]() {
        a = 12;
        b = 42;
        return false;
    });
    assert(!ok && a == 6 && b == 7);
    assert(!hold(&a, &a, [] { return true; }));
    FILE *f = fopen("expanded.bin", "rb");
    unsigned n[2];
    assert(f && fread(n, 8, 1, f) == 1 && n[1] == 4935);
    for (unsigned i = 0; i < n[1]; i++)
        assert(fread(&item, sizeof item, 1, f) == 1 && valid(item));
    assert(fgetc(f) == EOF);
    fclose(f);
}
