// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// CouchPilot.app: runs the service as its child, shows the phone's page in a window of its own from the menu bar or
// when double-clicked, sends what is in front to the TV, and plays a video dropped on it. An app, because macOS
// gives permission to use the local network to apps and not to bare programs; with a program of its own, because
// macOS tells apps apart by an ID the linker writes, which every app made with osacompile shares. Its Resources/run,
// written by install.sh, starts `tv` with the right settings.
#import <Cocoa/Cocoa.h>
#import <Carbon/Carbon.h>
#import <QuartzCore/QuartzCore.h>
#import <WebKit/WebKit.h>
#import "browser.m"
#import <dlfcn.h>
#import <spawn.h>
#import <sys/wait.h>
extern char **environ;
static pid_t service;
static NSString *run(void) { return [NSBundle.mainBundle pathForResource:@"run" ofType:nil]; }
static void stop(int s) {
    if (service)
        kill(service, s);
    else
        _exit(0);
}

// Runs tv with these words. Returns what it printed, or nil and its complaint.
static NSString *tv(NSArray<NSString *> *words, NSString **complaint) {
    NSTask *t = [NSTask new];
    t.executableURL = [NSURL fileURLWithPath:@"/bin/sh"];
    t.arguments = [@[ run() ] arrayByAddingObjectsFromArray:words];
    NSPipe *out = [NSPipe pipe], *err = [NSPipe pipe];
    t.standardInput = NSFileHandle.fileHandleWithNullDevice;
    t.standardOutput = out;
    t.standardError = err;
    if (![t launchAndReturnError:nil])
        return nil;
    NSData *said = [out.fileHandleForReading readDataToEndOfFile],
           *moaned = [err.fileHandleForReading readDataToEndOfFile];
    [t waitUntilExit];
    if (complaint)
        *complaint = [[NSString alloc] initWithData:moaned encoding:NSUTF8StringEncoding];
    return t.terminationStatus ? nil : [[NSString alloc] initWithData:said encoding:NSUTF8StringEncoding];
}

// ---- the whole screen, over AirPlay: couchpilot --mirror <on|off|toggle|state> <TV's name> ----
// macOS gives no other program a way to start this, so the + in its Displays settings is pressed for the person.
// Then its own mistake is put right: having once shown a single window on a TV, macOS 27 goes on treating that TV as an
// "independent output" beside the same monitor. The TV connects and stays blank, whatever Displays says.
// The TV as a display of this Mac, or 0. Not from CGGetOnlineDisplayList: an independent output is missing from it.
static CGDirectDisplayID airplay(void) {
    for (CGDirectDisplayID d = 1; d < 400; d++)
        if (CGDisplayVendorNumber(d) == 0x6161706c && CGDisplayModelNumber(d) == 0x61697270)
            return d;
    return 0;
}
static BOOL mirrored(CGDirectDisplayID tv) {
    return tv && CGDisplayMirrorsDisplay(tv) != kCGNullDirectDisplay;
}
static BOOL showAll(CGDirectDisplayID tv) {
    CGDirectDisplayID mac = CGMainDisplayID();
    if (mac == tv || mirrored(tv))
        return YES; // the TV is the only screen, or it is done
    CGDisplayModeRef was = CGDisplayCopyDisplayMode(mac);
    CGDisplayConfigRef c;
    if (CGBeginDisplayConfiguration(&c))
        return NO;
    CGError (*independent)(CGDisplayConfigRef, CGDirectDisplayID, bool) =
        dlsym(dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight", RTLD_LAZY),
              "SLSConfigureDisplayIndependentOutput");
    if (independent)
        independent(c, tv, false);
    CGConfigureDisplayMirrorOfDisplay(c, tv, mac);
    // Or the monitor is brought down to the TV's size.
    if (was)
        CGConfigureDisplayWithDisplayMode(c, mac, was, NULL);
    BOOL ok = !CGCompleteDisplayConfiguration(c, kCGConfigureForSession);
    if (was)
        CGDisplayModeRelease(was);
    usleep(400000);
    return ok && mirrored(tv);
}
static id ax(AXUIElementRef e, CFStringRef name) {
    CFTypeRef v = NULL;
    return AXUIElementCopyAttributeValue(e, name, &v) ? nil : CFBridgingRelease(v);
}
static id seek(AXUIElementRef from, BOOL (^is)(AXUIElementRef)) { // nearest first
    NSMutableArray *todo = [NSMutableArray arrayWithObject:(__bridge id)from];
    for (NSUInteger i = 0; i < todo.count && i < 3000; i++) {
        AXUIElementRef e = (__bridge AXUIElementRef)todo[i];
        if (is(e))
            return todo[i];
        id kids = ax(e, kAXChildrenAttribute);
        if ([kids isKindOfClass:NSArray.class])
            [todo addObjectsFromArray:kids];
    }
    return nil;
}
static id waitFor(double seconds, id (^look)(void)) {
    for (double t = CFAbsoluteTimeGetCurrent() + seconds;;) {
        id x = look();
        if (x || CFAbsoluteTimeGetCurrent() > t)
            return x;
        usleep(150000);
    }
}
// Presses the TV's name under + in Displays: it connects, or lets go when it was connected. nil when it has, else
// what is wrong. That window is what holds the call until the TV has answered, so it is closed only then.
static NSString *pressTV(NSString *name, BOOL connect) {
    if (!AXIsProcessTrustedWithOptions((__bridge CFDictionaryRef)
                                           @{(__bridge id)kAXTrustedCheckOptionPrompt : @YES}))
        return [NSString
            stringWithFormat:@"To show your whole screen, allow CouchPilot in System Settings → Privacy & "
                             @"Security → %@, then try again.",
                             NSProcessInfo.processInfo.operatingSystemVersion.majorVersion >= 27
                                 ? @"Device Control and Data Access" // what macOS 27 calls it
                                 : @"Accessibility"];
    NSString *const settings = @"com.apple.systempreferences";
    BOOL wasOpen = [NSRunningApplication runningApplicationsWithBundleIdentifier:settings].count > 0;
    NSRunningApplication *before = NSWorkspace.sharedWorkspace.frontmostApplication;
    [NSWorkspace.sharedWorkspace
        openURL:[NSURL URLWithString:@"x-apple.systempreferences:com.apple.Displays-Settings.extension"]];
    NSRunningApplication *app = waitFor(8, ^id {
        return [NSRunningApplication runningApplicationsWithBundleIdentifier:settings].firstObject;
    });
    NSString *wrong = @"Couldn't open Displays in System Settings.";
    if (app) {
        AXUIElementRef root = AXUIElementCreateApplication(app.processIdentifier);
        AXUIElementSetMessagingTimeout(root, 2);
        id plus = waitFor(10, ^id {
            return seek(root,
                        ^BOOL(AXUIElementRef e) { return [ax(e, kAXIdentifierAttribute) isEqual:@"plus"]; });
        });
        id tv = nil;
        if (plus) {
            wrong = [NSString
                stringWithFormat:
                    @"%@ isn't offering AirPlay. Make sure it's on, with AirPlay turned on in its settings.",
                    name];
            AXUIElementPerformAction((__bridge AXUIElementRef)plus, kAXPressAction);
            tv = waitFor(9, ^id {
                return seek((__bridge AXUIElementRef)plus, ^BOOL(AXUIElementRef e) {
                    return [ax(e, kAXRoleAttribute) isEqual:(__bridge id)kAXMenuItemRole] &&
                           [ax(e, kAXTitleAttribute) isEqual:name];
                });
            });
            if (tv) {
                AXUIElementPerformAction((__bridge AXUIElementRef)tv, kAXPressAction);
                wrong = nil;
                if (connect && !waitFor(30, ^id { return airplay() ? @YES : nil; }))
                    wrong = [NSString
                        stringWithFormat:@"%@ didn't answer. If it shows a code, enter it on your Mac.",
                                         name];
            } else {
                id menu = seek((__bridge AXUIElementRef)plus, ^BOOL(AXUIElementRef e) {
                    return [ax(e, kAXRoleAttribute) isEqual:(__bridge id)kAXMenuRole];
                });
                if (menu)
                    AXUIElementPerformAction((__bridge AXUIElementRef)menu, kAXCancelAction);
            }
        }
        CFRelease(root);
        usleep(300000);
        if (!wasOpen)
            [app terminate];
        if (before && ![before isEqual:app])
            [before activateWithOptions:0];
    }
    return wrong;
}
static int mirror(NSString *want, NSString *name) {
    CGDirectDisplayID tv = airplay();
    BOOL on = mirrored(tv) || (tv && tv == CGMainDisplayID());
    NSString *wrong = nil;
    if ([want isEqual:@"state"]) {
        puts(on ? "on" : tv ? "blank" : "off");
        return 0;
    }
    if ([want isEqual:@"off"] || ([want isEqual:@"toggle"] && on)) {
        if (tv)
            wrong = pressTV(name, NO);
        if (!wrong && !waitFor(8, ^id { return airplay() ? nil : @YES; }))
            wrong = @"Your Mac didn't let go of the TV. Turn it off in System Settings → Displays.";
        if (!wrong)
            puts("Stopped showing your screen");
    } else {
        if (!tv) {
            wrong = pressTV(name, YES);
            if (!wrong) {
                usleep(700000);
                tv = airplay();
            }
        }
        if (!wrong && !waitFor(6, ^id { return showAll(tv) ? @YES : nil; }))
            wrong = @"The TV is connected, but macOS wouldn't show your screen on it.";
        if (!wrong)
            puts("Showing your screen on TV. Press again to stop");
    }
    if (wrong)
        fprintf(stderr, "%s\n", wrong.UTF8String);
    return wrong != nil;
}

// ---- the look: the colours of the phone's page ----
static NSColor *hex(unsigned v) {
    return [NSColor colorWithSRGBRed:(v >> 16 & 255) / 255.
                               green:(v >> 8 & 255) / 255.
                                blue:(v & 255) / 255.
                               alpha:1];
}
// Spudnik at work is orange, here as on the phone.
static NSArray *atWork(void) {
    return @[ (id)hex(0x8a3f08).CGColor, (id)hex(0xff7d1c).CGColor, (id)hex(0xffc38f).CGColor ];
}

// The remote from the page's first tab, as macOS wants it in the menu bar: one colour, which macOS picks.
static NSImage *glyph(void) {
    NSImage *i =
        [NSImage imageWithSize:NSMakeSize(18, 18)
                       flipped:YES
                drawingHandler:^BOOL(NSRect r) {
                    NSBezierPath *p = [NSBezierPath bezierPathWithRoundedRect:NSMakeRect(5, 1.5, 8, 15)
                                                                      xRadius:3.4
                                                                      yRadius:3.4];
                    [p appendBezierPathWithOvalInRect:NSMakeRect(7.1, 4.2, 3.8, 3.8)];
                    [p appendBezierPathWithRoundedRect:NSMakeRect(8.3, 11, 1.4, 2.8) xRadius:.7 yRadius:.7];
                    p.windingRule = NSWindingRuleEvenOdd;
                    [NSColor.blackColor setFill];
                    [p fill];
                    return YES;
                }];
    i.template = YES;
    i.accessibilityDescription = @"CouchPilot";
    return i;
}

// A word on the screen that takes nothing away from what the person is doing.
typedef NS_ENUM(int, Mood) { Busy, Good, Bad };
@interface Note : NSPanel {
    NSView *card;
    NSTextField *words;
    NSImageView *face;
    CAGradientLayer *ring;
    CAShapeLayer *edge;
    int turn;
}
- (void)tell:(NSString *)what mood:(Mood)mood;
@end
@implementation Note
- (instancetype)init {
    self = [super initWithContentRect:NSMakeRect(0, 0, 300, 100)
                            styleMask:NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
                              backing:NSBackingStoreBuffered
                                defer:YES];
    self.level = NSStatusWindowLevel;
    self.opaque = NO;
    self.backgroundColor = NSColor.clearColor;
    self.hasShadow = NO;
    self.ignoresMouseEvents = YES;
    self.hidesOnDeactivate = NO;
    self.releasedWhenClosed = NO;
    self.collectionBehavior =
        NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary;
    card = [NSView new];
    card.wantsLayer = YES;
    card.layer.cornerRadius = 22;
    card.layer.cornerCurve = kCACornerCurveContinuous;
    card.layer.shadowOpacity = .28;
    card.layer.shadowRadius = 18;
    card.layer.shadowOffset = CGSizeMake(0, -8);
    [self.contentView addSubview:card];
    ring = [CAGradientLayer layer];
    ring.startPoint = CGPointMake(0, 0);
    ring.endPoint = CGPointMake(1, 1);
    edge = [CAShapeLayer layer];
    edge.fillColor = nil;
    edge.strokeColor = NSColor.blackColor.CGColor;
    edge.lineWidth = 2;
    ring.mask = edge;
    [card.layer addSublayer:ring];
    face = [NSImageView imageViewWithImage:[NSApp applicationIconImage]];
    [card addSubview:face];
    words = [NSTextField wrappingLabelWithString:@""];
    words.font = [NSFont systemFontOfSize:15 weight:NSFontWeightMedium];
    words.selectable = NO;
    [card addSubview:words];
    return self;
}
- (void)tell:(NSString *)what mood:(Mood)mood {
    const double pad = 30, most = 360;
    words.stringValue = what;
    words.textColor = hex(0xf4f3ef);
    card.layer.backgroundColor = hex(0x161618).CGColor;
    NSSize s = [words sizeThatFits:NSMakeSize(most, 400)];
    double w = ceil(s.width) + 86, h = MAX(60, ceil(s.height) + 30);
    NSRect on = NSScreen.mainScreen.visibleFrame;
    [self setFrame:NSMakeRect(NSMidX(on) - w / 2 - pad, NSMinY(on) + 70, w + 2 * pad, h + 2 * pad)
           display:NO];
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    card.frame = NSMakeRect(pad, pad, w, h);
    face.frame = NSMakeRect(12, (h - 40) / 2, 40, 40);
    words.frame = NSMakeRect(62, (h - ceil(s.height)) / 2, ceil(s.width) + 4, ceil(s.height));
    ring.frame = card.bounds;
    ring.colors = mood == Bad ? @[ (id)hex(0xffb4a8).CGColor, (id)hex(0xffb4a8).CGColor ] : atWork();
    CGPathRef path = CGPathCreateWithRoundedRect(NSInsetRect(card.bounds, 1, 1), 21, 21, NULL);
    edge.path = path;
    CGPathRelease(path);
    [CATransaction commit];
    // While it is on its way, a light runs round the edge; when it has arrived, the edge is whole.
    [edge removeAllAnimations];
    edge.lineDashPattern = nil;
    if (mood == Busy && !NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion) {
        double round = 2 * (w + h) - 8 * 21 + 2 * M_PI * 21;
        edge.lineDashPattern = @[ @(round * .35), @(round * .65) ];
        CABasicAnimation *run = [CABasicAnimation animationWithKeyPath:@"lineDashPhase"];
        run.fromValue = @0;
        run.toValue = @(-round);
        run.duration = 1.6;
        run.repeatCount = HUGE_VALF;
        [edge addAnimation:run forKey:@"run"];
    }
    if (!self.visible) {
        self.alphaValue = 0;
        [self orderFrontRegardless];
    }
    [NSAnimationContext runAnimationGroup:^(NSAnimationContext *c) {
        c.duration = .18;
        self.animator.alphaValue = 1;
    }];
    NSAccessibilityPostNotificationWithUserInfo(NSApp, NSAccessibilityAnnouncementRequestedNotification, @{
        NSAccessibilityAnnouncementKey : what,
        NSAccessibilityPriorityKey : @(NSAccessibilityPriorityHigh)
    });
    int mine = ++turn;
    double stay = mood == Busy ? 120 : mood == Good ? 2.6 : MAX(5, what.length / 14.);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(stay * NSEC_PER_SEC)),
                   dispatch_get_main_queue(), ^{
                       if (mine != self->turn)
                           return;
                       [NSAnimationContext
                           runAnimationGroup:^(NSAnimationContext *c) {
                               c.duration = .14;
                               self.animator.alphaValue = 0;
                           }
                           completionHandler:^{
                               if (mine == self->turn)
                                   [self orderOut:nil];
                           }];
                   });
}
@end

// Takes the keyboard without bringing this app to the front, so that "what is in front" is still the person's own
// program.
@interface Remote : NSPanel
@end
@implementation Remote
- (BOOL)canBecomeKeyWindow {
    return YES;
}
- (void)cancelOperation:(id)sender {
} // Escape belongs to the page: it is Back on the TV
@end
@interface Grip : NSView
@end
@implementation Grip
- (void)mouseDown:(NSEvent *)e {
    [self.window performWindowDragWithEvent:e];
}
@end

@interface Pilot : NSObject <NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate>
@end
@implementation Pilot {
    BOOL playing, sending, asking;
    Note *note;
    NSStatusItem *item;
    Remote *window;
    WKWebView *web;
    BOOL up;
    int tries;
}
- (void)tell:(NSString *)what mood:(Mood)mood {
    dispatch_async(dispatch_get_main_queue(), ^{
        if (!self->note)
            self->note = [Note new];
        [self->note tell:what mood:mood];
    });
}
static NSString *trimmed(NSString *s) {
    return [s stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
}

// ---- the window: the phone's page, let in once and remembered ----
- (void)build {
    window = [[Remote alloc]
        initWithContentRect:NSMakeRect(0, 0, 400, 800)
                  styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskResizable |
                            NSWindowStyleMaskFullSizeContentView | NSWindowStyleMaskNonactivatingPanel
                    backing:NSBackingStoreBuffered
                      defer:YES];
    window.title = @"CouchPilot";
    window.titleVisibility = NSWindowTitleHidden;
    window.titlebarAppearsTransparent = YES;
    window.releasedWhenClosed = NO;
    window.hidesOnDeactivate = NO;
    window.floatingPanel = NO;
    window.becomesKeyOnlyIfNeeded = NO;
    window.contentMinSize = NSMakeSize(340, 560);
    window.contentMaxSize = NSMakeSize(560, 1100);
    window.collectionBehavior = NSWindowCollectionBehaviorMoveToActiveSpace;
    window.backgroundColor = NSColor.blackColor;
    window.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    WKWebViewConfiguration *c = [WKWebViewConfiguration new];
    c.applicationNameForUserAgent = @"CouchPilotMac/1.0";
    web = [[WKWebView alloc] initWithFrame:window.contentView.bounds configuration:c];
    web.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    web.navigationDelegate = self;
    web.UIDelegate = self;
    web.underPageBackgroundColor = window.backgroundColor;
    [web setValue:@NO forKey:@"drawsBackground"];
    [window.contentView addSubview:web];
    Grip *grip = [[Grip alloc] initWithFrame:NSMakeRect(0, NSHeight(window.contentView.bounds) - 28,
                                                        NSWidth(window.contentView.bounds), 28)];
    grip.autoresizingMask = NSViewWidthSizable | NSViewMinYMargin;
    [window.contentView addSubview:grip];
}
- (void)show {
    if (!window)
        [self build];
    if (!window.visible && ![window setFrameUsingName:@"remote"]) {
        // Under its icon in the menu bar; before macOS has placed that, in the corner where it will be.
        NSRect at = item.button.window.frame;
        if (NSMinX(at) < 1)
            at.origin.x = 1e6;
        NSRect on = (item.button.window.screen ?: NSScreen.mainScreen).visibleFrame;
        NSSize s = window.frame.size;
        [window
            setFrame:NSMakeRect(MIN(MAX(NSMidX(at) - s.width / 2, NSMinX(on) + 8), NSMaxX(on) - s.width - 8),
                                NSMaxY(on) - MIN(s.height, NSHeight(on) - 16) - 6, s.width,
                                MIN(s.height, NSHeight(on) - 16))
             display:NO];
    }
    [window setFrameAutosaveName:@"remote"];
    [window makeKeyAndOrderFront:nil];
    [window orderFrontRegardless]; // asked for, so above the other windows
    [window makeFirstResponder:web];
    if (!up)
        [self open:NO];
}
- (void)toggle {
    window.visible &&window.keyWindow ? [window orderOut:nil] : [self show];
}
- (void)clicked {
    NSEvent *e = NSApp.currentEvent;
    e.type == NSEventTypeRightMouseUp || e.modifierFlags &NSEventModifierFlagControl ? [self menu]
                                                                                     : [self toggle];
}
- (void)menu {
    NSMenu *m = [NSMenu new];
    [m addItemWithTitle:@"Open CouchPilot" action:@selector(show) keyEquivalent:@""];
    NSMenuItem *send = [m addItemWithTitle:@"Send from Mac" action:@selector(send) keyEquivalent:@"t"];
    send.keyEquivalentModifierMask = NSEventModifierFlagControl | NSEventModifierFlagOption;
    [m addItemWithTitle:airplay() ? @"Stop Showing Screen" : @"Show Screen on TV"
                 action:@selector(showScreen)
          keyEquivalent:@""];
    [m addItem:NSMenuItem.separatorItem];
    [m addItemWithTitle:@"Quit CouchPilot" action:@selector(quit) keyEquivalent:@""];
    for (NSMenuItem *i in m.itemArray)
        i.target = self;
    item.menu = m;
    [item.button performClick:nil];
    item.menu = nil;
}
// Off until the next login, or until someone opens it again: launchd would otherwise bring it straight back.
- (void)quit {
    NSTask *t = [NSTask new];
    t.executableURL = [NSURL fileURLWithPath:@"/bin/launchctl"];
    t.arguments = @[
        @"bootout", [NSString stringWithFormat:@"gui/%d/%@", getuid(), NSBundle.mainBundle.bundleIdentifier]
    ];
    t.standardError = NSFileHandle.fileHandleWithNullDevice;
    [t launchAndReturnError:nil];
    [t waitUntilExit];
    [NSApp terminate:nil];
}
static NSString *const WAIT =
    @"<meta name=color-scheme "
    @"content='dark'><style>body{margin:0;height:100vh;display:grid;place-items:center;font:500 15px "
    @"-apple-system;background:#000;color:#98968f;cursor:default;-webkit-user-select:none}i{display:block;"
    @"width:34px;height:34px;margin:0 auto 16px;border-radius:50%;background:conic-gradient(transparent "
    @"20%,#ff7d1c);-webkit-mask:radial-gradient(circle,transparent 13px,#000 14px);animation:r 1s linear "
    @"infinite}@keyframes r{to{rotate:1turn}}</style><div><i></i>Starting CouchPilot\u2026</div>";
- (void)open:(BOOL)stranger {
    if (asking)
        return;
    asking = YES;
    [web loadHTMLString:WAIT baseURL:nil];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        for (int i = 0; i < 90; i++) {
            NSData *d = [tv(@[ @"remote", @"--json" ], nil) dataUsingEncoding:NSUTF8StringEncoding];
            id at = d ? [NSJSONSerialization JSONObjectWithData:d options:0 error:nil][@"mac"] : nil;
            if ([at isKindOfClass:NSString.class]) {
                NSURLComponents *to = [NSURLComponents componentsWithString:at];
                if (!stranger) {
                    to.path = @"/";
                    to.query = nil;
                }
                dispatch_async(dispatch_get_main_queue(), ^{
                    self->asking = NO;
                    self->up = YES;
                    [self->web loadRequest:[NSURLRequest requestWithURL:to.URL]];
                });
                return;
            }
            sleep(1);
        }
        self->asking = NO;
        [self tell:@"CouchPilot hasn't started yet. If macOS is showing a permission prompt, approve it and "
                   @"try again."
              mood:Bad];
    });
}
// The page answers 403 to a window it does not know: this Mac's own window then lets itself in, once, with the code
// it was given.
- (void)webView:(WKWebView *)w
    decidePolicyForNavigationResponse:(WKNavigationResponse *)r
                      decisionHandler:(void (^)(WKNavigationResponsePolicy))go {
    NSHTTPURLResponse *h = (NSHTTPURLResponse *)r.response;
    BOOL stranger =
        r.forMainFrame && [h isKindOfClass:NSHTTPURLResponse.class] && h.statusCode == 403 && tries++ < 3;
    go(stranger ? WKNavigationResponsePolicyCancel : WKNavigationResponsePolicyAllow);
    if (r.forMainFrame && h.statusCode == 200 && [h.URL.path isEqual:@"/"])
        tries = 0;
    if (stranger)
        dispatch_async(dispatch_get_main_queue(), ^{ [self open:YES]; });
}
- (void)webView:(WKWebView *)w didFinishNavigation:(WKNavigation *)n {
    if ([w.URL.path isEqual:@"/pair"])
        [w evaluateJavaScript:@"document.getElementById('go').click()" completionHandler:nil];
}
- (void)lost:(NSError *)e {
    if (e.code == NSURLErrorCancelled || e.code == 102)
        return;
    up = NO;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        if (self->window.visible)
            [self open:NO];
    });
}
- (void)webView:(WKWebView *)w didFailProvisionalNavigation:(WKNavigation *)n withError:(NSError *)e {
    [self lost:e];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)w {
    [w reload];
}
// Any other site opens in the person's own browser.
- (void)webView:(WKWebView *)w
    decidePolicyForNavigationAction:(WKNavigationAction *)a
                    decisionHandler:(void (^)(WKNavigationActionPolicy))go {
    NSURL *u = a.request.URL;
    BOOL ours = [u.host isEqual:@"127.0.0.1"] || [u.scheme isEqual:@"about"];
    go(ours ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
    if (!ours && [@[ @"http", @"https" ] containsObject:u.scheme ?: @""])
        [NSWorkspace.sharedWorkspace openURL:u];
}
- (WKWebView *)webView:(WKWebView *)w
    createWebViewWithConfiguration:(WKWebViewConfiguration *)c
               forNavigationAction:(WKNavigationAction *)a
                    windowFeatures:(WKWindowFeatures *)f {
    if ([@[ @"http", @"https" ] containsObject:a.request.URL.scheme ?: @""])
        [NSWorkspace.sharedWorkspace openURL:a.request.URL];
    return nil;
}

// ---- sending ----
// Control-Option-T, in any program: what is in front goes to the TV. This app never comes to the front itself, so
// "in front" stays true.
- (void)send {
    [self ask:@"__send" saying:@"Sending to TV…"];
}
- (void)showScreen {
    [self ask:@"__mirror" saying:airplay() ? @"Stopping…" : @"Connecting to TV…"];
}
- (void)ask:(NSString *)what saying:(NSString *)first {
    if (sending)
        return;
    sending = YES;
    [self tell:first mood:Busy];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSString *why, *said = tv(@[ what ], &why);
        [self tell:said                  ? trimmed(said)
                   : trimmed(why).length ? trimmed(why)
                                         : @"CouchPilot hasn't started yet"
              mood:said ? Good : Bad];
        self->sending = NO;
    });
}
static OSStatus pressed(EventHandlerCallRef next, EventRef e, void *me) {
    [(__bridge Pilot *)me send];
    return noErr;
}
- (void)application:(NSApplication *)app openURLs:(NSArray<NSURL *> *)files {
    playing = YES;
    [self tell:[NSString stringWithFormat:@"Sending %@…",
                                          files.firstObject.lastPathComponent.stringByDeletingPathExtension]
          mood:Busy];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSString *why;
        BOOL on = tv(@[ @"play", @"--", files.firstObject.path ], &why) != nil;
        [self tell:on                    ? @"Playing on TV"
                   : trimmed(why).length ? trimmed(why)
                                         : @"Couldn't play on TV"
              mood:on ? Good : Bad];
    });
}
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    char *argv[] = {"/bin/sh", (char *)run().fileSystemRepresentation, "__remote", 0};
    if (posix_spawn(&service, argv[0], 0, 0, argv, environ))
        exit(1);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        int status = 1;
        while (waitpid(service, &status, 0) < 0 && errno == EINTR) {}
        exit(WIFEXITED(status) ? WEXITSTATUS(status) : 1); // launchd starts it again
    });
    item = [NSStatusBar.systemStatusBar statusItemWithLength:NSSquareStatusItemLength];
    item.button.image = glyph();
    item.button.toolTip = @"CouchPilot";
    item.button.target = self;
    item.button.action = @selector(clicked);
    [item.button sendActionOn:NSEventMaskLeftMouseUp | NSEventMaskRightMouseUp];
    // Never seen, but copy, paste and closing the window go through it.
    NSMenu *bar = [NSMenu new], *edit = [[NSMenu alloc] initWithTitle:@"Edit"];
    NSMenuItem *slot = [bar addItemWithTitle:@"Edit" action:nil keyEquivalent:@""];
    slot.submenu = edit;
    for (NSArray *a in @[
             @[ @"undo:", @"z" ], @[ @"redo:", @"Z" ], @[ @"cut:", @"x" ], @[ @"copy:", @"c" ],
             @[ @"paste:", @"v" ], @[ @"selectAll:", @"a" ], @[ @"performClose:", @"w" ]
         ])
        [edit addItemWithTitle:a[0] action:NSSelectorFromString(a[0]) keyEquivalent:a[1]];
    NSApp.mainMenu = bar;
    EventTypeSpec press = {kEventClassKeyboard, kEventHotKeyPressed};
    EventHotKeyRef key;
    EventHotKeyID name = {'tvtv', 1};
    InstallApplicationEventHandler(pressed, 1, &press, (__bridge void *)self, 0);
    RegisterEventHotKey(kVK_ANSI_T, controlKey | optionKey, name, GetApplicationEventTarget(), 0, &key);
    static Browser *browser;
    browser = [Browser new];
    browser.door = ^{
        NSString *said = tv(@[ @"__door" ], nil);
        return said ? [NSJSONSerialization JSONObjectWithData:[said dataUsingEncoding:NSUTF8StringEncoding]
                                                      options:0
                                                        error:nil]
                    : nil;
    };
    [browser start];
    if (!playing && ![NSProcessInfo.processInfo.arguments containsObject:@"--quietly"])
        [self show];
}
- (BOOL)applicationShouldHandleReopen:(NSApplication *)app hasVisibleWindows:(BOOL)any {
    [self show];
    return NO;
}
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)app {
    stop(SIGTERM);
    return NSTerminateNow;
}
@end

int main(int n, char **words) {
    @autoreleasepool {
        if (n == 4 && !strcmp(words[1], "--mirror"))
            return mirror(@(words[2]), @(words[3]));
        signal(SIGTERM, stop);
        signal(SIGINT, stop);
        NSApplication *app = NSApplication.sharedApplication;
        static Pilot *pilot;
        pilot = [Pilot new];
        app.delegate = pilot;
        [app setActivationPolicy:NSApplicationActivationPolicyAccessory];
        [app run];
    }
}
