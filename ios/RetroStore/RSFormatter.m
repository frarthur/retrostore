#import "RSFormatter.h"

NSString *RSFormatBytes(id value) {
    if (value == nil || value == (id)[NSNull null]) {
        return @"—";
    }
    double number = [value doubleValue];
    if (number <= 0) {
        return @"—";
    }
    if (number < 1024.0) {
        return [NSString stringWithFormat:@"%lld o", (long long)number];
    }
    if (number < 1024.0 * 1024.0) {
        return [NSString stringWithFormat:@"%lld Ko", (long long)llround(number / 1024.0)];
    }
    if (number < 1024.0 * 1024.0 * 1024.0) {
        NSString *text = [NSString stringWithFormat:@"%.1f", number / (1024.0 * 1024.0)];
        return [[text stringByReplacingOccurrencesOfString:@"." withString:@","] stringByAppendingString:@" Mo"];
    }
    NSString *text = [NSString stringWithFormat:@"%.2f", number / (1024.0 * 1024.0 * 1024.0)];
    return [[text stringByReplacingOccurrencesOfString:@"." withString:@","] stringByAppendingString:@" Go"];
}

static NSDateFormatter *RSISOInputFormatter(void) {
    static NSDateFormatter *formatter = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        formatter = [[NSDateFormatter alloc] init];
        formatter.locale = [NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
        formatter.timeZone = [NSTimeZone timeZoneWithAbbreviation:@"UTC"];
        formatter.dateFormat = @"yyyy-MM-dd'T'HH:mm:ss";
    });
    return formatter;
}

static NSDateFormatter *RSFrenchOutputFormatter(void) {
    static NSDateFormatter *formatter = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        formatter = [[NSDateFormatter alloc] init];
        formatter.locale = [NSLocale localeWithLocaleIdentifier:@"fr_FR"];
        formatter.dateFormat = @"d MMM yyyy 'à' HH'h'mm";
    });
    return formatter;
}

static NSDate *RSParseISODate(NSString *iso) {
    if (![iso isKindOfClass:[NSString class]] || iso.length < 19) {
        return nil;
    }
    NSString *text = [iso stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (text.length < 19) {
        return nil;
    }
    // Drop fractional seconds and timezone suffix: the server emits UTC timestamps.
    text = [text substringToIndex:19];
    return [RSISOInputFormatter() dateFromString:text];
}

NSString *RSFormatDateISO(NSString *iso) {
    NSDate *date = RSParseISODate(iso);
    if (date == nil) {
        return @"";
    }
    return [RSFrenchOutputFormatter() stringFromDate:date];
}

NSString *RSYesNo(NSNumber *value) {
    if (![value isKindOfClass:[NSNumber class]]) {
        return @"Inconnu";
    }
    return value.boolValue ? @"Oui" : @"Non";
}

NSString *RSJobStatusLabel(NSString *status) {
    static NSDictionary<NSString *, NSString *> *labels = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        labels = @{
            @"queued": @"En attente",
            @"downloading": @"Téléchargement",
            @"verifying": @"Vérification",
            @"transferring": @"Transfert",
            @"installing": @"Installation",
            @"completed": @"Installé",
            @"transferred": @"Transféré",
            @"failed": @"Échec",
            @"cancelled": @"Annulé",
        };
    });
    if (status.length == 0) {
        return @"Inconnu";
    }
    return labels[status] ?: status;
}

NSString *RSProviderLongName(NSString *providerId) {
    if ([providerId isEqualToString:@"demo"]) {
        return @"Démo (hors ligne)";
    }
    if ([providerId isEqualToString:@"legacystore"]) {
        return @"Legacy Store";
    }
    if ([providerId isEqualToString:@"internetarchive"]) {
        return @"Internet Archive";
    }
    return providerId.length > 0 ? providerId : @"Fournisseur inconnu";
}

NSString *RSProviderShortName(NSString *providerId) {
    if ([providerId isEqualToString:@"demo"]) {
        return @"Démo";
    }
    return RSProviderLongName(providerId);
}

NSString *RSShortText(NSString *text, NSUInteger limit) {
    if (![text isKindOfClass:[NSString class]]) {
        return @"";
    }
    NSArray<NSString *> *parts = [text componentsSeparatedByCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    NSMutableArray<NSString *> *words = [NSMutableArray array];
    for (NSString *part in parts) {
        if (part.length > 0) {
            [words addObject:part];
        }
    }
    NSString *clean = [words componentsJoinedByString:@" "];
    if (limit > 1 && clean.length > limit) {
        return [[clean substringToIndex:limit - 1] stringByAppendingString:@"…"];
    }
    return clean;
}
