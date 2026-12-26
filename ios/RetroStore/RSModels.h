#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Defensive JSON helpers: every model tolerates missing keys and JSON null values.
FOUNDATION_EXPORT NSString * _Nullable RSStringOrNil(id _Nullable value);
FOUNDATION_EXPORT NSNumber * _Nullable RSNumberOrNil(id _Nullable value);
FOUNDATION_EXPORT NSNumber * _Nullable RSBoolOrNil(id _Nullable value);
FOUNDATION_EXPORT NSArray * _Nullable RSArrayOrNil(id _Nullable value);
FOUNDATION_EXPORT NSDictionary * _Nullable RSDictionaryOrNil(id _Nullable value);

/// YES for queued/downloading/verifying/transferring/installing.
FOUNDATION_EXPORT BOOL RSJobStatusIsActive(NSString * _Nullable status);
/// YES for completed/transferred/failed/cancelled.
FOUNDATION_EXPORT BOOL RSJobStatusIsTerminal(NSString * _Nullable status);

#pragma mark - Catalogue

@interface RSProviderInfo : NSObject
@property (nonatomic, copy) NSString *providerId;
@property (nonatomic, copy) NSString *name;
@property (nonatomic, copy) NSString *summary;
@property (nonatomic, copy) NSString *homepage;
@property (nonatomic, assign) BOOL offline;
@property (nonatomic, assign) BOOL bundled;
@property (nonatomic, assign) BOOL supportsCompatibilityFilter;
@property (nonatomic, copy) NSString *legalNote;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

@interface RSProviderList : NSObject
@property (nonatomic, copy) NSArray<RSProviderInfo *> *providers;
@property (nonatomic, copy) NSString *targetIos;
@property (nonatomic, copy) NSString *defaultDeviceModel;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

@interface RSAppRecord : NSObject
@property (nonatomic, copy) NSString *appId;
@property (nonatomic, copy) NSString *provider;
@property (nonatomic, copy) NSString *title;
@property (nonatomic, copy, nullable) NSString *developer;
@property (nonatomic, copy, nullable) NSString *bundleId;
@property (nonatomic, copy, nullable) NSString *version;
@property (nonatomic, copy) NSString *appDescription;
@property (nonatomic, copy, nullable) NSString *genre;
@property (nonatomic, copy) NSString *iconPath;
@property (nonatomic, copy) NSArray<NSString *> *screenshots;
@property (nonatomic, strong, nullable) NSNumber *size;
@property (nonatomic, copy, nullable) NSString *minIos;
@property (nonatomic, copy) NSArray<NSString *> *architectures;
/// @YES compatible, @NO incompatible, nil unknown.
@property (nonatomic, strong, nullable) NSNumber *compatible;
@property (nonatomic, copy, nullable) NSString *compatibilityNote;
@property (nonatomic, strong, nullable) NSNumber *installable;
@property (nonatomic, copy, nullable) NSString *sourceUrl;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
- (BOOL)isCompatible;
- (BOOL)isIncompatible;
- (BOOL)canInstall;
- (nullable NSURL *)sourceLinkURL;
@end

@interface RSSearchError : NSObject
@property (nonatomic, copy) NSString *provider;
@property (nonatomic, copy) NSString *code;
@property (nonatomic, copy) NSString *message;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

@interface RSSearchResponse : NSObject
@property (nonatomic, copy) NSString *query;
@property (nonatomic, copy) NSString *provider;
@property (nonatomic, assign) NSInteger page;
@property (nonatomic, assign) NSInteger perPage;
@property (nonatomic, assign) NSInteger total;
@property (nonatomic, assign) BOOL hasMore;
@property (nonatomic, copy) NSArray<RSAppRecord *> *results;
@property (nonatomic, copy) NSArray<RSSearchError *> *errors;
@property (nonatomic, copy) NSArray<NSString *> *notes;
@property (nonatomic, copy) NSArray<NSString *> *providersUsed;
@property (nonatomic, copy) NSString *targetIos;
@property (nonatomic, copy) NSString *deviceModel;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

#pragma mark - Jobs

@interface RSInspection : NSObject
@property (nonatomic, copy, nullable) NSString *bundleId;
@property (nonatomic, copy, nullable) NSString *name;
@property (nonatomic, copy, nullable) NSString *version;
@property (nonatomic, copy, nullable) NSString *build;
@property (nonatomic, copy, nullable) NSString *minIos;
@property (nonatomic, copy) NSArray<NSNumber *> *deviceFamily;
@property (nonatomic, copy) NSArray<NSString *> *architectures;
@property (nonatomic, copy, nullable) NSString *executable;
@property (nonatomic, assign) BOOL iconFound;
@property (nonatomic, strong, nullable) NSNumber *iconBytes;
@property (nonatomic, strong, nullable) NSNumber *fileSize;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
/// French one-line summary shown in the job cards, e.g. "architectures : armv7 · iOS min : 5.1.1".
- (NSString *)summaryText;
@end

@interface RSInstallResult : NSObject
@property (nonatomic, copy) NSString *status;
@property (nonatomic, copy) NSString *message;
@property (nonatomic, copy, nullable) NSString *remotePath;
@property (nonatomic, copy, nullable) NSString *deviceBackend;
@property (nonatomic, copy, nullable) NSString *deviceLabel;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

@interface RSJob : NSObject
@property (nonatomic, copy) NSString *jobId;
@property (nonatomic, copy) NSString *provider;
@property (nonatomic, copy) NSString *appId;
@property (nonatomic, copy) NSString *appTitle;
@property (nonatomic, copy, nullable) NSString *appVersion;
@property (nonatomic, copy) NSString *appIconPath;
@property (nonatomic, copy) NSString *status;
@property (nonatomic, assign) NSInteger progress;
@property (nonatomic, copy) NSString *message;
@property (nonatomic, copy, nullable) NSString *error;
@property (nonatomic, copy, nullable) NSString *errorCode;
@property (nonatomic, assign) BOOL cancelRequested;
@property (nonatomic, assign) BOOL cacheHit;
@property (nonatomic, assign) long long bytesDownloaded;
@property (nonatomic, strong, nullable) NSNumber *totalBytes;
@property (nonatomic, assign) long long bytesTransferred;
@property (nonatomic, strong, nullable) NSNumber *transferTotalBytes;
@property (nonatomic, copy, nullable) NSString *filename;
@property (nonatomic, strong, nullable) NSNumber *fileSize;
@property (nonatomic, strong, nullable) RSInspection *inspection;
@property (nonatomic, strong, nullable) RSInstallResult *result;
@property (nonatomic, copy) NSString *createdAt;
@property (nonatomic, copy) NSString *updatedAt;
@property (nonatomic, copy, nullable) NSString *startedAt;
@property (nonatomic, copy, nullable) NSString *finishedAt;
@property (nonatomic, assign) BOOL canCancel;
@property (nonatomic, assign) BOOL active;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
- (BOOL)canRetry;
@end

@interface RSJobList : NSObject
@property (nonatomic, copy) NSArray<RSJob *> *jobs;
@property (nonatomic, assign) NSInteger active;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

@interface RSInstallResponse : NSObject
@property (nonatomic, strong) RSJob *job;
@property (nonatomic, assign) BOOL deduplicated;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

#pragma mark - Device

@interface RSDeviceConfig : NSObject
@property (nonatomic, copy) NSString *backend;
@property (nonatomic, copy) NSString *host;
@property (nonatomic, assign) NSInteger port;
@property (nonatomic, copy) NSString *username;
@property (nonatomic, assign) BOOL hasPassword;
@property (nonatomic, copy) NSString *passwordNote;
@property (nonatomic, copy) NSString *defaultSshOptions;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

/// Request payload for PUT /api/device/config and POST /api/device/test.
/// The password is only part of `dictionaryRepresentation` when the user typed one.
@interface RSDeviceConfigPayload : NSObject
@property (nonatomic, copy) NSString *backend;
@property (nonatomic, copy) NSString *host;
@property (nonatomic, assign) NSInteger port;
@property (nonatomic, copy) NSString *username;
@property (nonatomic, copy, nullable) NSString *password;
- (NSDictionary *)dictionaryRepresentation;
- (instancetype)copy;
@end

@interface RSDeviceStatus : NSObject
@property (nonatomic, copy) NSString *backend;
@property (nonatomic, assign) BOOL connected;
@property (nonatomic, copy) NSString *state;
@property (nonatomic, copy) NSString *label;
@property (nonatomic, copy) NSString *message;
@property (nonatomic, copy, nullable) NSString *errorCode;
@property (nonatomic, copy, nullable) NSString *arch;
@property (nonatomic, copy, nullable) NSString *iosVersion;
@property (nonatomic, strong, nullable) NSNumber *jailbreak;
@property (nonatomic, strong, nullable) NSNumber *cydia;
@property (nonatomic, strong, nullable) NSNumber *filza;
@property (nonatomic, strong, nullable) NSNumber *ipainstaller;
@property (nonatomic, copy, nullable) NSString *ipainstallerPath;
@property (nonatomic, strong, nullable) NSNumber *appsync;
@property (nonatomic, strong, nullable) NSNumber *freeBytes;
@property (nonatomic, strong, nullable) NSNumber *docsWritable;
@property (nonatomic, copy, nullable) NSString *checkedAt;
@property (nonatomic, copy) NSArray<NSString *> *notes;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
- (BOOL)isReachableState;
@end

@interface RSHealth : NSObject
@property (nonatomic, copy) NSString *status;
@property (nonatomic, copy) NSString *name;
@property (nonatomic, copy) NSString *version;
@property (nonatomic, copy) NSString *time;
@property (nonatomic, copy) NSArray<NSString *> *providers;
@property (nonatomic, assign) NSInteger activeJobs;
@property (nonatomic, copy) NSString *deviceBackend;
@property (nonatomic, copy) NSString *targetIos;
- (instancetype)initWithDictionary:(NSDictionary *)dict;
@end

NS_ASSUME_NONNULL_END
