#import <AppKit/AppKit.h>
#import <Carbon/Carbon.h>
#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>
#import <PDFKit/PDFKit.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#include <stdlib.h>
#include <string.h>

typedef void (*VoidCallback)(void);
typedef void (*MoveCallback)(double x, double y);
typedef void (*StrCallback)(const char *str);
typedef void (*BoolCallback)(int val);
typedef void (*SavedAsCallback)(const char *src, const char *dest);

static VoidCallback g_button_click_cb = NULL;
static VoidCallback g_button_turn_off_cb = NULL;
static SavedAsCallback g_preview_save_as_cb = NULL;
static MoveCallback g_button_move_cb = NULL;
static StrCallback g_toolbar_mode_cb = NULL;
static VoidCallback g_hotkey_cb = NULL;
static StrCallback g_preview_rename_cb = NULL;
static StrCallback g_preview_action_cb = NULL;
static BoolCallback g_preview_hover_cb = NULL;

static NSPanel *g_shot_button = nil;
static NSPanel *g_toolbar = nil;
static NSButton *g_tb_area_btn = nil;
static NSButton *g_tb_screen_btn = nil;
static NSString *g_tb_selected = @"screen";

static NSPanel *g_preview = nil;
static NSTextField *g_preview_name_field = nil;
static NSTextField *g_preview_warn_label = nil;
static NSImageView *g_preview_thumb = nil;
static NSString *g_preview_pdf_path = nil;
static BOOL g_preview_renaming = NO;
static NSSavePanel *g_save_panel = nil;
static NSString *g_save_format = @"pdf";
static NSAlert *g_turn_off_alert = nil;
static NSAlert *g_error_alert = nil;
static id g_tb_click_monitor = nil;
static NSUInteger g_tb_opened = 0;

static EventHotKeyRef g_main_hotkey_ref = NULL;
static EventHotKeyRef g_tb_enter_ref = NULL;
static EventHotKeyRef g_tb_esc_ref = NULL;
static EventHandlerRef g_hotkey_handler_ref = NULL;

static OSType four_char_sig(const char *s) {
    return ((OSType)s[0] << 24) | ((OSType)s[1] << 16) | ((OSType)s[2] << 8) | (OSType)s[3];
}

// =========================================================================
// Carbon Global Hotkey (main shortcut + temporary toolbar Enter/Esc)
// =========================================================================
static void close_toolbar_internal(void);

static OSStatus hotkey_event_handler(EventHandlerCallRef next, EventRef event, void *userData) {
    (void)next;
    (void)userData;
    EventHotKeyID hkId;
    if (GetEventParameter(event, kEventParamDirectObject, typeEventHotKeyID, NULL, sizeof(hkId), NULL, &hkId) != noErr) {
        return noErr;
    }
    if (hkId.id == 1 && g_hotkey_cb) {
        g_hotkey_cb();
    } else if (hkId.id == 2 && g_toolbar && g_toolbar.isVisible) {
        // Enter starts preselected mode.
        NSString *mode = g_tb_selected ?: @"screen";
        close_toolbar_internal();
        if (g_toolbar_mode_cb) {
            g_toolbar_mode_cb([mode UTF8String]);
        }
    } else if (hkId.id == 3 && g_toolbar && g_toolbar.isVisible) {
        // Esc closes toolbar.
        close_toolbar_internal();
    }
    return noErr;
}

static void ensure_hotkey_handler(void) {
    if (g_hotkey_handler_ref) return;
    EventTypeSpec spec = { kEventClassKeyboard, kEventHotKeyPressed };
    InstallApplicationEventHandler(&hotkey_event_handler, 1, &spec, NULL, &g_hotkey_handler_ref);
}

// Returns 0 on success, non-zero OSStatus (e.g. eventHotKeyExistsErr = -9878) on conflict.
// On failure, leaves any previously registered hotkey untouched!
int pandashot_mac_register_hotkey(uint32_t keycode, uint32_t mods, VoidCallback cb) {
    __block OSStatus result = -1;
    dispatch_block_t work = ^{
        ensure_hotkey_handler();
        EventHotKeyRef newRef = NULL;
        EventHotKeyID hkId = { four_char_sig("PSHT"), 1 };
        OSStatus st = RegisterEventHotKey(
            keycode,
            mods,
            hkId,
            GetApplicationEventTarget(),
            (OptionBits)kEventHotKeyExclusive,
            &newRef
        );
        if (st == noErr) {
            if (g_main_hotkey_ref) {
                UnregisterEventHotKey(g_main_hotkey_ref);
            }
            g_main_hotkey_ref = newRef;
            g_hotkey_cb = cb;
        }
        result = st;
    };
    if ([NSThread isMainThread]) {
        work();
    } else {
        dispatch_sync(dispatch_get_main_queue(), work);
    }
    return (int)result;
}

void pandashot_mac_unregister_hotkey(void) {
    dispatch_block_t work = ^{
        if (g_main_hotkey_ref) {
            UnregisterEventHotKey(g_main_hotkey_ref);
            g_main_hotkey_ref = NULL;
        }
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

// =========================================================================
// Nonactivating floating Shot Button
// =========================================================================
@interface PandaShotFloatingPanel : NSPanel
@end
@implementation PandaShotFloatingPanel
- (BOOL)canBecomeKeyWindow { return NO; }
- (BOOL)canBecomeMainWindow { return NO; }
@end

// Our dialogs must sit above our own status-level panels and over full-screen apps.
static void raise_dialog(NSWindow *w) {
    [w setLevel:(NSWindowLevel)CGWindowLevelForKey(kCGStatusWindowLevelKey) + 1];
    [w setCollectionBehavior:
        NSWindowCollectionBehaviorMoveToActiveSpace
        | NSWindowCollectionBehaviorFullScreenAuxiliary];
}

// Asks whether to turn the Shot Button off (secondary click on the button).
static void ask_turn_off_shot_button(void) {
    if (g_turn_off_alert) return;
    NSRunningApplication *prior = [[NSWorkspace sharedWorkspace] frontmostApplication];
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = @"Turn off the Shot Button?";
    alert.informativeText = @"You can still take Shots from the menu bar icon or with your shortcut. "
                            @"To bring the button back, open Settings from the menu bar icon.";
    [alert addButtonWithTitle:@"Turn Off"];
    NSButton *cancel = [alert addButtonWithTitle:@"Cancel"];
    cancel.keyEquivalent = @"\033";
    raise_dialog(alert.window);
    g_turn_off_alert = alert;
    [NSApp activateIgnoringOtherApps:YES];
    NSModalResponse res = [alert runModal];
    g_turn_off_alert = nil;
    [prior activateWithOptions:0];
    if (res == NSAlertFirstButtonReturn && g_button_turn_off_cb) g_button_turn_off_cb();
}

// Says why a Shot failed: without this a failed Shot looks like nothing happened.
void pandashot_mac_show_error(const char *text, int permission) {
    NSString *info = text ? [NSString stringWithUTF8String:text] : @"";
    // performBlock, not dispatch: a modal alert must not block the main dispatch queue.
    CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{
        if (g_error_alert) return;
        NSRunningApplication *prior = [[NSWorkspace sharedWorkspace] frontmostApplication];
        NSAlert *alert = [[NSAlert alloc] init];
        alert.alertStyle = NSAlertStyleWarning;
        alert.messageText = @"The Shot was not taken";
        alert.informativeText = info ?: @"";
        if (permission) [alert addButtonWithTitle:@"Open System Settings"];
        NSButton *ok = [alert addButtonWithTitle:permission ? @"Close" : @"OK"];
        if (permission) ok.keyEquivalent = @"\033";
        raise_dialog(alert.window);
        g_error_alert = alert;
        [NSApp activateIgnoringOtherApps:YES];
        NSModalResponse res = [alert runModal];
        g_error_alert = nil;
        if (permission && res == NSAlertFirstButtonReturn) {
            [[NSWorkspace sharedWorkspace] openURL:[NSURL URLWithString:
                @"x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"]];
        } else {
            [prior activateWithOptions:0];
        }
    });
    CFRunLoopWakeUp(CFRunLoopGetMain());
}

static const CGFloat kDragStartDistance = 12.0;

@interface PandaShotButtonView : NSView
@property (nonatomic) NSPoint dragStartScreen;
@property (nonatomic) NSPoint winStartOrigin;
@property (nonatomic) BOOL didDrag;
@end

@implementation PandaShotButtonView
- (BOOL)acceptsFirstMouse:(NSEvent *)event { return YES; }

- (void)drawRect:(NSRect)dirtyRect {
    (void)dirtyRect;
    // The app icon has a transparent margin (824 of 1024 is the logo); crop it so the logo fills the button.
    NSImage *icon = [NSImage imageNamed:NSImageNameApplicationIcon];
    NSSize s = icon.size;
    NSRect logo = NSMakeRect(s.width * 100 / 1024, s.height * 100 / 1024, s.width * 824 / 1024, s.height * 824 / 1024);
    [icon drawInRect:NSInsetRect(self.bounds, 1, 1) fromRect:logo operation:NSCompositingOperationSourceOver fraction:1.0];
}

- (void)mouseDown:(NSEvent *)event {
    self.dragStartScreen = [NSEvent mouseLocation];
    self.winStartOrigin = self.window.frame.origin;
    self.didDrag = NO;
}

- (void)mouseDragged:(NSEvent *)event {
    NSPoint cur = [NSEvent mouseLocation];
    CGFloat dx = cur.x - self.dragStartScreen.x;
    CGFloat dy = cur.y - self.dragStartScreen.y;
    // A hand often slips a few points while clicking; only a clear move is a drag.
    if (hypot(dx, dy) > kDragStartDistance) {
        self.didDrag = YES;
    }
    if (self.didDrag) {
        [self.window setFrameOrigin:NSMakePoint(self.winStartOrigin.x + dx, self.winStartOrigin.y + dy)];
    }
}

// Two-finger click, right click or Control-click.
- (void)rightMouseUp:(NSEvent *)event {
    (void)event;
    ask_turn_off_shot_button();
}

- (void)mouseUp:(NSEvent *)event {
    if (!self.didDrag && (event.modifierFlags & NSEventModifierFlagControl)) {
        ask_turn_off_shot_button();
        return;
    }
    if (self.didDrag) {
        NSPoint o = self.window.frame.origin;
        if (g_button_move_cb) g_button_move_cb(o.x, o.y);
    } else {
        if (g_button_click_cb) g_button_click_cb();
    }
}
@end

// macOS can leave a hidden panel stuck on one desktop: it then opens out of sight while another
// app is full screen, and setting its behavior again does not help. A new panel always joins every
// desktop, so our panels are made again each time they are shown.
static void discard_panel(NSPanel *__strong *panel) {
    [*panel orderOut:nil];
    *panel = nil;
}

static void place_shot_button(NSRect frame) {
    discard_panel(&g_shot_button);
    PandaShotFloatingPanel *p = [[PandaShotFloatingPanel alloc]
        initWithContentRect:frame
        styleMask:(NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel)
        backing:NSBackingStoreBuffered
        defer:NO];
    [p setFloatingPanel:YES];
    [p setHidesOnDeactivate:NO];
    [p setWorksWhenModal:YES];
    [p setOpaque:NO];
    [p setHasShadow:YES];
    [p setBackgroundColor:[NSColor clearColor]];
    [p setLevel:(NSWindowLevel)CGWindowLevelForKey(kCGStatusWindowLevelKey)];
    [p setCollectionBehavior:
        NSWindowCollectionBehaviorCanJoinAllSpaces
        | NSWindowCollectionBehaviorFullScreenAuxiliary
        | NSWindowCollectionBehaviorStationary
        | NSWindowCollectionBehaviorIgnoresCycle];
    PandaShotButtonView *view = [[PandaShotButtonView alloc] initWithFrame:NSMakeRect(0, 0, 52, 52)];
    [p setContentView:view];
    g_shot_button = p;
    [g_shot_button orderFrontRegardless];
}

// The Shot Button stays open for days, so check it whenever the desktop changes.
static void heal_shot_button_on_space_change(void) {
    static id observer = nil;
    if (observer) return;
    observer = [[[NSWorkspace sharedWorkspace] notificationCenter]
        addObserverForName:NSWorkspaceActiveSpaceDidChangeNotification
        object:nil queue:[NSOperationQueue mainQueue]
        usingBlock:^(NSNotification *note) {
            (void)note;
            if (g_shot_button.isVisible && !g_shot_button.isOnActiveSpace && NSEvent.pressedMouseButtons == 0) {
                place_shot_button(g_shot_button.frame);
            }
        }];
}

void pandashot_mac_set_shot_button(
    int visible,
    double x,
    double y,
    VoidCallback click_cb,
    MoveCallback move_cb,
    VoidCallback turn_off_cb
) {
    dispatch_block_t work = ^{
        g_button_click_cb = click_cb;
        g_button_move_cb = move_cb;
        g_button_turn_off_cb = turn_off_cb;
        if (!visible) {
            if (g_shot_button) {
                [g_shot_button orderOut:nil];
            }
            return;
        }
        place_shot_button(NSMakeRect(x, y, 52, 52));
        heal_shot_button_on_space_change();
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

// =========================================================================
// Toolbar Panel (EXACTLY Area and Screen; Document is hidden)
// =========================================================================
@interface PandaShotToolbarTarget : NSObject
- (void)pickArea:(id)sender;
- (void)pickScreen:(id)sender;
@end

static PandaShotToolbarTarget *g_tb_target = nil;

static void update_toolbar_selection_style(void) {
    BOOL areaSel = [g_tb_selected isEqualToString:@"area"];
    if (g_tb_area_btn) {
        [g_tb_area_btn setState:areaSel ? NSControlStateValueOn : NSControlStateValueOff];
        g_tb_area_btn.layer.backgroundColor = areaSel
            ? [NSColor colorWithCalibratedRed:0.18 green:0.48 blue:0.86 alpha:1.0].CGColor
            : [NSColor colorWithCalibratedWhite:0.22 alpha:1.0].CGColor;
    }
    if (g_tb_screen_btn) {
        [g_tb_screen_btn setState:areaSel ? NSControlStateValueOff : NSControlStateValueOn];
        g_tb_screen_btn.layer.backgroundColor = areaSel
            ? [NSColor colorWithCalibratedWhite:0.22 alpha:1.0].CGColor
            : [NSColor colorWithCalibratedRed:0.18 green:0.48 blue:0.86 alpha:1.0].CGColor;
    }
}

static void close_toolbar_internal(void) {
    if (g_tb_click_monitor) {
        [NSEvent removeMonitor:g_tb_click_monitor];
        g_tb_click_monitor = nil;
    }
    if (g_toolbar) {
        [g_toolbar orderOut:nil];
    }
    if (g_tb_enter_ref) { UnregisterEventHotKey(g_tb_enter_ref); g_tb_enter_ref = NULL; }
    if (g_tb_esc_ref) { UnregisterEventHotKey(g_tb_esc_ref); g_tb_esc_ref = NULL; }
}

@implementation PandaShotToolbarTarget
- (void)pickArea:(id)sender {
    (void)sender;
    g_tb_selected = @"area";
    close_toolbar_internal();
    if (g_toolbar_mode_cb) g_toolbar_mode_cb("area");
}
- (void)pickScreen:(id)sender {
    (void)sender;
    g_tb_selected = @"screen";
    close_toolbar_internal();
    if (g_toolbar_mode_cb) g_toolbar_mode_cb("screen");
}
@end

void pandashot_mac_show_toolbar(
    double x,
    double y,
    const char *selected_mode,
    StrCallback mode_cb
) {
    dispatch_block_t work = ^{
        g_toolbar_mode_cb = mode_cb;
        g_tb_selected = selected_mode ? [NSString stringWithUTF8String:selected_mode] : @"screen";
        if (![g_tb_selected isEqualToString:@"area"]) g_tb_selected = @"screen";

        NSRect frame = NSMakeRect(x, y, 200, 50);
        discard_panel(&g_toolbar);
        g_tb_target = [[PandaShotToolbarTarget alloc] init];
        PandaShotFloatingPanel *p = [[PandaShotFloatingPanel alloc]
            initWithContentRect:frame
            styleMask:(NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel)
            backing:NSBackingStoreBuffered
            defer:NO];
        [p setFloatingPanel:YES];
        [p setHidesOnDeactivate:NO];
        [p setWorksWhenModal:YES];
        [p setOpaque:NO];
        [p setHasShadow:YES];
        [p setBackgroundColor:[NSColor clearColor]];
        [p setLevel:(NSWindowLevel)CGWindowLevelForKey(kCGStatusWindowLevelKey)];
        [p setCollectionBehavior:
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorStationary
            | NSWindowCollectionBehaviorIgnoresCycle];

        NSView *bg = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, 200, 50)];
        [bg setWantsLayer:YES];
        bg.layer.backgroundColor = [NSColor colorWithCalibratedRed:0.10 green:0.12 blue:0.16 alpha:0.95].CGColor;
        bg.layer.cornerRadius = 12;
        bg.layer.borderWidth = 1;
        bg.layer.borderColor = [NSColor colorWithCalibratedWhite:1.0 alpha:0.25].CGColor;

        NSButton *areaBtn = [[NSButton alloc] initWithFrame:NSMakeRect(10, 9, 86, 32)];
        [areaBtn setTitle:@"Area"];
        [areaBtn setBordered:NO];
        [areaBtn setWantsLayer:YES];
        areaBtn.layer.cornerRadius = 8;
        areaBtn.contentTintColor = [NSColor whiteColor];
        areaBtn.font = [NSFont systemFontOfSize:13 weight:NSFontWeightSemibold];
        areaBtn.target = g_tb_target;
        areaBtn.action = @selector(pickArea:);
        [bg addSubview:areaBtn];
        g_tb_area_btn = areaBtn;

        NSButton *screenBtn = [[NSButton alloc] initWithFrame:NSMakeRect(104, 9, 86, 32)];
        [screenBtn setTitle:@"Screen"];
        [screenBtn setBordered:NO];
        [screenBtn setWantsLayer:YES];
        screenBtn.layer.cornerRadius = 8;
        screenBtn.contentTintColor = [NSColor whiteColor];
        screenBtn.font = [NSFont systemFontOfSize:13 weight:NSFontWeightSemibold];
        screenBtn.target = g_tb_target;
        screenBtn.action = @selector(pickScreen:);
        [bg addSubview:screenBtn];
        g_tb_screen_btn = screenBtn;

        [p setContentView:bg];
        g_toolbar = p;
        update_toolbar_selection_style();
        [g_toolbar orderFrontRegardless];

        ensure_hotkey_handler();
        if (!g_tb_enter_ref) {
            EventHotKeyID entId = { four_char_sig("PSHT"), 2 };
            RegisterEventHotKey(36, 0, entId, GetApplicationEventTarget(), 0, &g_tb_enter_ref);
        }
        if (!g_tb_esc_ref) {
            EventHotKeyID escId = { four_char_sig("PSHT"), 3 };
            RegisterEventHotKey(53, 0, escId, GetApplicationEventTarget(), 0, &g_tb_esc_ref);
        }
        // An open toolbar takes Enter and Esc from every app, so it must not stay open:
        // a click elsewhere or 15 seconds without a choice closes it.
        if (!g_tb_click_monitor) {
            g_tb_click_monitor = [NSEvent addGlobalMonitorForEventsMatchingMask:
                (NSEventMaskLeftMouseDown | NSEventMaskRightMouseDown)
                handler:^(NSEvent *ev) { (void)ev; close_toolbar_internal(); }];
        }
        NSUInteger opened = ++g_tb_opened;
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
            if (opened == g_tb_opened) close_toolbar_internal();
        });
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

void pandashot_mac_hide_toolbar(void) {
    dispatch_block_t work = ^{ close_toolbar_internal(); };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

// =========================================================================
// Preview Panel (Open, Rename, Copy file URL, Delete to Trash, 6s hover pause)
// =========================================================================
@interface PandaShotPreviewPanel : NSPanel
@end
@implementation PandaShotPreviewPanel
- (BOOL)canBecomeKeyWindow { return g_preview_renaming; }
- (BOOL)canBecomeMainWindow { return NO; }
@end

@interface PandaShotPreviewView : NSView
@property (nonatomic, strong) NSTrackingArea *trackArea;
@end
@implementation PandaShotPreviewView
- (void)updateTrackingAreas {
    [super updateTrackingAreas];
    if (self.trackArea) {
        [self removeTrackingArea:self.trackArea];
    }
    self.trackArea = [[NSTrackingArea alloc]
        initWithRect:self.bounds
        options:(NSTrackingMouseEnteredAndExited | NSTrackingActiveAlways | NSTrackingInVisibleRect)
        owner:self
        userInfo:nil];
    [self addTrackingArea:self.trackArea];
}
- (void)mouseEntered:(NSEvent *)event {
    (void)event;
    if (g_preview_hover_cb) g_preview_hover_cb(1);
}
- (void)mouseExited:(NSEvent *)event {
    (void)event;
    if (g_preview_hover_cb) g_preview_hover_cb(0);
}
@end

// File types offered in Save As. The first extension is the one we write.
static NSArray<NSArray *> *save_formats(void) {
    return @[
        @[@"pdf", @"PDF (searchable)", UTTypePDF, @[@"pdf"]],
        @[@"png", @"PNG", UTTypePNG, @[@"png"]],
        @[@"jpeg", @"JPEG", UTTypeJPEG, @[@"jpeg", @"jpg"]],
        @[@"tiff", @"TIFF", UTTypeTIFF, @[@"tiff", @"tif"]],
    ];
}

// Sets the dialog to one file type and gives the name its extension. Only a known
// extension is replaced: Shot names contain dots ("Title 2026-12-26 19.49").
static void apply_save_format(NSSavePanel *panel, NSUInteger index) {
    NSString *name = panel.nameFieldStringValue ?: @"";
    for (NSArray *f in save_formats()) {
        if ([f[3] containsObject:name.pathExtension.lowercaseString]) {
            name = [name stringByDeletingPathExtension];
            break;
        }
    }
    NSArray *chosen = save_formats()[index];
    panel.allowedContentTypes = @[chosen[2]];
    panel.nameFieldStringValue = [name stringByAppendingPathExtension:[chosen[3] firstObject]];
}

@interface PandaShotPreviewTarget : NSObject <NSTextFieldDelegate>
- (void)pickSaveFormat:(NSPopUpButton *)sender;
- (void)doOpen:(id)sender;
- (void)doSave:(id)sender;
- (void)doSaveAs:(id)sender;
- (void)doRename:(id)sender;
- (void)doCopy:(id)sender;
- (void)doDelete:(id)sender;
- (void)doClose:(id)sender;
@end
static PandaShotPreviewTarget *g_preview_target = nil;
void pandashot_mac_set_preview_note(const char *text, int is_warning);

@implementation PandaShotPreviewTarget
- (void)pickSaveFormat:(NSPopUpButton *)sender {
    if (g_save_panel) apply_save_format(g_save_panel, (NSUInteger)sender.indexOfSelectedItem);
}
- (void)doOpen:(id)sender {
    (void)sender;
    if (g_preview_pdf_path) {
        [[NSWorkspace sharedWorkspace] openURL:[NSURL fileURLWithPath:g_preview_pdf_path]];
    }
    if (g_preview_action_cb) g_preview_action_cb("open");
}
- (void)doSave:(id)sender {
    (void)sender;
    if (g_save_panel || !g_preview) return;
    if (g_preview_renaming) [g_preview makeFirstResponder:nil];
    if (g_preview_action_cb) g_preview_action_cb("save");
}
- (void)doSaveAs:(id)sender {
    (void)sender;
    if (g_save_panel || !g_preview) return;
    // Finish a rename in progress first, so its new name is used.
    if (g_preview_renaming) [g_preview makeFirstResponder:nil];
    if (g_preview_pdf_path.length == 0) return;
    NSString *src = [g_preview_pdf_path copy];
    NSRunningApplication *prior = [[NSWorkspace sharedWorkspace] frontmostApplication];
    NSSavePanel *panel = [NSSavePanel savePanel];
    panel.title = @"Save As";
    panel.message = @"PDF moves the file. An image format saves a copy and keeps the PDF.";
    panel.nameFieldStringValue = [src lastPathComponent];
    panel.extensionHidden = NO;
    NSPopUpButton *popup = [[NSPopUpButton alloc] initWithFrame:NSMakeRect(70, 8, 190, 26) pullsDown:NO];
    NSUInteger selected = 0;
    for (NSArray *f in save_formats()) {
        if ([f[0] isEqualToString:g_save_format]) selected = (NSUInteger)popup.numberOfItems;
        [popup addItemWithTitle:f[1]];
    }
    [popup selectItemAtIndex:(NSInteger)selected];
    popup.target = self;
    popup.action = @selector(pickSaveFormat:);
    NSTextField *label = [NSTextField labelWithString:@"Format:"];
    label.frame = NSMakeRect(12, 12, 56, 18);
    NSView *accessory = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, 272, 42)];
    [accessory addSubview:label];
    [accessory addSubview:popup];
    panel.accessoryView = accessory;
    apply_save_format(panel, selected);
    panel.canCreateDirectories = YES;
    raise_dialog(panel);
    g_save_panel = panel;
    if (g_preview_action_cb) g_preview_action_cb("save_as_start");
    [NSApp activateIgnoringOtherApps:YES];
    [panel beginWithCompletionHandler:^(NSModalResponse res) {
        NSString *dest = (res == NSModalResponseOK) ? panel.URL.path : nil;
        g_save_panel = nil;
        [prior activateWithOptions:0];
        if (g_preview_action_cb) g_preview_action_cb("save_as_end");
        if (dest && g_preview_save_as_cb) {
            g_preview_save_as_cb([src fileSystemRepresentation], [dest fileSystemRepresentation]);
        }
    }];
}
- (void)doRename:(id)sender {
    (void)sender;
    if (!g_preview || !g_preview_name_field) return;
    g_preview_renaming = YES;
    [g_preview_name_field setEditable:YES];
    [g_preview_name_field setSelectable:YES];
    [g_preview makeKeyWindow];
    [g_preview makeFirstResponder:g_preview_name_field];
    if (g_preview_action_cb) g_preview_action_cb("rename_start");
}
- (void)controlTextDidEndEditing:(NSNotification *)obj {
    (void)obj;
    if (!g_preview_renaming) return;
    g_preview_renaming = NO;
    [g_preview_name_field setEditable:NO];
    [g_preview resignKeyWindow];
    NSString *val = [g_preview_name_field stringValue] ?: @"";
    if (g_preview_rename_cb) g_preview_rename_cb([val UTF8String]);
}
- (void)doCopy:(id)sender {
    (void)sender;
    if (!g_preview_pdf_path) return;
    NSURL *url = [NSURL fileURLWithPath:g_preview_pdf_path];
    NSPasteboard *pb = [NSPasteboard generalPasteboard];
    [pb clearContents];
    [pb writeObjects:@[url]];
    if (g_preview_action_cb) g_preview_action_cb("copy");
}
- (void)doDelete:(id)sender {
    (void)sender;
    if (g_preview_pdf_path) {
        NSURL *url = [NSURL fileURLWithPath:g_preview_pdf_path];
        NSURL *trashed = nil;
        NSError *err = nil;
        if (![[NSFileManager defaultManager] trashItemAtURL:url resultingItemURL:&trashed error:&err]) {
            // Keep the preview: closing it would look as if the PDF was deleted.
            NSString *why = [NSString stringWithFormat:@"Not deleted: %@", err.localizedDescription ?: @"unknown error"];
            pandashot_mac_set_preview_note(why.UTF8String, 1);
            return;
        }
    }
    if (g_preview) [g_preview orderOut:nil];
    if (g_preview_action_cb) g_preview_action_cb("delete");
}
- (void)doClose:(id)sender {
    (void)sender;
    g_preview_renaming = NO;
    if (g_preview) [g_preview orderOut:nil];
    if (g_preview_action_cb) g_preview_action_cb("close");
}
@end

int pandashot_mac_copy_pdf_file(const char *path) {
    if (!path) return 0;
    __block int ok = 0;
    dispatch_block_t work = ^{
        NSString *p = [NSString stringWithUTF8String:path];
        NSURL *url = [NSURL fileURLWithPath:p];
        NSPasteboard *pb = [NSPasteboard generalPasteboard];
        [pb clearContents];
        ok = [pb writeObjects:@[url]] ? 1 : 0;
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
    return ok;
}

char *pandashot_mac_trash_file(const char *path) {
    if (!path) return NULL;
    NSString *p = [NSString stringWithUTF8String:path];
    NSURL *url = [NSURL fileURLWithPath:p];
    NSURL *resulting = nil;
    NSError *err = nil;
    BOOL ok = [[NSFileManager defaultManager] trashItemAtURL:url resultingItemURL:&resulting error:&err];
    if (!ok || !resulting) return NULL;
    const char *utf8 = [resulting.path UTF8String];
    return utf8 ? strdup(utf8) : NULL;
}

void pandashot_mac_show_preview(
    const char *pdf_path,
    const char *warning_text,
    double x,
    double y,
    StrCallback rename_cb,
    StrCallback action_cb,
    BoolCallback hover_cb,
    SavedAsCallback save_as_cb
) {
    dispatch_block_t work = ^{
        g_preview_rename_cb = rename_cb;
        g_preview_action_cb = action_cb;
        g_preview_hover_cb = hover_cb;
        g_preview_save_as_cb = save_as_cb;
        g_preview_renaming = NO;
        g_preview_pdf_path = pdf_path ? [NSString stringWithUTF8String:pdf_path] : @"";

        NSRect frame = NSMakeRect(x, y, 456, 210);
        discard_panel(&g_preview);
        g_preview_target = [[PandaShotPreviewTarget alloc] init];
        PandaShotPreviewPanel *p = [[PandaShotPreviewPanel alloc]
            initWithContentRect:frame
            styleMask:(NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel)
            backing:NSBackingStoreBuffered
            defer:NO];
        [p setFloatingPanel:YES];
        [p setHidesOnDeactivate:NO];
        [p setOpaque:NO];
        [p setHasShadow:YES];
        [p setBackgroundColor:[NSColor clearColor]];
        [p setLevel:(NSWindowLevel)CGWindowLevelForKey(kCGStatusWindowLevelKey)];
        [p setCollectionBehavior:
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorStationary
            | NSWindowCollectionBehaviorIgnoresCycle];

        PandaShotPreviewView *bg = [[PandaShotPreviewView alloc] initWithFrame:NSMakeRect(0, 0, 456, 210)];
        [bg setWantsLayer:YES];
        bg.layer.backgroundColor = [NSColor colorWithCalibratedRed:0.12 green:0.14 blue:0.18 alpha:0.96].CGColor;
        bg.layer.cornerRadius = 12;
        bg.layer.borderWidth = 1;
        bg.layer.borderColor = [NSColor colorWithCalibratedWhite:1.0 alpha:0.25].CGColor;

        NSImageView *thumb = [[NSImageView alloc] initWithFrame:NSMakeRect(12, 86, 432, 112)];
        thumb.imageScaling = NSImageScaleProportionallyUpOrDown;
        [bg addSubview:thumb];
        g_preview_thumb = thumb;

        NSTextField *nameField = [[NSTextField alloc] initWithFrame:NSMakeRect(12, 56, 432, 24)];
        nameField.editable = NO;
        nameField.selectable = NO;
        nameField.bordered = YES;
        nameField.textColor = [NSColor whiteColor];
        nameField.backgroundColor = [NSColor colorWithCalibratedWhite:0.18 alpha:1.0];
        nameField.delegate = g_preview_target;
        nameField.lineBreakMode = NSLineBreakByTruncatingMiddle;
        [bg addSubview:nameField];
        g_preview_name_field = nameField;

        NSTextField *warnLabel = [[NSTextField alloc] initWithFrame:NSMakeRect(12, 38, 432, 16)];
        warnLabel.editable = NO;
        warnLabel.bordered = NO;
        warnLabel.drawsBackground = NO;
        warnLabel.textColor = [NSColor systemYellowColor];
        warnLabel.font = [NSFont systemFontOfSize:10];
        warnLabel.lineBreakMode = NSLineBreakByTruncatingTail;
        [bg addSubview:warnLabel];
        g_preview_warn_label = warnLabel;

        NSArray<NSString *> *titles = @[@"Open", @"Save", @"Save As…", @"Rename", @"Copy", @"Delete"];
        SEL sels[6] = { @selector(doOpen:), @selector(doSave:), @selector(doSaveAs:), @selector(doRename:), @selector(doCopy:), @selector(doDelete:) };
        const CGFloat widths[6] = { 62, 60, 88, 74, 62, 70 };
        CGFloat btnX = 12;
        for (int i = 0; i < 6; i++) {
            NSButton *btn = [[NSButton alloc] initWithFrame:NSMakeRect(btnX, 8, widths[i], 26)];
            btnX += widths[i] + 3;
            [btn setTitle:titles[i]];
            btn.bezelStyle = NSBezelStyleRounded;
            btn.target = g_preview_target;
            btn.action = sels[i];
            [bg addSubview:btn];
        }

        [p setContentView:bg];
        g_preview = p;

        if (g_preview_pdf_path.length > 0) {
            [g_preview_name_field setStringValue:[g_preview_pdf_path lastPathComponent]];
            PDFDocument *doc = [[PDFDocument alloc] initWithURL:[NSURL fileURLWithPath:g_preview_pdf_path]];
            if (doc && doc.pageCount > 0) {
                PDFPage *page = [doc pageAtIndex:0];
                g_preview_thumb.image = [page thumbnailOfSize:NSMakeSize(432, 112) forBox:kPDFDisplayBoxMediaBox];
            }
        }
        NSString *warn = warning_text ? [NSString stringWithUTF8String:warning_text] : @"";
        g_preview_warn_label.textColor = [NSColor systemYellowColor];
        [g_preview_warn_label setStringValue:warn];
        [g_preview orderFrontRegardless];
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

void pandashot_mac_hide_preview(void) {
    dispatch_block_t work = ^{
        g_preview_renaming = NO;
        if (g_preview) [g_preview orderOut:nil];
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

void pandashot_mac_set_save_format(const char *format) {
    NSString *f = format ? [NSString stringWithUTF8String:format] : @"pdf";
    dispatch_block_t work = ^{ g_save_format = f ?: @"pdf"; };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

// Small line above the preview buttons: a warning, or where Save will put the PDF.
void pandashot_mac_set_preview_note(const char *text, int is_warning) {
    NSString *note = text ? [NSString stringWithUTF8String:text] : @"";
    dispatch_block_t work = ^{
        g_preview_warn_label.textColor = is_warning ? [NSColor systemYellowColor]
                                                    : [NSColor colorWithCalibratedWhite:0.75 alpha:1.0];
        [g_preview_warn_label setStringValue:note ?: @""];
        g_preview_warn_label.toolTip = note;
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

void pandashot_mac_update_preview_path(const char *pdf_path) {
    dispatch_block_t work = ^{
        g_preview_pdf_path = pdf_path ? [NSString stringWithUTF8String:pdf_path] : @"";
        if (g_preview_name_field) {
            [g_preview_name_field setStringValue:[g_preview_pdf_path lastPathComponent]];
        }
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
}

// =========================================================================
// Native folder picker + panel state inspection for tests
// =========================================================================
char *pandashot_mac_choose_folder(void) {
    __block char *out = NULL;
    dispatch_block_t work = ^{
        NSOpenPanel *panel = [NSOpenPanel openPanel];
        [panel setCanChooseFiles:NO];
        [panel setCanChooseDirectories:YES];
        [panel setCanCreateDirectories:YES];
        [panel setAllowsMultipleSelection:NO];
        if ([panel runModal] == NSModalResponseOK && panel.URL) {
            const char *p = [panel.URL.path UTF8String];
            if (p) out = strdup(p);
        }
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
    return out;
}

char *pandashot_mac_ui_state_json(void) {
    __block char *out = NULL;
    dispatch_block_t work = ^{
        NSMutableArray *panelIds = [NSMutableArray array];
        if (g_shot_button && g_shot_button.isVisible && g_shot_button.windowNumber > 0) {
            [panelIds addObject:@(g_shot_button.windowNumber)];
        }
        if (g_toolbar && g_toolbar.isVisible && g_toolbar.windowNumber > 0) {
            [panelIds addObject:@(g_toolbar.windowNumber)];
        }
        if (g_preview && g_preview.isVisible && g_preview.windowNumber > 0) {
            [panelIds addObject:@(g_preview.windowNumber)];
        }
        NSMutableArray *tbButtons = [NSMutableArray array];
        if (g_toolbar && g_toolbar.contentView) {
            for (NSView *sub in g_toolbar.contentView.subviews) {
                if ([sub isKindOfClass:[NSButton class]]) {
                    [tbButtons addObject:((NSButton *)sub).title ?: @""];
                }
            }
        }
        NSMutableArray *pvButtons = [NSMutableArray array];
        for (NSView *sub in g_preview.contentView.subviews) {
            if ([sub isKindOfClass:[NSButton class]]) [pvButtons addObject:((NSButton *)sub).title ?: @""];
        }
        NSRect bf = g_shot_button ? g_shot_button.frame : NSZeroRect;
        NSDictionary *dict = @{
            @"panel_ids": panelIds,
            @"shot_button_visible": (g_shot_button && g_shot_button.isVisible) ? @YES : @NO,
            @"shot_button_window_id": g_shot_button ? @(g_shot_button.windowNumber) : @(0),
            @"shot_button_frame": @[ @(bf.origin.x), @(bf.origin.y), @(bf.size.width), @(bf.size.height) ],
            @"toolbar_visible": (g_toolbar && g_toolbar.isVisible) ? @YES : @NO,
            @"toolbar_window_id": g_toolbar ? @(g_toolbar.windowNumber) : @(0),
            @"toolbar_buttons": tbButtons,
            @"toolbar_selected": g_tb_selected ?: @"screen",
            @"preview_visible": (g_preview && g_preview.isVisible) ? @YES : @NO,
            @"preview_window_id": g_preview ? @(g_preview.windowNumber) : @(0),
            @"preview_pdf_path": g_preview_pdf_path ?: @"",
            @"preview_buttons": pvButtons,
            @"preview_note": g_preview_warn_label.stringValue ?: @"",
            @"save_panel_visible": (g_save_panel && g_save_panel.isVisible) ? @YES : @NO,
            @"save_panel_name": g_save_panel ? (g_save_panel.nameFieldStringValue ?: @"") : @"",
            @"turn_off_dialog_visible": (g_turn_off_alert && g_turn_off_alert.window.isVisible) ? @YES : @NO,
            @"error_dialog_text": g_error_alert ? g_error_alert.informativeText : @"",
            @"preview_renaming": g_preview_renaming ? @YES : @NO,
            @"app_is_active": [NSApp isActive] ? @YES : @NO,
        };
        NSData *data = [NSJSONSerialization dataWithJSONObject:dict options:0 error:nil];
        if (data) {
            NSString *s = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
            out = strdup([s UTF8String]);
        } else {
            out = strdup("{}");
        }
    };
    if ([NSThread isMainThread]) work();
    else dispatch_sync(dispatch_get_main_queue(), work);
    return out;
}

// Test control only: drives the real views the way a pointer would.
void pandashot_mac_test_ui(const char *what) {
    if (!what) return;
    NSString *cmd = [NSString stringWithUTF8String:what];
    // performBlock, not dispatch: a modal alert must not block the main dispatch queue.
    CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{
        if ([cmd isEqualToString:@"right_click_button"] && g_shot_button) {
            NSEvent *ev = [NSEvent mouseEventWithType:NSEventTypeRightMouseUp
                location:NSMakePoint(26, 26) modifierFlags:0
                timestamp:[[NSProcessInfo processInfo] systemUptime]
                windowNumber:g_shot_button.windowNumber context:nil
                eventNumber:0 clickCount:1 pressure:0];
            [g_shot_button.contentView rightMouseUp:ev];
        } else if ([cmd isEqualToString:@"turn_off_confirm"]) {
            [g_turn_off_alert.buttons[0] performClick:nil];
        } else if ([cmd isEqualToString:@"turn_off_cancel"]) {
            [g_turn_off_alert.buttons[1] performClick:nil];
        } else if ([cmd isEqualToString:@"save_click"]) {
            for (NSView *sub in g_preview.contentView.subviews) {
                if ([sub isKindOfClass:[NSButton class]] && ((NSButton *)sub).action == @selector(doSave:)) {
                    [(NSButton *)sub performClick:nil];
                }
            }
        } else if ([cmd isEqualToString:@"save_as_click"]) {
            for (NSView *sub in g_preview.contentView.subviews) {
                if ([sub isKindOfClass:[NSButton class]] && ((NSButton *)sub).action == @selector(doSaveAs:)) {
                    [(NSButton *)sub performClick:nil];
                }
            }
        } else if ([cmd hasPrefix:@"save_as_format:"] && g_save_panel) {
            for (NSView *sub in g_save_panel.accessoryView.subviews) {
                if ([sub isKindOfClass:[NSPopUpButton class]]) {
                    [(NSPopUpButton *)sub selectItemAtIndex:[[cmd substringFromIndex:15] integerValue]];
                    [g_preview_target pickSaveFormat:(NSPopUpButton *)sub];
                }
            }
        } else if ([cmd isEqualToString:@"delete_click"]) {
            [g_preview_target doDelete:nil];
        } else if ([cmd isEqualToString:@"error_close"]) {
            [g_error_alert.buttons.lastObject performClick:nil];
        } else if ([cmd isEqualToString:@"save_as_cancel"]) {
            [g_save_panel cancel:nil];
        }
    });
    CFRunLoopWakeUp(CFRunLoopGetMain());
}
