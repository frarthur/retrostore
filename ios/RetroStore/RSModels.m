#import "RSModels.h"

static id RSRawValue(NSDictionary *dict, NSString *key) {
    if (![dict isKindOfClass:[NSDictionary class]]) {
        return nil;
    }
    id value = dict[key];
    if (value == nil || value == (id)[NSNull null]) {
        return nil;
    }
    return value;
}

NSString *RSStringOrNil(id value) {
    if ([value isKindOfClass:[NSString class]]) {
        return value;
    }
    if ([value isKindOfClass:[NSNumber class]]) {
        return [value stringValue];
    }
    return nil;
}

NSNumber *RSNumberOrNil(id value) {
    if ([value isKindOfClass:[NSNumber class]]) {
        return value;
    }
    if ([value isKindOfClass:[NSString class]]) {
        NSNumberFormatter *formatter = [[NSNumberFormatter alloc] init];
        formatter.locale = [NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
        NSNumber *parsed = [formatter numberFromString:value];
        return parsed;
    }
    return nil;
}

NSNumber *RSBoolOrNil(id value) {
    if ([value isKindOfClass:[NSNumber class]]) {
        return @([value boolValue]);
    }
    if ([value isKindOfClass:[NSString class]]) {
        NSString *lower = [value lowercaseString];
        if ([lower isEqualToString:@"true"] || [lower isEqualToString:@"1"] || [lower isEqualToString:@"yes"]) {
            return @YES;
        }
        if ([lower isEqualToString:@"false"] || [lower isEqualToString:@"0"] || [lower isEqualToString:@"no"]) {
            return @NO;
        }
    }
    return nil;
}

NSArray *RSArrayOrNil(id value) {
    if ([value isKindOfClass:[NSArray class]]) {
        return value;
    }
    return nil;
}

NSDictionary *RSDictionaryOrNil(id value) {
    if ([value isKindOfClass:[NSDictionary class]]) {
        return value;
    }
    return nil;
}

BOOL RSJobStatusIsActive(NSString *status) {
    return [status isEqualToString:@"queued"] || [status isEqualToString:@"downloading"] ||
           [status isEqualToString:@"verifying"] || [status isEqualToString:@"transferring"] ||
           [status isEqualToString:@"installing"];
}

BOOL RSJobStatusIsTerminal(NSString *status) {
    return [status isEqualToString:@"completed"] || [status isEqualToString:@"transferred"] ||
           [status isEqualToString:@"failed"] || [status isEqualToString:@"cancelled"];
}

static NSArray<NSString *> *RSStringArray(id value) {
    NSArray *raw = RSArrayOrNil(value);
    NSMutableArray<NSString *> *out = [NSMutableArray array];
    for (id item in raw) {
        NSString *text = RSStringOrNil(item);
        if (text.length > 0) {
            [out addObject:text];
        }
    }
    return out;
}

static NSString *RSString(id value, NSString *fallback) {
    NSString *text = RSStringOrNil(value);
    return text.length > 0 ? text : fallback;
}

#pragma mark - Catalogue

@implementation RSProviderInfo
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _providerId = [RSString(RSRawValue(dict, @"id"), @"") copy];
        _name = [RSString(RSRawValue(dict, @"name"), _providerId) copy];
        _summary = [RSString(RSRawValue(dict, @"description"), @"") copy];
        _homepage = [RSString(RSRawValue(dict, @"homepage"), @"") copy];
        _offline = [RSRawValue(dict, @"offline") boolValue];
        _bundled = [RSRawValue(dict, @"bundled") boolValue];
        NSNumber *supports = RSBoolOrNil(RSRawValue(dict, @"supports_compatibility_filter"));
        _supportsCompatibilityFilter = supports != nil ? supports.boolValue : YES;
        _legalNote = [RSString(RSRawValue(dict, @"legal_note"), @"") copy];
    }
    return self;
}
@end

@implementation RSProviderList
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        NSMutableArray<RSProviderInfo *> *items = [NSMutableArray array];
        for (id raw in RSArrayOrNil(RSRawValue(dict, @"providers"))) {
            NSDictionary *item = RSDictionaryOrNil(raw);
            if (item != nil) {
                RSProviderInfo *info = [[RSProviderInfo alloc] initWithDictionary:item];
                if (info.providerId.length > 0) {
                    [items addObject:info];
                }
            }
        }
        _providers = [items copy];
        _targetIos = [RSString(RSRawValue(dict, @"target_ios"), @"9.3.5") copy];
        _defaultDeviceModel = [RSString(RSRawValue(dict, @"default_device_model"), @"iPad2,5") copy];
    }
    return self;
}
@end

@implementation RSAppRecord
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _appId = [RSString(RSRawValue(dict, @"id"), @"") copy];
        _provider = [RSString(RSRawValue(dict, @"provider"), @"") copy];
        _title = [RSString(RSRawValue(dict, @"title"), @"Sans titre") copy];
        _developer = [RSStringOrNil(RSRawValue(dict, @"developer")) copy];
        _bundleId = [RSStringOrNil(RSRawValue(dict, @"bundle_id")) copy];
        _version = [RSStringOrNil(RSRawValue(dict, @"version")) copy];
        _appDescription = [RSString(RSRawValue(dict, @"description"), @"") copy];
        _genre = [RSStringOrNil(RSRawValue(dict, @"genre")) copy];
        _iconPath = [RSString(RSRawValue(dict, @"icon_url"), @"") copy];
        _screenshots = [RSStringArray(RSRawValue(dict, @"screenshots")) copy];
        _size = RSNumberOrNil(RSRawValue(dict, @"size"));
        _minIos = [RSStringOrNil(RSRawValue(dict, @"min_ios")) copy];
        _architectures = [RSStringArray(RSRawValue(dict, @"architectures")) copy];
        _compatible = RSBoolOrNil(RSRawValue(dict, @"compatible"));
        _compatibilityNote = [RSStringOrNil(RSRawValue(dict, @"compatibility_note")) copy];
        _installable = RSBoolOrNil(RSRawValue(dict, @"installable"));
        _sourceUrl = [RSStringOrNil(RSRawValue(dict, @"source_url")) copy];
    }
    return self;
}

- (BOOL)isCompatible {
    return self.compatible != nil && self.compatible.boolValue;
}

- (BOOL)isIncompatible {
    return self.compatible != nil && !self.compatible.boolValue;
}

- (BOOL)canInstall {
    if (self.compatible != nil && !self.compatible.boolValue) {
        return NO;
    }
    if (self.installable != nil && !self.installable.boolValue) {
        return NO;
    }
    return YES;
}

- (NSURL *)sourceLinkURL {
    if (self.sourceUrl.length == 0) {
        return nil;
    }
    NSString *lower = [self.sourceUrl lowercaseString];
    if (!([lower hasPrefix:@"http://"] || [lower hasPrefix:@"https://"])) {
        return nil;
    }
    return [NSURL URLWithString:self.sourceUrl];
}
@end

@implementation RSSearchError
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _provider = [RSString(RSRawValue(dict, @"provider"), @"") copy];
        _code = [RSString(RSRawValue(dict, @"code"), @"") copy];
        _message = [RSString(RSRawValue(dict, @"message"), @"") copy];
    }
    return self;
}
@end

@implementation RSSearchResponse
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _query = [RSString(RSRawValue(dict, @"query"), @"") copy];
        _provider = [RSString(RSRawValue(dict, @"provider"), @"all") copy];
        _page = [RSNumberOrNil(RSRawValue(dict, @"page")) integerValue] ?: 1;
        _perPage = [RSNumberOrNil(RSRawValue(dict, @"per_page")) integerValue] ?: 12;
        _total = [RSNumberOrNil(RSRawValue(dict, @"total")) integerValue];
        _hasMore = [RSRawValue(dict, @"has_more") boolValue];
        NSMutableArray<RSAppRecord *> *results = [NSMutableArray array];
        for (id raw in RSArrayOrNil(RSRawValue(dict, @"results"))) {
            NSDictionary *item = RSDictionaryOrNil(raw);
            if (item != nil) {
                [results addObject:[[RSAppRecord alloc] initWithDictionary:item]];
            }
        }
        _results = [results copy];
        NSMutableArray<RSSearchError *> *errors = [NSMutableArray array];
        for (id raw in RSArrayOrNil(RSRawValue(dict, @"errors"))) {
            NSDictionary *item = RSDictionaryOrNil(raw);
            if (item != nil) {
                [errors addObject:[[RSSearchError alloc] initWithDictionary:item]];
            }
        }
        _errors = [errors copy];
        _notes = [RSStringArray(RSRawValue(dict, @"notes")) copy];
        _providersUsed = [RSStringArray(RSRawValue(dict, @"providers_used")) copy];
        _targetIos = [RSString(RSRawValue(dict, @"target_ios"), @"9.3.5") copy];
        _deviceModel = [RSString(RSRawValue(dict, @"device_model"), @"iPad2,5") copy];
    }
    return self;
}
@end

#pragma mark - Jobs

@implementation RSInspection
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _bundleId = [RSStringOrNil(RSRawValue(dict, @"bundle_id")) copy];
        _name = [RSStringOrNil(RSRawValue(dict, @"name")) copy];
        _version = [RSStringOrNil(RSRawValue(dict, @"version")) copy];
        _build = [RSStringOrNil(RSRawValue(dict, @"build")) copy];
        _minIos = [RSStringOrNil(RSRawValue(dict, @"min_ios")) copy];
        NSMutableArray<NSNumber *> *family = [NSMutableArray array];
        for (id raw in RSArrayOrNil(RSRawValue(dict, @"device_family"))) {
            NSNumber *number = RSNumberOrNil(raw);
            if (number != nil) {
                [family addObject:number];
            }
        }
        _deviceFamily = [family copy];
        _architectures = [RSStringArray(RSRawValue(dict, @"architectures")) copy];
        _executable = [RSStringOrNil(RSRawValue(dict, @"executable")) copy];
        _iconFound = [RSRawValue(dict, @"icon_found") boolValue];
        _iconBytes = RSNumberOrNil(RSRawValue(dict, @"icon_bytes"));
        _fileSize = RSNumberOrNil(RSRawValue(dict, @"file_size"));
    }
    return self;
}

- (NSString *)summaryText {
    NSMutableArray<NSString *> *bits = [NSMutableArray array];
    if (self.architectures.count > 0) {
        [bits addObject:[NSString stringWithFormat:@"architectures : %@", [self.architectures componentsJoinedByString:@", "]]];
    } else {
        [bits addObject:@"architectures : aucune détectée"];
    }
    if (self.minIos.length > 0) {
        [bits addObject:[NSString stringWithFormat:@"iOS min : %@", self.minIos]];
    }
    if (self.bundleId.length > 0) {
        [bits addObject:[NSString stringWithFormat:@"bundle : %@", self.bundleId]];
    }
    if (self.version.length > 0) {
        [bits addObject:[NSString stringWithFormat:@"version : %@", self.version]];
    }
    [bits addObject:self.iconFound ? @"icône extraite" : @"icône non trouvée"];
    return [@"Analyse IPA : " stringByAppendingString:[bits componentsJoinedByString:@" · "]];
}
@end

@implementation RSInstallResult
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _status = [RSString(RSRawValue(dict, @"status"), @"") copy];
        _message = [RSString(RSRawValue(dict, @"message"), @"") copy];
        _remotePath = [RSStringOrNil(RSRawValue(dict, @"remote_path")) copy];
        _deviceBackend = [RSStringOrNil(RSRawValue(dict, @"device_backend")) copy];
        _deviceLabel = [RSStringOrNil(RSRawValue(dict, @"device_label")) copy];
    }
    return self;
}
@end

@implementation RSJob
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _jobId = [RSString(RSRawValue(dict, @"job_id"), @"") copy];
        _provider = [RSString(RSRawValue(dict, @"provider"), @"") copy];
        _appId = [RSString(RSRawValue(dict, @"app_id"), @"") copy];
        _appTitle = [RSString(RSRawValue(dict, @"app_title"), @"Application") copy];
        _appVersion = [RSStringOrNil(RSRawValue(dict, @"app_version")) copy];
        _appIconPath = [RSString(RSRawValue(dict, @"app_icon_url"), @"") copy];
        _status = [RSString(RSRawValue(dict, @"status"), @"queued") copy];
        _progress = MAX(0, MIN(100, [RSNumberOrNil(RSRawValue(dict, @"progress")) integerValue]));
        _message = [RSString(RSRawValue(dict, @"message"), @"") copy];
        _error = [RSStringOrNil(RSRawValue(dict, @"error")) copy];
        _errorCode = [RSStringOrNil(RSRawValue(dict, @"error_code")) copy];
        _cancelRequested = [RSRawValue(dict, @"cancel_requested") boolValue];
        _cacheHit = [RSRawValue(dict, @"cache_hit") boolValue];
        _bytesDownloaded = [RSNumberOrNil(RSRawValue(dict, @"bytes_downloaded")) longLongValue];
        _totalBytes = RSNumberOrNil(RSRawValue(dict, @"total_bytes"));
        _bytesTransferred = [RSNumberOrNil(RSRawValue(dict, @"bytes_transferred")) longLongValue];
        _transferTotalBytes = RSNumberOrNil(RSRawValue(dict, @"transfer_total_bytes"));
        _filename = [RSStringOrNil(RSRawValue(dict, @"filename")) copy];
        _fileSize = RSNumberOrNil(RSRawValue(dict, @"file_size"));
        NSDictionary *inspection = RSDictionaryOrNil(RSRawValue(dict, @"inspection"));
        _inspection = inspection != nil ? [[RSInspection alloc] initWithDictionary:inspection] : nil;
        NSDictionary *result = RSDictionaryOrNil(RSRawValue(dict, @"result"));
        _result = result != nil ? [[RSInstallResult alloc] initWithDictionary:result] : nil;
        _createdAt = [RSString(RSRawValue(dict, @"created_at"), @"") copy];
        _updatedAt = [RSString(RSRawValue(dict, @"updated_at"), @"") copy];
        _startedAt = [RSStringOrNil(RSRawValue(dict, @"started_at")) copy];
        _finishedAt = [RSStringOrNil(RSRawValue(dict, @"finished_at")) copy];

        NSNumber *canCancel = RSBoolOrNil(RSRawValue(dict, @"can_cancel"));
        NSNumber *active = RSBoolOrNil(RSRawValue(dict, @"active"));
        _active = active != nil ? active.boolValue : RSJobStatusIsActive(_status);
        _canCancel = canCancel != nil ? canCancel.boolValue : (_active && !_cancelRequested);
    }
    return self;
}

- (BOOL)canRetry {
    if ([self.status isEqualToString:@"cancelled"]) {
        return YES;
    }
    if ([self.status isEqualToString:@"failed"] && ![self.errorCode isEqualToString:@"incompatible_ipa"]) {
        return YES;
    }
    return NO;
}
@end

@implementation RSJobList
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        NSMutableArray<RSJob *> *jobs = [NSMutableArray array];
        for (id raw in RSArrayOrNil(RSRawValue(dict, @"jobs"))) {
            NSDictionary *item = RSDictionaryOrNil(raw);
            if (item != nil) {
                RSJob *job = [[RSJob alloc] initWithDictionary:item];
                if (job.jobId.length > 0) {
                    [jobs addObject:job];
                }
            }
        }
        _jobs = [jobs copy];
        _active = MAX(0, [RSNumberOrNil(RSRawValue(dict, @"active")) integerValue]);
    }
    return self;
}
@end

@implementation RSInstallResponse
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        NSDictionary *jobDict = RSDictionaryOrNil(RSRawValue(dict, @"job"));
        _job = [[RSJob alloc] initWithDictionary:jobDict ?: @{}];
        _deduplicated = [RSRawValue(dict, @"deduplicated") boolValue];
    }
    return self;
}
@end

#pragma mark - Device

@implementation RSDeviceConfig
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _backend = [RSString(RSRawValue(dict, @"backend"), @"mock") copy];
        _host = [RSString(RSRawValue(dict, @"host"), @"") copy];
        NSNumber *port = RSNumberOrNil(RSRawValue(dict, @"port"));
        _port = port != nil && port.integerValue > 0 ? port.integerValue : 22;
        _username = [RSString(RSRawValue(dict, @"username"), @"root") copy];
        _hasPassword = [RSRawValue(dict, @"has_password") boolValue];
        _passwordNote = [RSString(RSRawValue(dict, @"password_note"), @"") copy];
        _defaultSshOptions = [RSString(RSRawValue(dict, @"default_ssh_options"), @"") copy];
    }
    return self;
}
@end

@implementation RSDeviceConfigPayload
- (NSDictionary *)dictionaryRepresentation {
    NSMutableDictionary *dict = [NSMutableDictionary dictionary];
    dict[@"backend"] = self.backend.length > 0 ? self.backend : @"mock";
    dict[@"host"] = self.host ?: @"";
    dict[@"port"] = @(self.port);
    dict[@"username"] = self.username.length > 0 ? self.username : @"root";
    if (self.password.length > 0) {
        // Only sent when the user typed a new password; never logged or persisted client-side.
        dict[@"password"] = self.password;
    }
    return [dict copy];
}

- (instancetype)copy {
    RSDeviceConfigPayload *other = [[RSDeviceConfigPayload alloc] init];
    other.backend = self.backend;
    other.host = self.host;
    other.port = self.port;
    other.username = self.username;
    other.password = self.password;
    return other;
}
@end

@implementation RSDeviceStatus
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _backend = [RSString(RSRawValue(dict, @"backend"), @"mock") copy];
        _connected = [RSRawValue(dict, @"connected") boolValue];
        _state = [RSString(RSRawValue(dict, @"state"), @"unknown") copy];
        _label = [RSString(RSRawValue(dict, @"label"), @"État inconnu") copy];
        _message = [RSString(RSRawValue(dict, @"message"), @"") copy];
        _errorCode = [RSStringOrNil(RSRawValue(dict, @"error_code")) copy];
        _arch = [RSStringOrNil(RSRawValue(dict, @"arch")) copy];
        _iosVersion = [RSStringOrNil(RSRawValue(dict, @"ios_version")) copy];
        _jailbreak = RSBoolOrNil(RSRawValue(dict, @"jailbreak"));
        _cydia = RSBoolOrNil(RSRawValue(dict, @"cydia"));
        _filza = RSBoolOrNil(RSRawValue(dict, @"filza"));
        _ipainstaller = RSBoolOrNil(RSRawValue(dict, @"ipainstaller"));
        _ipainstallerPath = [RSStringOrNil(RSRawValue(dict, @"ipainstaller_path")) copy];
        _appsync = RSBoolOrNil(RSRawValue(dict, @"appsync"));
        _freeBytes = RSNumberOrNil(RSRawValue(dict, @"free_bytes"));
        _docsWritable = RSBoolOrNil(RSRawValue(dict, @"docs_writable"));
        _checkedAt = [RSStringOrNil(RSRawValue(dict, @"checked_at")) copy];
        _notes = [RSStringArray(RSRawValue(dict, @"notes")) copy];
    }
    return self;
}

- (BOOL)isReachableState {
    return [self.state isEqualToString:@"ready"] || [self.state isEqualToString:@"transferred_only"];
}
@end

@implementation RSHealth
- (instancetype)initWithDictionary:(NSDictionary *)dict {
    self = [super init];
    if (self) {
        _status = [RSString(RSRawValue(dict, @"status"), @"ok") copy];
        _name = [RSString(RSRawValue(dict, @"name"), @"RetroStore") copy];
        _version = [RSString(RSRawValue(dict, @"version"), @"") copy];
        _time = [RSString(RSRawValue(dict, @"time"), @"") copy];
        _providers = [RSStringArray(RSRawValue(dict, @"providers")) copy];
        _activeJobs = [RSNumberOrNil(RSRawValue(dict, @"active_jobs")) integerValue];
        _deviceBackend = [RSString(RSRawValue(dict, @"device_backend"), @"") copy];
        _targetIos = [RSString(RSRawValue(dict, @"target_ios"), @"9.3.5") copy];
    }
    return self;
}
@end
