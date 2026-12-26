#import "RSURLBuilder.h"

NSString * const RSDefaultServerURLString = @"http://192.168.1.28:8000";

NSString *RSPercentEncode(NSString *value) {
    if (value == nil) {
        return @"";
    }
    if (![value isKindOfClass:[NSString class]]) {
        value = [value description];
    }
    static NSCharacterSet *allowed = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        allowed = [NSCharacterSet characterSetWithCharactersInString:
                   @"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"];
    });
    NSString *encoded = [value stringByAddingPercentEncodingWithAllowedCharacters:allowed];
    return encoded ?: @"";
}

NSString *RSNormalizeServerURL(NSString *raw) {
    if (raw == nil || ![raw isKindOfClass:[NSString class]]) {
        return nil;
    }
    NSString *trimmed = [raw stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (trimmed.length == 0) {
        return nil;
    }
    if ([trimmed rangeOfString:@"://"].location == NSNotFound) {
        trimmed = [@"http://" stringByAppendingString:trimmed];
    }

    NSURLComponents *components = [NSURLComponents componentsWithString:trimmed];
    if (components == nil) {
        return nil;
    }
    NSString *scheme = [components.scheme lowercaseString];
    if (!([scheme isEqualToString:@"http"] || [scheme isEqualToString:@"https"])) {
        return nil;
    }
    NSString *host = components.host;
    if (host.length == 0) {
        return nil;
    }
    if (components.user != nil || components.password != nil) {
        return nil;
    }
    if (components.query != nil || components.fragment != nil) {
        return nil;
    }
    NSNumber *port = components.port;
    if (port != nil && (port.integerValue < 1 || port.integerValue > 65535)) {
        return nil;
    }

    NSString *path = components.path ?: @"";
    while ([path hasSuffix:@"/"]) {
        path = [path substringToIndex:path.length - 1];
    }
    if (path.length > 0 && ![path hasPrefix:@"/"]) {
        path = [@"/" stringByAppendingString:path];
    }

    NSMutableString *result = [NSMutableString stringWithFormat:@"%@://%@", scheme, host];
    if (port != nil) {
        [result appendFormat:@":%ld", (long)port.integerValue];
    }
    if (path.length > 0) {
        [result appendString:path];
    }
    // Re-validate the final string so callers can rely on NSURL parsing it.
    NSURL *check = [NSURL URLWithString:result];
    if (check == nil || check.host.length == 0) {
        return nil;
    }
    return [result copy];
}

NSString *RSBuildURLString(NSString *baseURLString, NSString *path, NSArray<NSArray<NSString *> *> *queryPairs) {
    NSString *base = RSNormalizeServerURL(baseURLString);
    if (base.length == 0) {
        return nil;
    }
    if (path.length == 0) {
        path = @"/";
    }
    if (![path hasPrefix:@"/"]) {
        path = [@"/" stringByAppendingString:path];
    }
    NSMutableString *result = [NSMutableString stringWithFormat:@"%@%@", base, path];
    if (queryPairs.count > 0) {
        NSMutableArray<NSString *> *parts = [NSMutableArray arrayWithCapacity:queryPairs.count];
        for (NSArray<NSString *> *pair in queryPairs) {
            if (![pair isKindOfClass:[NSArray class]] || pair.count < 2) {
                continue;
            }
            NSString *key = pair[0];
            id rawValue = pair[1];
            if (![key isKindOfClass:[NSString class]] || key.length == 0) {
                continue;
            }
            if (rawValue == nil || rawValue == (id)[NSNull null]) {
                continue;
            }
            NSString *value = [rawValue isKindOfClass:[NSString class]] ? rawValue : [rawValue description];
            [parts addObject:[NSString stringWithFormat:@"%@=%@", RSPercentEncode(key), RSPercentEncode(value)]];
        }
        if (parts.count > 0) {
            [result appendString:@"?"];
            [result appendString:[parts componentsJoinedByString:@"&"]];
        }
    }
    return [result copy];
}
