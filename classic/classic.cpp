#define WIN32_LEAN_AND_MEAN
#define _CRT_SECURE_NO_WARNINGS
#include "live.hpp"
#include "probe.hpp"
#include <cstdio>
#include <cstring>
#include <windows.h>
// Only the x86 ABI fields used by this one-off probe are represented here.
// Interface and field layout references are documented in README.md.
using U = unsigned;
using B = unsigned char;
using P = void *;
struct API {
    U version, game, edver, editor;
    P reg, opcode;
    P (*query)(U);
    U (*handle)();
};
struct Info {
    U v;
    const char *name;
    U ver;
};
struct Message {
    const char *sender;
    U type, len;
    P data;
};
struct Messaging {
    U version;
    bool (*listen)(U, const char *, void (*)(Message *));
};
struct E {
    union {
        double num;
        P arr;
    };
    B type;
};
static_assert(sizeof(E) == 16 && sizeof(P) == 4);
struct Arrays {
    P (*make)(const E *, U, P);
    P createString, createMap;
    bool (*assign)(P, double *);
    void (*set)(P, const E &, const E &);
    P append;
    U (*size)(P);
    P (*lookup)(U);
    bool (*get)(P, const E &, E &);
};
struct Scripts {
    bool (*call)(P, P, P, E *, B, ...);
    U (*args)(P, B *);
};
static Arrays *arr;
static Scripts *fns;
static FILE *logFile;
static char dir[1024];
static B pairData[568];
static Case cases[4935];
static P caller, callee;
static double *terrain, *events;
template <class T> static T read(P ptr, U offset) {
    T v;
    memcpy(&v, static_cast<B *>(ptr) + offset, sizeof(T));
    return v;
}
static E num(unsigned n) {
    E e{};
    e.type = 1;
    e.num = n;
    return e;
}
struct Grid {
    P top, rows[30];
    bool populate(U n, U mask) {
        if (!validGrid(n, mask))
            return false;
        if (!top) {
            E lines[30]{}, cells[30]{};
            for (U i = 0; i < n; ++i)
                cells[i] = num(0);
            for (U i = 0; i < n; ++i) {
                rows[i] = arr->make(cells, n, callee);
                if (!rows[i] || arr->size(rows[i]) != n)
                    return false;
                lines[i].type = 4;
                lines[i].arr = rows[i];
            }
            top = arr->make(lines, n, callee);
            if (!top || arr->size(top) != n)
                return false;
        }
        for (U i = 0; i < n; ++i) {
            E line{};
            if (!arr->get(top, num(i), line) || line.type != 4 || line.arr != rows[i])
                return false;
            for (U j = 0; j < n; ++j) {
                E e = num(mask ? blocked(mask, i, j, n) : 0), got{};
                arr->set(rows[i], num(j), e);
                if (!arr->get(rows[i], num(j), got) || got.type != 1 || got.num != e.num)
                    return false;
            }
        }
        return true;
    }
};
static bool run() {
    Grid grids[6][2]{};
    unsigned mismatches = 0;
    for (U i = 0; i < 4935; ++i) {
        auto c = cases[i];
        U n = c.side;
        if (!valid(c))
            return false;
        auto &[a, b] = grids[n];
        if (!a.populate(n, c.map) || !b.populate(n, c.events) || !arr->assign(a.top, terrain) ||
            !arr->assign(b.top, events)) {
            fprintf(logFile, "grid failed %u\n", i);
            return false;
        }
        E result{};
        bool ok = c.direction
                      ? fns->call(caller, nullptr, nullptr, &result, 3, c.x, c.y, c.direction)
                      : fns->call(callee, nullptr, nullptr, &result, 2, c.x, c.y);
        if (!ok || result.type != 1) {
            fprintf(logFile, "call failed %u success=%u type=%u\n", i, ok, result.type);
            return false;
        }
        fprintf(logFile, "%u %.17g\n", i, result.num);
        mismatches += result.num != c.expected;
    }
    fprintf(logFile, "mismatches %u\n", mismatches);
    return mismatches == 0;
}
static bool script(P obj, U offset, U length) {
    return obj && read<B>(obj, 4) == 13 && read<U>(obj, 0x20) == length && read<P>(obj, 0x30) &&
           !memcmp(read<P>(obj, 0x30), pairData + offset, length);
}
static P ref(P obj) {
    P first = read<P>(obj, 0x40);
    return first ? read<P>(first, 8) : nullptr;
}
// Locate the active load-order index by matching both compiled scripts.
// The saved quest's actual variables are restored on every normal return.
static bool locate() {
    auto lookup = reinterpret_cast<P (*)(U)>(0x0046B250u);
    const B expected[] = {
#include "lookup.inc"
    };
    static_assert(sizeof(expected) == 15);
    if (memcmp(reinterpret_cast<const void *>(lookup), expected, sizeof expected))
        return false;
    for (U idx = 1; idx < 255; ++idx) {
        U base = idx << 24;
        caller = lookup(base | 0x51bf49);
        callee = lookup(base | 0x51bf4a);
        if (!script(caller, 32, 294) || !script(callee, 342, 226))
            continue;
        P q = lookup(base | 0xed3), s = lookup(base | 0xed4);
        fprintf(logFile, "byte-identical caller 294 callee 226 idx=%u quest=%p script=%p\n", idx, q,
                s);
        if (!q || !s || read<B>(q, 4) != 59 || read<B>(s, 4) != 13 || ref(caller) != callee ||
            ref(callee) != q)
            return false;
        P list = read<P>(q, 0x58);
        if (!list || read<P>(list, 0) != s)
            return false;
        P entry = read<P>(list, 0xc);
        for (U i = 0; entry && i < 10000; ++i, entry = read<P>(entry, 4)) {
            P var = read<P>(entry, 0);
            if (!var)
                continue;
            U id = read<U>(var, 0);
            auto value = reinterpret_cast<double *>(static_cast<B *>(var) + 8);
            if (id == 1465)
                terrain = value;
            if (id == 1694)
                events = value;
        }
        B types[256]{};
        U outer = fns->args(caller, types), inner = fns->args(callee, types);
        fprintf(logFile, "refs match, quest vars %p %p arities %u %u\n", terrain, events, outer,
                inner);
        return outer == 3 && inner == 2 && terrain && events;
    }
    return false;
}
static FILE *openLocal(const char *name, const char *mode) {
    char path[1150];
    snprintf(path, sizeof path, "%s%s", dir, name);
    return fopen(path, mode);
}
static bool loadFiles() {
    FILE *p = openLocal("pair.bin", "rb");
    if (!p)
        return false;
    bool ok = fread(pairData, sizeof pairData, 1, p) == 1 && fgetc(p) == EOF;
    fclose(p);
    if (!ok)
        return false;
    FILE *c = openLocal("expanded.bin", "rb");
    if (!c)
        return false;
    U h[2];
    ok = fread(h, sizeof h, 1, c) == 1 && h[0] == 0x31434f4d && h[1] == 4935 &&
         fread(cases, sizeof cases, 1, c) == 1 && fgetc(c) == EOF;
    fclose(c);
    return ok;
}
static bool cellEquals(const Grid &g, U x, U y, double value) {
    E line{}, cell{};
    return arr->get(g.top, num(x), line) && line.type == 4 && line.arr == g.rows[x] &&
           arr->get(line.arr, num(y), cell) && cell.type == 1 && cell.num == value;
}

static void edit(const Grid &g, U x, U y, double value) {
    E entry{};
    entry.type = 1;
    entry.num = value;
    arr->set(g.rows[x], num(y), entry);
}

// Array pointers are opaque xOBSE IDs on this ABI. The quest stores their
// numeric double conversions. Verify both the actual slots and the API lookup.
static bool resolves(double slot, const Grid &g) {
    const auto id = reinterpret_cast<U>(g.top);
    return slot == id && arr->lookup(id) == g.top;
}

static bool runLive(FILE *log) {
    Grid a{}, b{}, c{}, small{};
    if (!a.populate(30, 0) || !b.populate(30, 0) || !c.populate(30, 0) || !small.populate(1, 0))
        return false;
    double lastA = 0, lastB = 0;
    for (const auto &step : liveSteps) {
        if (lastA != step.aValue)
            edit(a, 28, 29, step.aValue);
        if (lastB != step.bValue)
            edit(b, 29, 29, step.bValue);
        lastA = step.aValue;
        lastB = step.bValue;
        auto &map = step.terrain == 'A' ? a : step.terrain == 'C' ? c : small;
        auto &event = step.events == 'B' ? b : c;
        auto readback = [&]() {
            return resolves(*terrain, map) && resolves(*events, event) &&
                   cellEquals(a, 28, 29, lastA) && cellEquals(b, 29, 29, lastB);
        };
        if (!arr->assign(map.top, terrain) || !arr->assign(event.top, events) || !readback())
            return false;
        E result{};
        bool ok = step.direction ? fns->call(caller, nullptr, nullptr, &result, 3, step.x, step.y,
                                             step.direction)
                                 : fns->call(callee, nullptr, nullptr, &result, 2, step.x, step.y);
        if (!ok || result.type != 1 || !readback())
            return false;
        if (fprintf(log, "%s %c %c %d %d %d %.0f %.0f %.17g %.17g %.17g\n", step.name, step.terrain,
                    step.events, step.x, step.y, step.direction, *terrain, *events, lastA, lastB,
                    result.num) < 0)
            return false;
    }
    return true;
}

static void liveProbe() {
    FILE *log = openLocal("MooClassicLive.txt", "w");
    if (!log)
        return;
    fprintf(log, "classic-live-v1 pid=%lu\n", GetCurrentProcessId());
    const double a = *terrain, b = *events;
    bool ok = hold(terrain, events, [&]() { return runLive(log); });
    fprintf(log, "restored=%d ok=%d\n", *terrain == a && *events == b, ok);
    fclose(log);
}

static void message(Message *msg) {
    static bool done;
    if (done || msg->type != 8 || !msg->data)
        return;
    done = true;
    fprintf(logFile, "PostLoadGame success\n");
    if (loadFiles() && locate()) {
        double a = *terrain, b = *events;
        bool ok = hold(terrain, events, run);
        fprintf(logFile, "restored=%d ok=%d\n", *terrain == a && *events == b, ok);
        if (ok && *terrain == a && *events == b)
            liveProbe();
    } else
        fprintf(logFile, "preflight failed\n");
    fclose(logFile);
}
extern "C" __declspec(dllexport) bool OBSEPlugin_Query(const API *api, Info *info) {
    *info = {3, "MooClassic", 1};
    return api->version == 22 && api->game == 0x010201a0 && !api->editor;
}
extern "C" __declspec(dllexport) bool OBSEPlugin_Load(const API *api) {
    DWORD n = GetModuleFileNameA(GetModuleHandleA("MooClassic.dll"), dir, sizeof dir);
    if (!n || n >= sizeof dir || !strstr(dir, "obvr-harness\\slot-"))
        return false;
    auto last = strrchr(dir, '\\');
    if (!last)
        return false;
    last[1] = 0;
    logFile = openLocal("MooClassicResults.txt", "w");
    if (!logFile)
        return false;
    setvbuf(logFile, nullptr, _IOFBF, 4096);
    auto messages = static_cast<Messaging *>(api->query(4));
    arr = static_cast<Arrays *>(api->query(5));
    fns = static_cast<Scripts *>(api->query(7));
    bool ok = messages && arr && fns && messages->listen(api->handle(), "OBSE", message);
    fprintf(logFile, "plugin loaded game=%08X xOBSE=%u pid=%lu listener=%d\n", api->game,
            api->version, GetCurrentProcessId(), ok);
    fflush(logFile);
    return ok;
}
