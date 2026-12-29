#import <AppKit/AppKit.h>
#import <ServiceManagement/ServiceManagement.h>

void maju_language(char *tag) {
    @autoreleasepool { strlcpy(tag, (NSLocale.preferredLanguages.firstObject ?: @"en").UTF8String, 3); }
}

int maju_login(void) {
    NSBundle *bundle = NSBundle.mainBundle;
    if (!bundle.bundleIdentifier || ![bundle.bundleURL.pathExtension isEqualToString:@"app"]) return 0;
    switch (SMAppService.mainAppService.status) {
        case SMAppServiceStatusEnabled: return 2;
        case SMAppServiceStatusRequiresApproval: return 3;
        default: return 1;
    }
}

bool maju_set_login(bool on) {
    if (!maju_login()) return false;
    SMAppService *service = SMAppService.mainAppService;
    bool done = on ? [service registerAndReturnError:nil] : [service unregisterAndReturnError:nil];
    if (on && service.status == SMAppServiceStatusRequiresApproval) [SMAppService openSystemSettingsLoginItems];
    return done;
}

// The older copy wins, so two servers never fight over the arm.
bool maju_activate_existing(void) {
    @autoreleasepool {
        NSString *name = NSBundle.mainBundle.bundleIdentifier;
        if (!name) return false;
        pid_t mine = NSProcessInfo.processInfo.processIdentifier;
        for (NSRunningApplication *app in [NSRunningApplication runningApplicationsWithBundleIdentifier:name]) {
            if (app.terminated || app.processIdentifier == mine) continue;
            [NSWorkspace.sharedWorkspace openURL:app.bundleURL];
            return true;
        }
        return false;
    }
}
