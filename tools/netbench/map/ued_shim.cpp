// Runs UnrealEd commands on Linux: replaces MapConvertCommandlet::Main. UED_CMDS: file with one command per line.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <execinfo.h>
#include <unistd.h>
extern "C" wchar_t GErrorHist[4096];
static void hist() { fprintf(stderr, "SHIM exit, GErrorHist: %ls\n", GErrorHist); }
static void onsig(int s) { void* a[60]; int n = backtrace(a, 60); fprintf(stderr, "SHIM signal %d\n", s); backtrace_symbols_fd(a, n, 2); _exit(99); }
struct FOutputDevice; extern "C" FOutputDevice* GLog;
struct UEditorEngine { int Exec(const wchar_t*, FOutputDevice&); static UEditorEngine* CreateEditorEngine(int); };
extern "C" int GIsEditor, GIsRequestingExit;
extern "C" UEditorEngine* GEditor;
#include <dlfcn.h>
#include <wchar.h>
struct UClass; struct UPackageMap;
// the editor asks for the Windows renderer by name; the headless one does for building a map
struct UObject { static UClass* StaticLoadClass(UClass*, UObject*, const wchar_t*, const wchar_t*, unsigned, UPackageMap*); };
__attribute__((visibility("default"))) UClass* UObject::StaticLoadClass(UClass* B, UObject* O, const wchar_t* N, const wchar_t* F, unsigned L, UPackageMap* M) {
    typedef UClass* (*Fn)(UClass*, UObject*, const wchar_t*, const wchar_t*, unsigned, UPackageMap*);
    static Fn real = (Fn)dlsym(RTLD_NEXT, "_ZN7UObject15StaticLoadClassEP6UClassPS_PKwS4_jP11UPackageMap");
    if (N && !wcscmp(N, L"D3D9Drv.D3D9RenderDevice")) N = L"Engine.NullRenderDevice";
    return real(B, O, N, F, L, M);
}
// UTransactor (undo) is abstract here: its methods only assert. Undo is not needed, so these return.
__attribute__((visibility("default"))) void appFailAssert(const char* E, const char* F, int L) {
    typedef void (*Fn)(const char*, const char*, int);
    if (!strcmp(E, "0") && strstr(F, "/Editor/Inc/Editor.h") && L >= 400 && L <= 430) { static int n; if (n++ < 12) fprintf(stderr, "SHIM undo call skipped (line %d)\n", L); return; }
    ((Fn)dlsym(RTLD_NEXT, "_Z13appFailAssertPKcS0_i"))(E, F, L);
}
// the rebuild options UnrealEd's build dialog fills in: name, BSP optimization (2 = optimal), flags, balance, portal bias
struct RebuildOptions { void* Name; int Num, Max; int Bsp, Flags, Balance, PortalBias; int Rest[64]; };
extern "C" RebuildOptions* GRebuildTools;
static RebuildOptions Options = { 0, 0, 0, 2, 0, 15, 70, {0} };
struct UMapConvertCommandlet { int Main(const wchar_t*); };
__attribute__((visibility("default"))) int UMapConvertCommandlet::Main(const wchar_t*) {
    atexit(hist); signal(SIGSEGV, onsig); signal(SIGABRT, onsig); signal(SIGFPE, onsig); signal(SIGILL, onsig);
    GIsEditor = 1; GEditor = UEditorEngine::CreateEditorEngine(0);
    if (!GRebuildTools) GRebuildTools = &Options;
    fprintf(stderr, "SHIM GEditor=%p\n", (void*)GEditor);
    if (!GEditor) return 1;

    FILE* f = fopen(getenv("UED_CMDS"), "r"); char b[1024]; wchar_t w[1024];
    while (fgets(b, sizeof b, f)) { b[strcspn(b, "\r\n")] = 0; if (!*b) continue;
        size_t i = 0; for (; b[i]; i++) w[i] = (unsigned char)b[i]; w[i] = 0;
        fprintf(stderr, "SHIM > %s\n", b); fprintf(stderr, "SHIM = %d\n", GEditor->Exec(w, *GLog)); }
    fclose(f); fflush(0); _exit(0); }
