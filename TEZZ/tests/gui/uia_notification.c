#define COBJMACROS
#include <windows.h>
#include <initguid.h>
#include <uiautomationclient.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static volatile LONG mentions;
static int print_preview;
static int kit_access;
static int kit_gallery;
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
    if (text && kit_gallery){
        if (!wcscmp(text,L"Playing")) InterlockedOr(&mentions,1);
        if (!wcscmp(text,L"Paused")) InterlockedOr(&mentions,2);
    } else if (text && kit_access){
        if (!wcscmp(text,L"Review changes.")) InterlockedOr(&mentions,1);
    } else if (text && print_preview){
        if (!wcscmp(text,L"Page 2 of 2")) InterlockedOr(&mentions,1);
        if (!wcscmp(text,L"Cancelled")) InterlockedOr(&mentions,2);
        if (!wcscmp(text,L"Sent to the print service")) InterlockedOr(&mentions,4);
    } else if (text){
        if (!wcscmp(text,L"Required.")) InterlockedOr(&mentions,1);
        if (!wcscmp(text,L"Name accepted.")) InterlockedOr(&mentions,2);
    }
    if (text) printf("UI Automation notification: %ls\n", text);
    fflush(stdout);
    return S_OK;
}

typedef struct {
    DWORD pid;
    HWND window;
} WindowSearch;

static BOOL CALLBACK find_app_window(HWND window, LPARAM context) {
    WindowSearch *search = (WindowSearch *)context;
    DWORD pid;
    GetWindowThreadProcessId(window, &pid);
    if (pid != search->pid) return TRUE;
    wchar_t name[64];
    if (!GetClassNameW(window, name, 64) || wcscmp(name, L"TezzGuiWnd")) return TRUE;
    search->window = window;
    return FALSE;
}

static int named_edit(IUIAutomation5 *uia, IUIAutomationElement *window, const wchar_t *expected, int require_value) {
    VARIANT type;
    VariantInit(&type);
    V_VT(&type) = VT_I4;
    V_I4(&type) = UIA_EditControlTypeId;
    IUIAutomationCondition *condition = NULL;
    if (FAILED(IUIAutomation5_CreatePropertyCondition(uia, UIA_ControlTypePropertyId, type, &condition))) return 0;
    IUIAutomationElementArray *edits = NULL;
    HRESULT status = IUIAutomationElement_FindAll(window, TreeScope_Descendants, condition, &edits);
    IUIAutomationCondition_Release(condition);
    if (FAILED(status) || !edits) return 0;
    int count = 0;
    IUIAutomationElement *edit = NULL;
    IUIAutomationElementArray_get_Length(edits, &count);
    if (count == 1) IUIAutomationElementArray_GetElement(edits, 0, &edit);
    IUIAutomationElementArray_Release(edits);
    if (!edit) return 0;
    BSTR name = NULL;
    IUnknown *pattern = NULL;
    BOOL focusable = FALSE;
    IUIAutomationElement_get_CurrentName(edit, &name);
    IUIAutomationElement_get_CurrentIsKeyboardFocusable(edit, &focusable);
    if (require_value) IUIAutomationElement_GetCurrentPattern(edit, UIA_ValuePatternId, &pattern);
    int passed = name && !wcscmp(name, expected) && focusable && (!require_value || pattern);
    if (pattern) IUnknown_Release(pattern);
    SysFreeString(name);
    IUIAutomationElement_Release(edit);
    return passed;
}

int main(int argc, char **argv) {
    if (argc != 2 && argc != 3) return 1;
    if (argc == 3){
        if (!strcmp(argv[2],"--print-preview")) print_preview = 1;
        else if (!strcmp(argv[2],"--kit-access")) kit_access = 1;
        else if (!strcmp(argv[2],"--kit-gallery")) kit_gallery = 1;
        else return 1;
    }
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
        EnumWindows(find_app_window, (LPARAM)&search);
        if (!search.window) Sleep(50);
    }
    if (!search.window) return 3;
    IUIAutomationElement *element = NULL;
    // Window enumeration can succeed before the provider starts pumping.
    for (int i = 0; i < 30; ++i) {
        status = IUIAutomation5_ElementFromHandle(uia,search.window,&element);
        if (SUCCEEDED(status) && element) break;
        if (!IsWindow(search.window)) break;
        Sleep(50);
    }
    if (FAILED(status) || !element) {
        printf("ElementFromHandle %08lx\n",(unsigned long)status);
        return 4;
    }
    status = IUIAutomation5_AddNotificationEventHandler(uia,element,TreeScope_Subtree,NULL,&handler);
    if (FAILED(status)) { printf("subscribe %08lx\n",(unsigned long)status); return 5; }
    int gallery_edit = !kit_gallery;
    for (int i = 0; i < 40 && !gallery_edit; ++i) {
        gallery_edit = named_edit(uia,element,L"Playlist name",0);
        if (!gallery_edit) Sleep(50);
    }
    if (kit_gallery) puts(gallery_edit ? "UI Automation found the focusable gallery edit" : "Gallery edit missing");
    puts("UI Automation notification listener ready");
    fflush(stdout);
    LONG expected = kit_access ? 1 : print_preview ? 7 : 3;
    int attempts = print_preview ? 500 : 100;
    for (int i = 0; i < attempts && mentions != expected; ++i) Sleep(100);
    IUIAutomation5_RemoveNotificationEventHandler(uia,element,&handler);
    int matched = mentions == expected;
    int edit_ok = kit_gallery ? gallery_edit :
                  (kit_access || print_preview || (matched && named_edit(uia,element,L"Workspace name",1)));
    if (print_preview && matched) puts("UI Automation received print page, cancellation and submission announcements");
    if (!kit_gallery && !kit_access && !print_preview && edit_ok) puts("UI Automation found the named native edit and its value pattern");
    IUIAutomationElement_Release(element);
    IUIAutomation5_Release(uia);
    CoUninitialize();
    return !matched ? 6 : (edit_ok ? 0 : 7);
}
