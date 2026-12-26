#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Posted on the main thread when the RetroStore server address changes.
extern NSString * const RSServerDidChangeNotification;

/// Persists the RetroStore server address in NSUserDefaults (nothing else is stored).
@interface RSSettings : NSObject

+ (instancetype)sharedSettings;

/// Normalised server base URL, e.g. `http://192.168.1.28:8000`. Defaults to `RSDefaultServerURLString`.
@property (nonatomic, copy) NSString *serverURLString;

/// YES once the user has saved an address (used to show the first-launch setup screen).
@property (nonatomic, readonly) BOOL hasSavedServerURL;

/// Persists a new address. Returns NO (and keeps the previous value) when `raw` is invalid.
- (BOOL)setServerURLStringFromUserInput:(NSString *)raw;

- (void)resetToDefault;

@end

NS_ASSUME_NONNULL_END
