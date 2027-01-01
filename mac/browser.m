// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// CouchPilot's own browser: the engine that is in every Mac, in a window nobody sees. It asks the service for work as
// the Chrome extension does and offers the same simple moves (couchpilot/browser/hands.py decides what to do with them).
//
// Signing in: the site's own page, in a window the person sees. Nothing of ours runs in that window, so CouchPilot never
// meets a password. What stays is what any browser keeps, the site's cookies, in a store used for nothing else.
// The rule that lives here: a page of the agent's is only ever read or touched on a saved site.

#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

typedef void (^Done)(NSDictionary *result, NSString *problem);
enum { AT_ONCE = 4 }; // jobs it takes from the service at the same time
static const NSTimeInterval LOADING = 16, LEFT = 180, MONTH = 30 * 86400;

// Notes each video the page loads, with what its site expects to see beside the request. In a world of its own, so the
// page cannot reach it. The second part has to run among the page's own scripts: only there can a reply's type be seen.
static NSString *const WATCH =
    @"(() => { const tell = m => webkit.messageHandlers.couch.postMessage(m);"
     "const say = (url, asked) => /^https?:/.test(url) && tell({ url, asked, frame: location.href, ua: "
     "navigator.userAgent });"
     "const look = e => { let p; try { p = new URL(e.name).pathname.toLowerCase() } catch { return }"
     "  if (p.endsWith('.m3u8')) say(e.name, e.initiatorType !== 'video');"
     "  else if (e.initiatorType === 'video' && !/\\.(ts|m4s|vtt|jpg|png|webp)$/.test(p)) say(e.name, false) "
     "};"
     "new PerformanceObserver(l => l.getEntries().forEach(look)).observe({ type: 'resource', buffered: true "
     "});"
     "for (const k of ['loadstart', 'loadedmetadata', 'play']) addEventListener(k, e => {"
     "  if (e.target.tagName !== 'VIDEO' && e.target.tagName !== 'AUDIO') return;"
     "  e.target.muted = true; if (e.target.tagName === 'VIDEO') say(e.target.currentSrc, false) }, true);"
     "tell({ frame: location.href });"
     "addEventListener('DOMContentLoaded', () => tell({ ready: true })) })()";
static NSString *const TYPES =
    @"(() => { const hls = t => /mpegurl/i.test(t || ''), say = url => "
    @"webkit.messageHandlers.couchTypes.postMessage("
     "{ url: String(url), asked: true, frame: location.href, ua: navigator.userAgent });"
     "const get = window.fetch, open = XMLHttpRequest.prototype.open;"
     "window.fetch = function () { const r = get.apply(this, arguments);"
     "  r.then(a => hls(a.headers.get('content-type')) && say(a.url), () => {}); return r };"
     "XMLHttpRequest.prototype.open = function () { this.addEventListener('load', () => {"
     "  try { hls(this.getResponseHeader('content-type')) && say(this.responseURL) } catch {} });"
     "  return open.apply(this, arguments) } })()";

static BOOL saved(NSURL *u, NSArray<NSString *> *hosts) {
    if (![@[ @"http", @"https" ] containsObject:u.scheme.lowercaseString ?: @""])
        return NO;
    for (NSString *h in hosts)
        if ([u.host.lowercaseString isEqual:h] ||
            [u.host.lowercaseString hasSuffix:[@"." stringByAppendingString:h]])
            return YES;
    return NO;
}
// For what WebKit offers but does not document. Where it is missing, the page only runs a little slower.
static void flip(id thing, NSString *name, long value) {
    SEL s = NSSelectorFromString(name);
    if ([thing respondsToSelector:s])
        ((void (*)(id, SEL, long))[thing methodForSelector:s])(thing, s, value);
}

@interface Page : NSObject
@property (strong) WKWebView *web;
@property (strong) NSWindow *window;
@property (strong) NSMutableArray<NSDictionary *> *streams;
@property (strong) NSMutableArray<WKFrameInfo *> *frames;
@property (strong) NSArray<NSString *> *hosts;
@property (strong) NSDate *since;
@property (copy) void (^opened)(NSString *problem); // until its first page is there
@property (strong) NSTextField *advice;             // what its window says above the page
@property (copy) NSString *signingIn;               // the host, when this is a person's window
@property BOOL tried;             // a password was typed there, or a "Continue with" was opened
@property (copy) NSString *check; // and what tells whether the site is still checking them
@end
@implementation Page
@end

@interface Browser : NSObject <WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, NSWindowDelegate>
@property (copy) NSDictionary * (^door)(void); // the service's port and key
- (void)start;
@end

@implementation Browser {
    NSMutableDictionary<NSString *, Page *> *pages;
    WKContentWorld *world;
    WKWebsiteDataStore *store;
    NSURLSession *line;
    NSDictionary *where;
    int opened;
    WKContentRuleList *blocker; // against adverts
}
// WebKit leaves what it keeps readable to every account on the Mac. This folder is for its owner alone.
static void lock(void) {
    NSString *library =
        NSSearchPathForDirectoriesInDomains(NSLibraryDirectory, NSUserDomainMask, YES).firstObject;
    NSString *name = NSBundle.mainBundle.bundleIdentifier ?: NSProcessInfo.processInfo.processName;
    NSString *folder = [NSString pathWithComponents:@[ library, @"WebKit", name ]];
    NSDictionary *owner = @{NSFilePosixPermissions : @0700};
    NSFileManager *files = NSFileManager.defaultManager;
    [files createDirectoryAtPath:folder withIntermediateDirectories:YES attributes:owner error:nil];
    [files setAttributes:owner ofItemAtPath:folder error:nil];
}
- (void)start {
    lock();
    pages = [NSMutableDictionary new];
    world = [WKContentWorld worldWithName:@"couch"];
    if (@available(macOS 14, *))
        store = [WKWebsiteDataStore
            dataStoreForIdentifier:[[NSUUID alloc]
                                       initWithUUIDString:@"C0C4B107-0000-4000-8000-000000000001"]];
    else
        store = WKWebsiteDataStore.defaultDataStore;
    NSURLSessionConfiguration *c = NSURLSessionConfiguration.ephemeralSessionConfiguration;
    c.timeoutIntervalForRequest = 60;
    c.HTTPMaximumConnectionsPerHost = 2 * AT_ONCE;
    line = [NSURLSession sessionWithConfiguration:c];
    for (int i = 0; i < AT_ONCE; i++)
        [self listen];
}

// ---- the service: a few jobs at a time, so that one slow page holds up nobody ----
- (void)ask:(NSDictionary *)body then:(void (^)(NSDictionary *answer))then {
    NSString *at = [NSString stringWithFormat:@"http://127.0.0.1:%@/api/bridge?own=1", where[@"port"]];
    NSMutableURLRequest *r = [NSMutableURLRequest requestWithURL:[NSURL URLWithString:at]];
    [r setValue:where[@"key"] forHTTPHeaderField:@"X-Key"];
    [r setValue:@"1" forHTTPHeaderField:@"X-TV"];
    if (body) {
        r.HTTPMethod = @"POST";
        [r setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
        r.HTTPBody = [NSJSONSerialization dataWithJSONObject:body options:0 error:nil];
    }
    [[line dataTaskWithRequest:r
             completionHandler:^(NSData *d, NSURLResponse *a, NSError *e) {
                 id said = d && ((NSHTTPURLResponse *)a).statusCode == 200
                               ? [NSJSONSerialization JSONObjectWithData:d options:0 error:nil]
                               : nil;
                 dispatch_async(dispatch_get_main_queue(),
                                ^{ then([said isKindOfClass:NSDictionary.class] ? said : nil); });
             }] resume];
}
- (void)listen {
    if (!where) {
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
            NSDictionary *found = self.door();
            dispatch_async(dispatch_get_main_queue(), ^{
                self->where = found;
                found ? [self listen] : [self later];
            });
        });
        return;
    }
    for (NSString *id in pages.allKeys)
        if (!pages[id].signingIn && -pages[id].since.timeIntervalSinceNow > LEFT)
            [self shut:id];
    [self ask:nil
         then:^(NSDictionary *job) {
             if (!job) {
                 self->where = nil;
                 return [self later];
             }
             if (!job[@"id"])
                 return [self listen];
             [self ask:@{@"got" : job[@"id"]} then:^(NSDictionary *_){}];
             __block BOOL said = NO;
             [self work:job
                   done:^(NSDictionary *result, NSString *problem) {
                       if (said)
                           return;
                       said = YES;
                       [self ask:problem ? @{@"id" : job[@"id"], @"error" : problem}
                                         : @{@"id" : job[@"id"],
                                             @"result" : result ?: @{}}
                           then:^(NSDictionary *_) { [self listen]; }];
                   }];
         }];
}
- (void)later {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 3 * NSEC_PER_SEC), dispatch_get_main_queue(),
                   ^{ [self listen]; });
}

// ---- the moves ----
- (void)work:(NSDictionary *)job done:(Done)done {
    NSString *op = job[@"op"];
    if ([op isEqual:@"open"])
        return [self open:job done:done];
    if ([op isEqual:@"sign_in"])
        return [self signIn:job done:done];
    if ([op isEqual:@"take_in"])
        return [self takeIn:job[@"cookies"] hosts:job[@"hosts"] done:done];
    if ([op isEqual:@"sign_out"])
        return [self signOut:job[@"host"] keeping:job[@"keep"] ?: @[] done:done];
    if ([op isEqual:@"close"]) {
        [self shut:job[@"tab"]];
        return done(@{}, nil);
    }
    if ([@[ @"peek", @"tap", @"leave" ] containsObject:op])
        return [self check:op job:job done:done];
    Page *p = [job[@"tab"] isKindOfClass:NSString.class] ? pages[job[@"tab"]] : nil;
    if (!p || p.signingIn)
        return done(nil, @"That page is gone");
    if (!saved(p.web.URL, job[@"hosts"]))
        return done(nil, @"The page led to a site that is not saved");
    if ([op isEqual:@"run"])
        return [self run:job in:p done:done];
    if ([op isEqual:@"streams"])
        return [self streams:p done:done];
    if ([op isEqual:@"click"]) {
        [self click:NSMakePoint([job[@"x"] doubleValue], [job[@"y"] doubleValue]) in:p.web];
        return done(@{}, nil);
    }
    // A page of ours always runs as if it were showing, so there is nothing to wake or to show.
    if ([@[ @"awake", @"show" ] containsObject:op])
        return done(@{}, nil);
    done(nil, @"The CouchPilot app is older than its service. Install it again.");
}
// The window in which a site checks for a person, seen and touched by that person from their phone. Only such a window:
// never one in which somebody signs in. Nothing here decides where to press; that is their finger.
- (void)check:(NSString *)op job:(NSDictionary *)job done:(Done)done {
    NSString *id = [@"sign-in " stringByAppendingString:job[@"host"]];
    Page *p = pages[id];
    if (!p.check)
        return done(@{@"over" : @YES}, nil);
    NSSize size = p.web.bounds.size;
    if ([op isEqual:@"leave"]) {
        [p.window performClose:nil];
        return done(@{}, nil);
    }
    if ([op isEqual:@"tap"]) {
        double x = [job[@"x"] doubleValue], y = [job[@"y"] doubleValue];
        if (x >= 0 && x <= 1 && y >= 0 && y <= 1)
            [self click:NSMakePoint(x * size.width, y * size.height) in:p.web];
        return done(@{}, nil);
    }
    [p.web takeSnapshotWithConfiguration:nil
                       completionHandler:^(NSImage *i, NSError *e) {
                           NSBitmapImageRep *bits =
                               i ? [NSBitmapImageRep imageRepWithData:i.TIFFRepresentation] : nil;
                           NSData *jpeg = [bits representationUsingType:NSBitmapImageFileTypeJPEG
                                                             properties:@{
                                                                 NSImageCompressionFactor : @0.7
                                                             }];
                           done(jpeg ? @{@"jpeg" : [jpeg base64EncodedStringWithOptions:0]} : @{}, nil);
                       }];
}
- (WKWebViewConfiguration *)settings {
    WKWebViewConfiguration *c = [WKWebViewConfiguration new];
    c.websiteDataStore = store;
    c.applicationNameForUserAgent =
        @"CouchPilot/1.0"; // says who it is, also where a site would rather not have it
    return c;
}
// The rules against adverts (couchpilot/browser/adverts.py makes them), compiled once and kept by WebKit.
- (void)block:(NSString *)file then:(void (^)(void))then {
    WKContentRuleListStore *kept = WKContentRuleListStore.defaultStore;
    NSString *name = file.lastPathComponent;
    [kept lookUpContentRuleListForIdentifier:name
                           completionHandler:^(WKContentRuleList *list, NSError *e) {
                               if (list) {
                                   self->blocker = list;
                                   return then();
                               }
                               NSString *text = [NSString stringWithContentsOfFile:file
                                                                          encoding:NSUTF8StringEncoding
                                                                             error:nil];
                               if (!text)
                                   return then();
                               [kept
                                   compileContentRuleListForIdentifier:name
                                                encodedContentRuleList:text
                                                     completionHandler:^(WKContentRuleList *made,
                                                                         NSError *bad) {
                                                         if (made && self->blocker)
                                                             [kept removeContentRuleListForIdentifier:
                                                                       self->blocker.identifier
                                                                                    completionHandler:^(
                                                                                        NSError *_){}];
                                                         if (made)
                                                             self->blocker = made;
                                                         else
                                                             NSLog(@"adverts: %@", bad.localizedDescription);
                                                         then();
                                                     }];
                           }];
}
- (void)open:(NSDictionary *)job done:(Done)done {
    NSURL *u = [NSURL URLWithString:job[@"url"]];
    if (!saved(u, job[@"hosts"]))
        return done(nil, @"That site is not saved");
    WKWebViewConfiguration *c = [self settings];
    c.mediaTypesRequiringUserActionForPlayback = WKAudiovisualMediaTypeNone;
    NSString *rules = [job[@"rules"] isKindOfClass:NSString.class] ? job[@"rules"] : nil;
    if (rules && !(blocker && [blocker.identifier isEqual:rules.lastPathComponent]) && !job[@"ruled"]) {
        NSMutableDictionary *again = [job mutableCopy];
        again[@"ruled"] = @YES; // whatever comes of it, the page opens then
        return [self block:rules then:^{ [self open:again done:done]; }];
    }
    WKUserContentController *user = c.userContentController;
    if (rules && blocker)
        [user addContentRuleList:blocker];
    [user addScriptMessageHandler:self contentWorld:world name:@"couch"];
    [user addScriptMessageHandler:self contentWorld:WKContentWorld.pageWorld name:@"couchTypes"];
    WKUserScriptInjectionTime first = WKUserScriptInjectionTimeAtDocumentStart;
    [user addUserScript:[[WKUserScript alloc] initWithSource:WATCH
                                               injectionTime:first
                                            forMainFrameOnly:NO
                                              inContentWorld:world]];
    [user addUserScript:[[WKUserScript alloc] initWithSource:TYPES
                                               injectionTime:first
                                            forMainFrameOnly:NO
                                              inContentWorld:WKContentWorld.pageWorld]];
    Page *p = [Page new];
    p.hosts = job[@"hosts"];
    p.since = NSDate.date;
    p.streams = [NSMutableArray new];
    p.frames = [NSMutableArray new];
    p.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 1280, 800)
                                           styleMask:NSWindowStyleMaskBorderless
                                             backing:NSBackingStoreBuffered
                                               defer:NO];
    p.window.releasedWhenClosed = NO;
    p.window.alphaValue = 0;
    p.window.ignoresMouseEvents = YES;
    p.window.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces |
                                  NSWindowCollectionBehaviorStationary |
                                  NSWindowCollectionBehaviorIgnoresCycle;
    p.web = [[WKWebView alloc] initWithFrame:p.window.contentView.bounds configuration:c];
    p.web.navigationDelegate = self;
    p.web.UIDelegate = self;
    flip(p.web,
         @"_setWindowOcclusionDetectionEnabled:", NO); // or a page behind other windows is told it is hidden
    flip(p.web, @"_setPageMuted:", 1);
    [p.window.contentView addSubview:p.web];
    [p.window orderBack:nil];
    NSString *id = [NSString stringWithFormat:@"own-%d", ++opened];
    pages[id] = p;
    __weak Page *weak = p;
    p.opened = ^(NSString *problem) {
        Page *now = weak;
        now.opened = nil;
        if (!problem && !saved(now.web.URL, now.hosts))
            problem = @"The page led to a site that is not saved";
        if (problem) {
            [self shut:id];
            return done(nil, problem);
        }
        done(@{@"tab" : id, @"url" : now.web.URL.absoluteString, @"title" : now.web.title ?: @""}, nil);
    };
    [p.web loadRequest:[NSURLRequest requestWithURL:u]];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, LOADING * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        if (weak.opened)
            weak.opened(weak.web.URL ? nil : @"The page did not load");
    });
}
- (void)run:(NSDictionary *)job in:(Page *)p done:(Done)done {
    NSString *source = [job[@"script"]
        stringByAppendingString:@"\nreturn JSON.stringify((await couchHands[name](...args)) ?? null)"];
    NSDictionary *given = @{@"name" : job[@"name"], @"args" : job[@"args"] ?: @[]};
    NSMutableArray *frames = [NSMutableArray arrayWithObject:NSNull.null], *results = [NSMutableArray new];
    if ([job[@"all"] boolValue])
        for (WKFrameInfo *f in p.frames)
            if (!f.isMainFrame)
                [frames addObject:f];
    dispatch_group_t all = dispatch_group_create();
    __block BOOL over = NO;
    for (id f in frames) {
        WKFrameInfo *frame = f == NSNull.null ? nil : f;
        dispatch_group_enter(all);
        [p.web callAsyncJavaScript:source
                         arguments:given
                           inFrame:frame
                    inContentWorld:world
                 completionHandler:^(id r, NSError *e) {
                     if (e && frame)
                         [p.frames removeObject:frame]; // it has gone from the page
                     id said = [r isKindOfClass:NSString.class]
                                   ? [NSJSONSerialization
                                         JSONObjectWithData:[r dataUsingEncoding:NSUTF8StringEncoding]
                                                    options:NSJSONReadingFragmentsAllowed
                                                      error:nil]
                                   : nil;
                     if (said && said != NSNull.null && !over)
                         [results addObject:said];
                     dispatch_group_leave(all);
                 }];
    }
    void (^finish)(void) = ^{
        if (over)
            return;
        over = YES;
        done(@{@"results" : results.copy}, nil);
    };
    dispatch_group_notify(all, dispatch_get_main_queue(), finish);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC), dispatch_get_main_queue(),
                   finish); // a frame that hangs
}
- (void)streams:(Page *)p done:(Done)done {
    [store.httpCookieStore getAllCookies:^(NSArray<NSHTTPCookie *> *all) {
        NSMutableArray *streams = [NSMutableArray new];
        for (NSDictionary *s in p.streams) {
            NSURL *u = [NSURL URLWithString:s[@"url"]], *from = [NSURL URLWithString:s[@"frame"]];
            NSString *origin =
                [NSString stringWithFormat:@"%@://%@%@", from.scheme, from.host,
                                           from.port ? [NSString stringWithFormat:@":%@", from.port] : @""];
            BOOL same = [u.host isEqual:from.host] && [u.scheme isEqual:from.scheme];
            NSMutableDictionary *h = [@{
                @"User-Agent" : s[@"ua"],
                @"Referer" : same ? s[@"frame"] : [origin stringByAppendingString:@"/"]
            } mutableCopy];
            if (!same && [s[@"asked"] boolValue])
                h[@"Origin"] = origin;
            NSMutableArray *mine = [NSMutableArray new];
            for (NSHTTPCookie *k in all) {
                NSString *d = [k.domain hasPrefix:@"."] ? [k.domain substringFromIndex:1] : k.domain;
                BOOL there = [u.host isEqual:d] || ([k.domain hasPrefix:@"."] && [u.host hasSuffix:k.domain]);
                if (there && [u.path.length ? u.path : @"/" hasPrefix:k.path] &&
                    (!k.secure || [u.scheme isEqual:@"https"]))
                    [mine addObject:[NSString stringWithFormat:@"%@=%@", k.name, k.value]];
            }
            if (mine.count)
                h[@"Cookie"] = [mine componentsJoinedByString:@"; "];
            [streams addObject:@{@"url" : s[@"url"], @"headers" : h, @"hls" : s[@"hls"]}];
        }
        done(@{@"url" : p.web.URL.absoluteString ?: @"", @"title" : p.web.title ?: @"", @"streams" : streams},
             nil);
    }];
}
- (void)click:(NSPoint)at in:(WKWebView *)web { // the page cannot tell it from a person's
    NSPoint p = [web convertPoint:at toView:nil];
    for (NSNumber *type in @[ @(NSEventTypeLeftMouseDown), @(NSEventTypeLeftMouseUp) ]) {
        NSEvent *e = [NSEvent mouseEventWithType:type.unsignedIntegerValue
                                        location:p
                                   modifierFlags:0
                                       timestamp:NSProcessInfo.processInfo.systemUptime
                                    windowNumber:web.window.windowNumber
                                         context:nil
                                     eventNumber:0
                                      clickCount:1
                                        pressure:1];
        type.unsignedIntegerValue == NSEventTypeLeftMouseDown ? [web mouseDown:e] : [web mouseUp:e];
    }
}
- (void)shut:(NSString *)id {
    Page *p = [id isKindOfClass:NSString.class] ? pages[id] : nil;
    if (!p)
        return;
    [pages removeObjectForKey:id];
    [p.web stopLoading];
    p.web.navigationDelegate = nil;
    p.web.UIDelegate = nil;
    [p.web.configuration.userContentController removeAllScriptMessageHandlers]; // they hold on to us
    [p.web removeFromSuperview];
    p.window.delegate = nil;
    [p.window close];
    [self keep:p.signingIn ? @[ p.signingIn ] : p.hosts];
}

// ---- signing in, and out ----
// Many sites mark their sign-in "until the browser is closed". Chrome and Safari bring such cookies back with the last
// session; here they are given a month.
- (void)keep:(NSArray<NSString *> *)hosts {
    WKHTTPCookieStore *cookies = store.httpCookieStore;
    [cookies getAllCookies:^(NSArray<NSHTTPCookie *> *all) {
        for (NSHTTPCookie *k in all) {
            NSString *d = [k.domain hasPrefix:@"."] ? [k.domain substringFromIndex:1] : k.domain;
            if (!k.sessionOnly ||
                !saved([NSURL URLWithString:[@"https://" stringByAppendingString:d]], hosts))
                continue;
            NSMutableDictionary *with = k.properties.mutableCopy;
            [with removeObjectForKey:NSHTTPCookieDiscard];
            with[NSHTTPCookieExpires] = [NSDate dateWithTimeIntervalSinceNow:MONTH];
            NSHTTPCookie *longer = [NSHTTPCookie cookieWithProperties:with];
            if (longer)
                [cookies setCookie:longer completionHandler:nil];
        }
    }];
}
- (NSWindow *)windowFor:(WKWebView *)web size:(NSSize)size {
    NSWindow *w = [[NSWindow alloc]
        initWithContentRect:(NSRect){NSZeroPoint, size}
                  styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskResizable
                    backing:NSBackingStoreBuffered
                      defer:NO];
    w.releasedWhenClosed = NO;
    w.delegate = self;
    w.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    w.collectionBehavior =
        NSWindowCollectionBehaviorMoveToActiveSpace | NSWindowCollectionBehaviorFullScreenAuxiliary;
    web.frame = w.contentView.bounds;
    web.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    web.navigationDelegate = self;
    web.UIDelegate = self;
    [w.contentView addSubview:web];
    [w center];
    return w;
}
// macOS lets an app without a Dock icon no longer come to the front by itself, and a window behind the others is never
// found. So a person's window stays above them until it is closed.
- (void)present:(NSWindow *)w {
    w.level = NSFloatingWindowLevel;
    [NSApp activateIgnoringOtherApps:YES];
    [w makeKeyAndOrderFront:nil];
    [w orderFrontRegardless];
}
- (void)signIn:(NSDictionary *)job done:(Done)done {
    NSURL *u = [NSURL URLWithString:job[@"url"]];
    if (!saved(u, job[@"hosts"]))
        return done(nil, @"That site is not saved");
    NSString *id = [@"sign-in " stringByAppendingString:job[@"host"]];
    if (!pages[id]) {
        Page *p = [Page new];
        p.signingIn = job[@"host"];
        WKWebViewConfiguration *c = [self settings];
        [c.userContentController addScriptMessageHandler:self contentWorld:world name:@"tried"];
        [c.userContentController
            addUserScript:
                [[WKUserScript alloc]
                      initWithSource:@"addEventListener('input', e => { if (e.target.type === "
                                     @"'password') webkit.messageHandlers.tried.postMessage({}) }, true)"
                       injectionTime:WKUserScriptInjectionTimeAtDocumentStart
                    forMainFrameOnly:NO
                      inContentWorld:world]];
        p.web = [[WKWebView alloc] initWithFrame:NSZeroRect configuration:c];
        // A check is small, and has to be readable on a phone too.
        p.window = [self windowFor:p.web size:job[@"check"] ? NSMakeSize(440, 720) : NSMakeSize(1000, 760)];
        BOOL check = [job[@"check"] boolValue];
        p.check = check ? job[@"script"] : nil;
        p.window.title = [check ? @"One moment for " : @"Sign in to " stringByAppendingString:job[@"host"]];
        NSTextField *say = [NSTextField
            labelWithString:
                check ? @"This site wants to know that you are a person. Tick its box, and this window "
                        @"closes by itself."
                      : @"Sign in, then close this window. CouchPilot stays signed in and never sees "
                        @"your password."];
        say.alignment = NSTextAlignmentCenter;
        say.textColor = NSColor.secondaryLabelColor;
        say.frame = NSMakeRect(0, 0, 1000, 26);
        NSTitlebarAccessoryViewController *under = [NSTitlebarAccessoryViewController new];
        under.view = say;
        under.layoutAttribute = NSLayoutAttributeBottom;
        [p.window addTitlebarAccessoryViewController:under];
        p.advice = say;
        pages[id] = p;
        [p.web loadRequest:[NSURLRequest requestWithURL:u]];
    }
    [self present:pages[id].window];
    done(@{}, nil);
}
- (void)windowWillClose:(NSNotification *)n {
    for (NSString *name in pages.allKeys) {
        Page *p = pages[name];
        if (p.window != n.object || !p.signingIn)
            continue;
        NSString *host = p.signingIn;
        if (p.check) { // closed by the person, before the site was satisfied
            [self shut:name];
            return [self ask:@{@"host" : host, @"passed" : @NO} then:^(NSDictionary *_){}];
        }
        if (!p.tried) { // they only looked, or passed a check: nothing is known about a sign-in
            [self shut:name];
            return [self ask:@{@"host" : host, @"passed" : @YES} then:^(NSDictionary *_){}];
        }
        // Signed in, as far as can be told: they typed a password, and the page they left does not ask for one.
        [p.web evaluateJavaScript:
                   @"![...document.querySelectorAll('input[type=password]')].some(e => e.offsetParent)"
                          inFrame:nil
                   inContentWorld:world
                completionHandler:^(id inside, NSError *e) {
                    [self shut:name];
                    [self ask:@{
                        @"host" : host,
                        @"signed_in" : @(!e && [inside boolValue])
                    }
                         then:^(NSDictionary *_){}];
                }];
        return;
    }
}
// A sign-in brought over from Chrome.
- (void)takeIn:(NSArray<NSDictionary *> *)cookies hosts:(NSArray<NSString *> *)hosts done:(Done)done {
    dispatch_group_t all = dispatch_group_create();
    __block int taken = 0;
    NSDictionary *same = @{@"lax" : NSHTTPCookieSameSiteLax, @"strict" : NSHTTPCookieSameSiteStrict};
    for (NSDictionary *c in cookies) {
        NSString *d = c[@"domain"], *bare = [d hasPrefix:@"."] ? [d substringFromIndex:1] : d;
        // The site's own, or its parent's: what a page there would be sent.
        BOOL ours = NO;
        for (NSString *h in hosts)
            ours = ours || [h isEqual:bare] || [h hasSuffix:[@"." stringByAppendingString:bare]] ||
                   [bare hasSuffix:[@"." stringByAppendingString:h]];
        if (!ours)
            continue;
        NSNumber *ends = c[@"expirationDate"];
        NSMutableDictionary *p = [@{
            NSHTTPCookieName : c[@"name"],
            NSHTTPCookieValue : c[@"value"],
            NSHTTPCookieDomain : d,
            NSHTTPCookiePath : c[@"path"],
            NSHTTPCookieExpires : ends ? [NSDate dateWithTimeIntervalSince1970:ends.doubleValue]
                                       : [NSDate dateWithTimeIntervalSinceNow:MONTH]
        } mutableCopy];
        if ([c[@"secure"] boolValue])
            p[NSHTTPCookieSecure] = @"TRUE";
        if ([c[@"httpOnly"] boolValue])
            p[@"HttpOnly"] = @"TRUE";
        if (same[c[@"sameSite"]])
            p[NSHTTPCookieSameSitePolicy] = same[c[@"sameSite"]];
        NSHTTPCookie *k = [NSHTTPCookie cookieWithProperties:p];
        if (!k)
            continue;
        taken++;
        dispatch_group_enter(all);
        [store.httpCookieStore setCookie:k completionHandler:^{ dispatch_group_leave(all); }];
    }
    dispatch_group_notify(all, dispatch_get_main_queue(), ^{ done(@{@"taken" : @(taken)}, nil); });
}
static BOOL covers(WKWebsiteDataRecord *r, NSString *host) {
    return [host isEqual:r.displayName] || [host hasSuffix:[@"." stringByAppendingString:r.displayName]];
}
// WebKit keeps one record for a whole domain, so what another saved site there still needs stays.
- (void)signOut:(NSString *)host keeping:(NSArray<NSString *> *)others done:(Done)done {
    [self shut:[@"sign-in " stringByAppendingString:host]];
    NSSet *kinds = WKWebsiteDataStore.allWebsiteDataTypes;
    [store fetchDataRecordsOfTypes:kinds
                 completionHandler:^(NSArray<WKWebsiteDataRecord *> *all) {
                     NSMutableArray *gone = [NSMutableArray new];
                     for (WKWebsiteDataRecord *r in all) {
                         BOOL needed = NO;
                         for (NSString *other in others)
                             needed = needed || covers(r, other);
                         if (covers(r, host) && !needed)
                             [gone addObject:r];
                     }
                     [self->store removeDataOfTypes:kinds
                                     forDataRecords:gone
                                  completionHandler:^{ done(
                                                           @{@"removed" : @(gone.count)}, nil); }];
                 }];
}

// ---- what the pages do ----
- (Page *)pageOf:(WKWebView *)web {
    for (Page *p in pages.allValues)
        if (p.web == web)
            return p;
    return nil;
}
- (void)userContentController:(WKUserContentController *)c didReceiveScriptMessage:(WKScriptMessage *)m {
    Page *p = [self pageOf:m.webView];
    NSDictionary *said = [m.body isKindOfClass:NSDictionary.class] ? m.body : nil;
    if (!p || !said)
        return;
    if ([m.name isEqual:@"tried"]) {
        p.tried = YES;
        return;
    }
    if (said[@"ready"]) {
        if (m.frameInfo.isMainFrame && p.opened)
            p.opened(nil);
        return;
    }
    for (NSString *k in @[ @"url", @"frame", @"ua" ])
        if (said[k] && ![said[k] isKindOfClass:NSString.class])
            return;
    if (!said[@"url"]) {
        if ([m.name isEqual:@"couch"])
            [p.frames addObject:m.frameInfo];
        return;
    }
    NSURL *u = [NSURL URLWithString:said[@"url"]];
    if (!u.host || !said[@"frame"] || !said[@"ua"])
        return;
    BOOL hls = [m.name isEqual:@"couchTypes"] || [u.path.lowercaseString hasSuffix:@".m3u8"];
    for (NSDictionary *s in p.streams)
        if ([s[@"url"] isEqual:said[@"url"]])
            return;
    NSMutableDictionary *s = said.mutableCopy;
    s[@"hls"] = @(hls);
    [p.streams addObject:s];
    if (p.streams.count > 12)
        [p.streams removeObjectAtIndex:0];
}
- (void)webView:(WKWebView *)web
    decidePolicyForNavigationAction:(WKNavigationAction *)a
                    decisionHandler:(void (^)(WKNavigationActionPolicy))go {
    Page *p = [self pageOf:web];
    BOOL top = !a.targetFrame || a.targetFrame.isMainFrame, web_ = [a.request.URL.scheme hasPrefix:@"http"];
    // On its way to its first page a site may pass through another (a sign-in that renews itself). After that, an
    // agent's page stays where it is. No page opens other programs.
    BOOL fine = p.signingIn || !p ? web_ || [a.request.URL.scheme isEqual:@"about"] || !top
                                  : !top || p.opened || saved(a.request.URL, p.hosts);
    go(fine ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}
- (void)webView:(WKWebView *)web
    decidePolicyForNavigationResponse:(WKNavigationResponse *)r
                      decisionHandler:(void (^)(WKNavigationResponsePolicy))go {
    go(r.canShowMIMEType ? WKNavigationResponsePolicyAllow
                         : WKNavigationResponsePolicyCancel); // nothing is downloaded
}
- (void)webView:(WKWebView *)web didCommitNavigation:(WKNavigation *)n {
    Page *p = [self pageOf:web];
    if ([web.URL.host isEqual:@"accounts.google.com"]) // it refuses every app; better said before than after
        for (Page *one in pages.allValues)
            one.advice.stringValue =
                @"Google doesn't allow this inside apps. Use an email and password, or sign in "
                @"to the site in Chrome with our extension and choose Use Chrome Sign-In.";
    if (p.signingIn)
        p.window.subtitle =
            [NSString stringWithFormat:@"%@%@", web.hasOnlySecureContent ? @"🔒 " : @"", web.URL.host ?: @""];
}
- (void)webView:(WKWebView *)web didStartProvisionalNavigation:(WKNavigation *)n {
    Page *p = [self pageOf:web];
    [p.frames removeAllObjects];
    [p.streams removeAllObjects];
}
- (void)webView:(WKWebView *)web didFinishNavigation:(WKNavigation *)n {
    Page *p = [self pageOf:web];
    if (p.opened)
        p.opened(nil);
    if (!p.check)
        return;
    // Is the site satisfied? Then the check is gone from the page, and the window has done its work.
    [web callAsyncJavaScript:[p.check stringByAppendingString:@"\nreturn couchHands.human()"]
                   arguments:nil
                     inFrame:nil
              inContentWorld:world
           completionHandler:^(id still, NSError *e) {
               NSString *name = [self->pages allKeysForObject:p].firstObject;
               if (e || [still boolValue] || !name)
                   return;
               p.check = nil;
               [self shut:name];
               [self ask:@{@"host" : p.signingIn, @"passed" : @YES} then:^(NSDictionary *_){}];
           }];
}
- (void)webView:(WKWebView *)web didFailProvisionalNavigation:(WKNavigation *)n withError:(NSError *)e {
    Page *p = [self pageOf:web];
    if (p.opened && e.code != NSURLErrorCancelled && e.code != 102)
        p.opened(e.localizedDescription);
}
- (WKWebView *)webView:(WKWebView *)web
    createWebViewWithConfiguration:(WKWebViewConfiguration *)c
               forNavigationAction:(WKNavigationAction *)a
                    windowFeatures:(WKWindowFeatures *)f {
    Page *from = [self pageOf:web];
    if (!from.signingIn)
        return nil; // an advert
    // "Continue with …" often opens a small window of its own.
    WKWebView *small = [[WKWebView alloc] initWithFrame:NSZeroRect configuration:c];
    NSWindow *w = [self windowFor:small size:NSMakeSize(520, 680)];
    w.title = from.window.title;
    from.tried = YES;
    [self present:w];
    return small;
}
- (void)webViewDidClose:(WKWebView *)web {
    [web.window close];
}
@end

#ifdef ALONE // for the tests: the browser without the app.   browser <port> <key>
int main(int n, char **words) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        [app setActivationPolicy:NSApplicationActivationPolicyProhibited];
        NSDictionary *at = @{@"port" : @(words[1]), @"key" : @(words[2])};
        static Browser *browser;
        browser = [Browser new];
        browser.door = ^{ return at; };
        [browser start];
        [app run];
    }
}
#endif
