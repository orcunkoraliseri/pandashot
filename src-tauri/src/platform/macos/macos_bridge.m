#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>
#include <stdlib.h>
#include <string.h>

static char *dup_cstr(NSString *s) {
    if (!s) return NULL;
    const char *utf8 = [s UTF8String];
    if (!utf8) return NULL;
    return strdup(utf8);
}

void pandashot_mac_free_str(char *p) {
    if (p) free(p);
}

// Returns JSON array of monitors in Quartz top-left global point coordinates.
char *pandashot_mac_list_monitors_json(void) {
    @autoreleasepool {
        uint32_t count = 0;
        if (CGGetOnlineDisplayList(0, NULL, &count) != kCGErrorSuccess || count == 0) {
            return strdup("[]");
        }
        CGDirectDisplayID *ids = calloc(count, sizeof(CGDirectDisplayID));
        if (!ids) return strdup("[]");
        if (CGGetOnlineDisplayList(count, ids, &count) != kCGErrorSuccess) {
            free(ids);
            return strdup("[]");
        }

        CGDirectDisplayID mainId = CGMainDisplayID();
        NSMutableArray *arr = [NSMutableArray arrayWithCapacity:count];
        for (uint32_t i = 0; i < count; i++) {
            CGDirectDisplayID did = ids[i];
            CGRect bounds = CGDisplayBounds(did);
            CGDisplayModeRef mode = CGDisplayCopyDisplayMode(did);
            double pxW = mode ? (double)CGDisplayModeGetPixelWidth(mode) : bounds.size.width;
            double scale = (bounds.size.width > 0.0) ? (pxW / bounds.size.width) : 1.0;
            if (mode) CGDisplayModeRelease(mode);
            [arr addObject:@{
                @"id": @(did),
                @"origin_x": @(bounds.origin.x),
                @"origin_y": @(bounds.origin.y),
                @"width_pt": @(bounds.size.width),
                @"height_pt": @(bounds.size.height),
                @"scale": @(scale),
                @"is_main": (did == mainId) ? @YES : @NO,
            }];
        }
        free(ids);
        NSData *data = [NSJSONSerialization dataWithJSONObject:arr options:0 error:nil];
        if (!data) return strdup("[]");
        NSString *json = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        return dup_cstr(json);
    }
}

// Returns pointer coordinates in Quartz top-left global point space.
int pandashot_mac_pointer_location(double *out_x, double *out_y) {
    @autoreleasepool {
        CGEventRef ev = CGEventCreate(NULL);
        if (!ev) return 0;
        CGPoint pt = CGEventGetLocation(ev);
        CFRelease(ev);
        if (out_x) *out_x = pt.x;
        if (out_y) *out_y = pt.y;
        return 1;
    }
}

// Returns the title of the frontmost normal window intersecting the monitor rect
// that is not owned by exclude_bundle_id. Returns NULL if none has a non-empty title.
char *pandashot_mac_frontmost_window_title(
    double mon_x,
    double mon_y,
    double mon_w,
    double mon_h,
    const char *exclude_bundle_id
) {
    @autoreleasepool {
        NSString *excl = exclude_bundle_id
            ? [NSString stringWithUTF8String:exclude_bundle_id]
            : @"";
        CGRect monRect = CGRectMake(mon_x, mon_y, mon_w, mon_h);
        CFArrayRef list = CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements,
            kCGNullWindowID
        );
        if (!list) return NULL;
        NSArray *windows = (__bridge_transfer NSArray *)list;
        for (NSDictionary *win in windows) {
            NSNumber *layerNum = win[(id)kCGWindowLayer];
            if (!layerNum || [layerNum intValue] != 0) continue;

            NSNumber *pidNum = win[(id)kCGWindowOwnerPID];
            if (!pidNum) continue;
            NSRunningApplication *app =
                [NSRunningApplication runningApplicationWithProcessIdentifier:[pidNum intValue]];
            if (excl.length > 0 && [app.bundleIdentifier isEqualToString:excl]) {
                continue;
            }
            if ([app.bundleIdentifier isEqualToString:@"com.apple.controlcenter"]
                || [app.bundleIdentifier isEqualToString:@"com.apple.WindowManager"]) {
                continue;
            }

            NSDictionary *boundsDict = win[(id)kCGWindowBounds];
            CGRect wRect = CGRectZero;
            if (boundsDict) {
                CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)boundsDict, &wRect);
            }
            if (!CGRectIntersectsRect(monRect, wRect) || wRect.size.width < 20 || wRect.size.height < 20) {
                continue;
            }

            NSString *title = win[(id)kCGWindowName];
            if (title) {
                NSString *trimmed = [title stringByTrimmingCharactersInSet:
                    [NSCharacterSet whitespaceAndNewlineCharacterSet]];
                if (trimmed.length > 0) {
                    return dup_cstr(trimmed);
                }
            }
            // Fallback to owning app localized name if window title is hidden/empty.
            NSString *ownerName = win[(id)kCGWindowOwnerName];
            if (ownerName) {
                NSString *trimmed = [ownerName stringByTrimmingCharactersInSet:
                    [NSCharacterSet whitespaceAndNewlineCharacterSet]];
                if (trimmed.length > 0) {
                    return dup_cstr(trimmed);
                }
            }
        }
        return NULL;
    }
}

// Displays a bright-magenta nonactivating raised panel for T04 visible-window exclusion test.
static NSPanel *g_test_panel = nil;

uint32_t pandashot_mac_show_test_panel(double mon_x, double mon_y, double mon_w, double mon_h) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyAccessory];

        // Convert Quartz top-left rect to AppKit bottom-left using primary display height.
        CGDirectDisplayID mainId = CGMainDisplayID();
        double primaryH = CGDisplayBounds(mainId).size.height;
        double w = 240.0;
        double h = 140.0;
        double cx = mon_x + (mon_w - w) / 2.0;
        double cyQuartz = mon_y + (mon_h - h) / 2.0;
        double cyAppKit = primaryH - (cyQuartz + h);
        NSRect frame = NSMakeRect(round(cx), round(cyAppKit), w, h);

        if (g_test_panel) {
            [g_test_panel orderOut:nil];
            g_test_panel = nil;
        }
        NSPanel *p = [[NSPanel alloc]
            initWithContentRect:frame
            styleMask:(NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel)
            backing:NSBackingStoreBuffered
            defer:NO];
        [p setFloatingPanel:YES];
        [p setHidesOnDeactivate:NO];
        [p setOpaque:YES];
        [p setHasShadow:NO];
        [p setLevel:(NSWindowLevel)(CGWindowLevelForKey(kCGMainMenuWindowLevelKey) + 150)];
        [p setCollectionBehavior:
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorStationary];

        NSView *view = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, w, h)];
        [view setWantsLayer:YES];
        CGColorSpaceRef dispCs = CGDisplayCopyColorSpace(mainId);
        CGFloat comps[4] = { 235.0 / 255.0, 50.0 / 255.0, 245.0 / 255.0, 1.0 };
        CGColorRef col = CGColorCreate(dispCs, comps);
        view.layer.backgroundColor = col;
        CGColorRelease(col);
        CGColorSpaceRelease(dispCs);
        [p setContentView:view];
        [p orderFrontRegardless];
        [p display];

        // Pump run loop briefly so WindowServer registers the window before returning.
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.25]];
        g_test_panel = p;
        return (uint32_t)[p windowNumber];
    }
}

void pandashot_mac_pump_events(double seconds) {
    @autoreleasepool {
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:seconds]];
    }
}

void pandashot_mac_hide_test_panel(void) {
    @autoreleasepool {
        if (g_test_panel) {
            [g_test_panel orderOut:nil];
            g_test_panel = nil;
        }
    }
}

// =========================================================================
// Area Shot dimming overlay panel (nonactivating, full-screen-auxiliary)
// =========================================================================
typedef void (*AreaSelectionCallback)(int selected, double x, double y, double w, double h);

static NSPanel *g_area_overlay = nil;
static AreaSelectionCallback g_area_cb = NULL;

@interface PandaShotAreaView : NSView
@property (nonatomic) BOOL dragging;
@property (nonatomic) NSPoint startPt;
@property (nonatomic) NSPoint curPt;
@end

@implementation PandaShotAreaView
- (BOOL)acceptsFirstMouse:(NSEvent *)event { return YES; }
- (BOOL)acceptsFirstResponder { return YES; }

- (void)drawRect:(NSRect)dirtyRect {
    [[NSColor colorWithCalibratedWhite:0.0 alpha:0.35] setFill];
    NSRectFill(self.bounds);
    if (self.dragging) {
        CGFloat x0 = fmin(self.startPt.x, self.curPt.x);
        CGFloat y0 = fmin(self.startPt.y, self.curPt.y);
        CGFloat w = fabs(self.curPt.x - self.startPt.x);
        CGFloat h = fabs(self.curPt.y - self.startPt.y);
        NSRect sel = NSMakeRect(x0, y0, w, h);
        [[NSColor clearColor] setFill];
        NSRectFillUsingOperation(sel, NSCompositingOperationCopy);
        [[NSColor whiteColor] setStroke];
        NSBezierPath *bp = [NSBezierPath bezierPathWithRect:NSInsetRect(sel, 0.5, 0.5)];
        [bp setLineWidth:1.5];
        [bp stroke];
    }
}

- (void)finishWithSelected:(BOOL)sel rect:(NSRect)appkitRect {
    AreaSelectionCallback cb = g_area_cb;
    g_area_cb = NULL;
    NSPanel *ov = g_area_overlay;
    g_area_overlay = nil;
    if (ov) {
        [ov orderOut:nil];
        [ov close];
    }
    [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.12]];
    if (cb) {
        if (sel) {
            CGFloat fh = self.bounds.size.height;
            double topY = fh - (appkitRect.origin.y + appkitRect.size.height);
            cb(1, appkitRect.origin.x, topY, appkitRect.size.width, appkitRect.size.height);
        } else {
            cb(0, 0, 0, 0, 0);
        }
    }
}

- (void)mouseDown:(NSEvent *)event {
    self.dragging = YES;
    NSPoint p = [self convertPoint:event.locationInWindow fromView:nil];
    self.startPt = p;
    self.curPt = p;
    [self setNeedsDisplay:YES];
}

- (void)mouseDragged:(NSEvent *)event {
    if (!self.dragging) return;
    NSPoint p = [self convertPoint:event.locationInWindow fromView:nil];
    p.x = fmax(0.0, fmin(self.bounds.size.width, p.x));
    p.y = fmax(0.0, fmin(self.bounds.size.height, p.y));
    self.curPt = p;
    [self setNeedsDisplay:YES];
}

- (void)mouseUp:(NSEvent *)event {
    if (!self.dragging) return;
    self.dragging = NO;
    NSPoint p = [self convertPoint:event.locationInWindow fromView:nil];
    p.x = fmax(0.0, fmin(self.bounds.size.width, p.x));
    p.y = fmax(0.0, fmin(self.bounds.size.height, p.y));
    CGFloat x0 = fmin(self.startPt.x, p.x);
    CGFloat y0 = fmin(self.startPt.y, p.y);
    CGFloat w = fabs(p.x - self.startPt.x);
    CGFloat h = fabs(p.y - self.startPt.y);
    if (w < 1.0 || h < 1.0) {
        [self finishWithSelected:NO rect:NSZeroRect];
    } else {
        [self finishWithSelected:YES rect:NSMakeRect(x0, y0, w, h)];
    }
}

- (void)keyDown:(NSEvent *)event {
    if (event.keyCode == 53) { // Esc
        [self finishWithSelected:NO rect:NSZeroRect];
    }
}

- (void)cancelOperation:(id)sender {
    [self finishWithSelected:NO rect:NSZeroRect];
}
@end

@interface PandaShotOverlayPanel : NSPanel
@end
@implementation PandaShotOverlayPanel
- (BOOL)canBecomeKeyWindow { return YES; }
- (BOOL)canBecomeMainWindow { return NO; }
@end

void pandashot_mac_show_area_overlay(
    double mon_x,
    double mon_y,
    double mon_w,
    double mon_h,
    AreaSelectionCallback callback
) {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (g_area_overlay) {
            [g_area_overlay orderOut:nil];
            g_area_overlay = nil;
        }
        g_area_cb = callback;
        double primaryH = CGDisplayBounds(CGMainDisplayID()).size.height;
        double appkitY = primaryH - (mon_y + mon_h);
        NSRect frame = NSMakeRect(mon_x, appkitY, mon_w, mon_h);
        PandaShotOverlayPanel *panel = [[PandaShotOverlayPanel alloc]
            initWithContentRect:frame
            styleMask:(NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel)
            backing:NSBackingStoreBuffered
            defer:NO];
        [panel setFloatingPanel:YES];
        [panel setHidesOnDeactivate:NO];
        [panel setOpaque:NO];
        [panel setBackgroundColor:[NSColor clearColor]];
        [panel setHasShadow:NO];
        [panel setLevel:(NSWindowLevel)(CGWindowLevelForKey(kCGStatusWindowLevelKey) + 20)];
        [panel setCollectionBehavior:
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorStationary];
        PandaShotAreaView *view = [[PandaShotAreaView alloc] initWithFrame:NSMakeRect(0, 0, mon_w, mon_h)];
        [panel setContentView:view];
        [panel makeFirstResponder:view];
        [panel orderFrontRegardless];
        [panel makeKeyWindow];
        g_area_overlay = panel;
    });
}

