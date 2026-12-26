#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Default RetroStore server address shown on first launch (matches the docs' LAN example).
extern NSString * const RSDefaultServerURLString;

/// Percent-encodes a string as a single URL component (RFC 3986 unreserved characters kept).
FOUNDATION_EXPORT NSString *RSPercentEncode(NSString * _Nullable value);

/// Normalises a user-typed server address: trims whitespace, adds http:// when no scheme is
/// given, lowercases the scheme, drops trailing slashes, rejects unsupported schemes or hosts.
/// Returns nil when the address is unusable.
FOUNDATION_EXPORT NSString * _Nullable RSNormalizeServerURL(NSString * _Nullable raw);

/// Builds an absolute URL string from a normalised server base, an absolute path such as
/// `/api/search` and an ordered array of @[key, value] query pairs. Values are percent-encoded.
FOUNDATION_EXPORT NSString * _Nullable RSBuildURLString(NSString * _Nullable baseURLString,
                                                        NSString *path,
                                                        NSArray<NSArray<NSString *> *> * _Nullable queryPairs);

NS_ASSUME_NONNULL_END
