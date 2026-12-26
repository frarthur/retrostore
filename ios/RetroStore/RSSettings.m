#import "RSSettings.h"
#import "RSURLBuilder.h"

NSString * const RSServerDidChangeNotification = @"RSServerDidChangeNotification";
static NSString * const RSServerURLDefaultsKey = @"retrostore.server_url";

@implementation RSSettings

+ (instancetype)sharedSettings {
    static RSSettings *instance = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        instance = [[RSSettings alloc] init];
    });
    return instance;
}

- (NSString *)serverURLString {
    NSString *saved = [[NSUserDefaults standardUserDefaults] objectForKey:RSServerURLDefaultsKey];
    NSString *normalized = RSNormalizeServerURL(saved);
    return normalized.length > 0 ? normalized : RSDefaultServerURLString;
}

- (void)setServerURLString:(NSString *)serverURLString {
    NSString *normalized = RSNormalizeServerURL(serverURLString);
    if (normalized.length == 0) {
        return;
    }
    NSString *previous = self.serverURLString;
    if ([previous isEqualToString:normalized] && self.hasSavedServerURL) {
        return;
    }
    [[NSUserDefaults standardUserDefaults] setObject:normalized forKey:RSServerURLDefaultsKey];
    [[NSUserDefaults standardUserDefaults] synchronize];
    if (![previous isEqualToString:normalized]) {
        [[NSNotificationCenter defaultCenter] postNotificationName:RSServerDidChangeNotification object:self];
    }
}

- (BOOL)hasSavedServerURL {
    return [[NSUserDefaults standardUserDefaults] objectForKey:RSServerURLDefaultsKey] != nil;
}

- (BOOL)setServerURLStringFromUserInput:(NSString *)raw {
    NSString *normalized = RSNormalizeServerURL(raw);
    if (normalized.length == 0) {
        return NO;
    }
    self.serverURLString = normalized;
    return YES;
}

- (void)resetToDefault {
    [[NSUserDefaults standardUserDefaults] removeObjectForKey:RSServerURLDefaultsKey];
    [[NSUserDefaults standardUserDefaults] synchronize];
    [[NSNotificationCenter defaultCenter] postNotificationName:RSServerDidChangeNotification object:self];
}

@end
