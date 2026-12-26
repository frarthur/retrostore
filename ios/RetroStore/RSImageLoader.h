#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

/// Asynchronous icon/screenshot loader with an in-memory NSCache and in-flight dedupe.
/// Completions are always delivered on the main thread. The cache is cleared when the
/// configured server changes.
@interface RSImageLoader : NSObject

+ (instancetype)sharedLoader;

- (nullable UIImage *)cachedImageForPath:(nullable NSString *)path;
- (void)loadImageForPath:(nullable NSString *)path completion:(void (^)(UIImage * _Nullable image, BOOL fromCache))completion;

@end

NS_ASSUME_NONNULL_END
