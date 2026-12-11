#define COBJMACROS
#include <windows.h>
#include <initguid.h>
#include <uiautomationclient.h>
#include <stdio.h>
#include <stdlib.h>

static volatile LONG mentions;
static HRESULT STDMETHODCALLTYPE query(IUIAutomationNotificationEventHandler *self, REFIID iid, void **result) {
    if (!result) return E_POINTER;
    *result = NULL;
    if (!IsEqualIID(iid, &IID_IUnknown) &&
        !IsEqualIID(iid, &IID_IUIAutomationNotificationEventHandler)) return E_NOINTERFACE;
    *result = self;
    return S_OK;
}
static ULONG STDMETHODCALLTYPE retain(IUIAutomationNotificationEventHandler *self) { (void)self; return 2; }
static ULONG STDMETHODCALLTYPE release(IUIAutomationNotificationEventHandler *self) { (void)self; return 1; }
static HRESULT STDMETHODCALLTYPE notify(IUIAutomationNotificationEventHandler *self, IUIAutomationElement *sender,
                                        enum NotificationKind kind, enum NotificationProcessing priority, BSTR text, BSTR activity) {
    (void)self; (void)sender; (void)kind; (void)priority; (void)activity;
    if (text && !wcscmp(text,L"Required.")) InterlockedOr(&mentions,1);
    if (text && !wcscmp(text,L"Name accepted.")) InterlockedOr(&mentions,2);
    if (text) printf("UI Automation notification: %ls\n", text);
    fflush(stdout);
    return S_OK;
}

typedef struct {
    DWORD pid;
    HWND window;
} WindowSearch;

static BOOL CALLBACK find_workspace(HWND window, LPARAM context) {
    WindowSearch *search = (WindowSearch *)context;
    DWORD pid;
    GetWindowThreadProcessId(window, &pid);
    if (pid != search->pid) return TRUE;
    wchar_t name[64];
    if (!GetClassNameW(window, name, 64) || wcscmp(name, L"TezzGuiWnd")) return TRUE;
    search->window = window;
    return FALSE;
}

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    WindowSearch search = { .pid = (DWORD)strtoul(argv[1], NULL, 10) };
    if (!search.pid) return 1;
    IUIAutomationNotificationEventHandlerVtbl methods = {query,retain,release,notify};
    IUIAutomationNotificationEventHandler handler = {&methods};
    if (FAILED(CoInitializeEx(NULL,COINIT_MULTITHREADED))) return 1;
    IUIAutomation5 *uia = NULL;
    HRESULT status = CoCreateInstance(&CLSID_CUIAutomation8,NULL,CLSCTX_INPROC_SERVER,
                                     &IID_IUIAutomation5,(void **)&uia);
    if (FAILED(status)) { printf("COM %08lx\n",(unsigned long)status); return 2; }
    for (int i = 0; i < 80 && !search.window; ++i) {
        EnumWindows(find_workspace, (LPARAM)&search);
        if (!search.window) Sleep(50);
    }
    if (!search.window) return 3;
    IUIAutomationElement *element = NULL;
    status = IUIAutomation5_ElementFromHandle(uia,search.window,&element);
    if (FAILED(status)) return 4;
    status = IUIAutomation5_AddNotificationEventHandler(uia,element,TreeScope_Subtree,NULL,&handler);
    if (FAILED(status)) { printf("subscribe %08lx\n",(unsigned long)status); return 5; }
    puts("UI Automation notification listener ready");
    fflush(stdout);
    for (int i = 0; i < 100 && mentions != 3; ++i) Sleep(100);
    IUIAutomation5_RemoveNotificationEventHandler(uia,element,&handler);
    IUIAutomationElement_Release(element);
    IUIAutomation5_Release(uia);
    CoUninitialize();
    return mentions == 3 ? 0 : 6;
}
