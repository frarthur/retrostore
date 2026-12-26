#import <Foundation/Foundation.h>
#import "RSModels.h"

NS_ASSUME_NONNULL_BEGIN

/// Error domain for RetroStore API failures. `code` is the HTTP status for HTTP errors,
/// or one of the negative RSErrorCode values below. `localizedDescription` is French.
extern NSString * const RSErrorDomain;
extern const NSInteger RSErrorCodeNetwork;
extern const NSInteger RSErrorCodeInvalidResponse;
extern const NSInteger RSErrorCodeInvalidServerURL;

/// Thin NSURLSession JSON client matching the RetroStore FastAPI routes exactly.
/// All completions are called on the main thread.
@interface RSAPIClient : NSObject

+ (instancetype)sharedClient;

/// Resolves an API path such as `/api/apps/demo/pixel-quest/icon` against the saved server URL.
- (nullable NSURL *)imageURLForPath:(nullable NSString *)path;

- (void)healthForServerURLString:(NSString *)serverURLString
                      completion:(void (^)(RSHealth * _Nullable health, NSError * _Nullable error))completion;
- (void)healthWithCompletion:(void (^)(RSHealth * _Nullable health, NSError * _Nullable error))completion;
- (void)providersWithCompletion:(void (^)(RSProviderList * _Nullable list, NSError * _Nullable error))completion;

- (void)searchWithQuery:(NSString *)query
               provider:(NSString *)provider
                   page:(NSInteger)page
                perPage:(NSInteger)perPage
             compatible:(BOOL)compatible
             completion:(void (^)(RSSearchResponse * _Nullable response, NSError * _Nullable error))completion;
- (void)appDetailForProvider:(NSString *)provider
                       appId:(NSString *)appId
                  completion:(void (^)(RSAppRecord * _Nullable record, NSError * _Nullable error))completion;

- (void)installProvider:(NSString *)provider
                  appId:(NSString *)appId
             completion:(void (^)(RSInstallResponse * _Nullable response, NSError * _Nullable error))completion;

- (void)jobsWithLimit:(NSInteger)limit
           completion:(void (^)(RSJobList * _Nullable list, NSError * _Nullable error))completion;
- (void)jobWithId:(NSString *)jobId
       completion:(void (^)(RSJob * _Nullable job, NSError * _Nullable error))completion;
- (void)cancelJobWithId:(NSString *)jobId
             completion:(void (^)(RSJob * _Nullable job, NSError * _Nullable error))completion;

- (void)deviceConfigWithCompletion:(void (^)(RSDeviceConfig * _Nullable config, NSError * _Nullable error))completion;
- (void)updateDeviceConfig:(RSDeviceConfigPayload *)payload
                completion:(void (^)(RSDeviceConfig * _Nullable config, NSError * _Nullable error))completion;
- (void)deviceStatusWithRefresh:(BOOL)refresh
                     completion:(void (^)(RSDeviceStatus * _Nullable status, NSError * _Nullable error))completion;
- (void)testDeviceConfig:(RSDeviceConfigPayload *)payload
              completion:(void (^)(RSDeviceStatus * _Nullable status, NSError * _Nullable error))completion;

@end

NS_ASSUME_NONNULL_END
