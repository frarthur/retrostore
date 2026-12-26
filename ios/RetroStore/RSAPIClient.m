#import "RSAPIClient.h"
#import "RSSettings.h"
#import "RSURLBuilder.h"

NSString * const RSErrorDomain = @"com.frarthur.retrostore.api";
const NSInteger RSErrorCodeNetwork = -1;
const NSInteger RSErrorCodeInvalidResponse = -2;
const NSInteger RSErrorCodeInvalidServerURL = -3;

static NSError *RSMakeError(NSInteger code, NSString *message) {
    return [NSError errorWithDomain:RSErrorDomain
                               code:code
                           userInfo:@{NSLocalizedDescriptionKey: message ?: @"Erreur inconnue."}];
}

static NSString *RSUnreachableMessage(void) {
    return @"Le serveur RetroStore ne répond pas. Vérifie le Wi-Fi et que le serveur est lancé.";
}

static NSString *RSNetworkErrorMessage(NSError *error) {
    if (![error.domain isEqualToString:NSURLErrorDomain]) {
        return error.localizedDescription ?: RSUnreachableMessage();
    }
    switch (error.code) {
        case NSURLErrorTimedOut:
            return @"Le serveur RetroStore met trop de temps à répondre. Vérifie le Wi-Fi puis réessaie.";
        case NSURLErrorCancelled:
            return @"Requête annulée.";
        case NSURLErrorUnsupportedURL:
        case NSURLErrorBadURL:
            return @"Adresse du serveur invalide.";
        default:
            return RSUnreachableMessage();
    }
}

static NSString *RSDetailMessage(id json, NSInteger status) {
    if ([json isKindOfClass:[NSDictionary class]]) {
        id detail = json[@"detail"];
        if ([detail isKindOfClass:[NSString class]] && [detail length] > 0) {
            return detail;
        }
        if ([detail isKindOfClass:[NSArray class]] && [detail count] > 0) {
            id first = detail[0];
            if ([first isKindOfClass:[NSDictionary class]]) {
                id msg = first[@"msg"];
                if ([msg isKindOfClass:[NSString class]] && [msg length] > 0) {
                    return [NSString stringWithFormat:@"Requête invalide : %@", msg];
                }
            }
        }
    }
    return [NSString stringWithFormat:@"Erreur du serveur (HTTP %ld).", (long)status];
}

@interface RSAPIClient ()
@property (nonatomic, strong) NSURLSession *session;
@end

@implementation RSAPIClient

+ (instancetype)sharedClient {
    static RSAPIClient *instance = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        instance = [[RSAPIClient alloc] init];
    });
    return instance;
}

- (instancetype)init {
    self = [super init];
    if (self) {
        NSURLSessionConfiguration *configuration = [NSURLSessionConfiguration defaultSessionConfiguration];
        configuration.HTTPMaximumConnectionsPerHost = 4;
        configuration.requestCachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
        configuration.URLCache = nil;
        configuration.HTTPShouldSetCookies = NO;
        configuration.HTTPCookieAcceptPolicy = NSHTTPCookieAcceptPolicyNever;
        configuration.timeoutIntervalForRequest = 25.0;
        configuration.timeoutIntervalForResource = 45.0;
        _session = [NSURLSession sessionWithConfiguration:configuration];
    }
    return self;
}

- (NSURL *)imageURLForPath:(NSString *)path {
    if (path.length == 0) {
        return nil;
    }
    NSString *lower = [path lowercaseString];
    if ([lower hasPrefix:@"http://"] || [lower hasPrefix:@"https://"]) {
        return [NSURL URLWithString:path];
    }
    NSString *base = [RSSettings sharedSettings].serverURLString;
    NSString *relative = [path hasPrefix:@"/"] ? path : [@"/" stringByAppendingString:path];
    return [NSURL URLWithString:[base stringByAppendingString:relative]];
}

- (void)requestMethod:(NSString *)method
            baseURL:(NSString *)baseURLString
                 path:(NSString *)path
           queryPairs:(nullable NSArray<NSArray<NSString *> *> *)queryPairs
                 body:(nullable id)body
              timeout:(NSTimeInterval)timeout
           completion:(void (^)(id _Nullable json, NSError * _Nullable error))completion {
    NSString *urlString = RSBuildURLString(baseURLString, path, queryPairs);
    if (urlString.length == 0) {
        dispatch_async(dispatch_get_main_queue(), ^{
            completion(nil, RSMakeError(RSErrorCodeInvalidServerURL, @"Adresse du serveur invalide. Ouvre les réglages du serveur."));
        });
        return;
    }
    NSURL *url = [NSURL URLWithString:urlString];
    if (url == nil) {
        dispatch_async(dispatch_get_main_queue(), ^{
            completion(nil, RSMakeError(RSErrorCodeInvalidServerURL, @"Adresse du serveur invalide. Ouvre les réglages du serveur."));
        });
        return;
    }

    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url
                                                           cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                       timeoutInterval:timeout];
    request.HTTPMethod = method;
    request.HTTPShouldHandleCookies = NO;
    [request setValue:@"application/json" forHTTPHeaderField:@"Accept"];
    [request setValue:@"RetroStore-iOS/0.2.0" forHTTPHeaderField:@"User-Agent"];
    if (body != nil) {
        NSError *jsonError = nil;
        NSData *data = [NSJSONSerialization dataWithJSONObject:body options:0 error:&jsonError];
        if (data == nil) {
            dispatch_async(dispatch_get_main_queue(), ^{
                completion(nil, RSMakeError(RSErrorCodeInvalidResponse, @"Requête invalide."));
            });
            return;
        }
        request.HTTPBody = data;
        [request setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
    }

    NSURLSessionDataTask *task = [self.session dataTaskWithRequest:request completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
        id json = nil;
        NSError *resultError = nil;
        if (error != nil) {
            resultError = RSMakeError(RSErrorCodeNetwork, RSNetworkErrorMessage(error));
        } else {
            NSInteger status = [response isKindOfClass:[NSHTTPURLResponse class]] ? [(NSHTTPURLResponse *)response statusCode] : 0;
            if (data.length > 0) {
                json = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
            }
            if (status >= 200 && status < 300) {
                if (data.length > 0 && json == nil) {
                    resultError = RSMakeError(RSErrorCodeInvalidResponse, @"Réponse invalide du serveur RetroStore.");
                }
            } else {
                resultError = RSMakeError(status > 0 ? status : RSErrorCodeInvalidResponse, RSDetailMessage(json, status));
            }
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            completion(json, resultError);
        });
    }];
    [task resume];
}

#pragma mark - Typed helpers

- (void)requestJSONObjectMethod:(NSString *)method
                           path:(NSString *)path
                     queryPairs:(nullable NSArray<NSArray<NSString *> *> *)queryPairs
                           body:(nullable id)body
                        timeout:(NSTimeInterval)timeout
                     completion:(void (^)(NSDictionary * _Nullable dict, NSError * _Nullable error))completion {
    [self requestMethod:method
                baseURL:[RSSettings sharedSettings].serverURLString
                   path:path
             queryPairs:queryPairs
                   body:body
                timeout:timeout
             completion:^(id json, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        if (![json isKindOfClass:[NSDictionary class]]) {
            completion(nil, RSMakeError(RSErrorCodeInvalidResponse, @"Réponse invalide du serveur RetroStore."));
            return;
        }
        completion(json, nil);
    }];
}

#pragma mark - Health / providers

- (void)healthForServerURLString:(NSString *)serverURLString
                      completion:(void (^)(RSHealth * _Nullable, NSError * _Nullable))completion {
    [self requestMethod:@"GET"
                baseURL:serverURLString
                   path:@"/api/health"
             queryPairs:nil
                   body:nil
                timeout:10.0
             completion:^(id json, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        if (![json isKindOfClass:[NSDictionary class]]) {
            completion(nil, RSMakeError(RSErrorCodeInvalidResponse, @"Réponse invalide du serveur RetroStore."));
            return;
        }
        RSHealth *health = [[RSHealth alloc] initWithDictionary:json];
        if (health.version.length == 0) {
            // A non-RetroStore HTTP server might answer 200 with unrelated HTML/JSON.
            completion(nil, RSMakeError(RSErrorCodeInvalidResponse,
                                        @"Ce serveur ne semble pas être RetroStore. Vérifie l'adresse et le port."));
            return;
        }
        completion(health, nil);
    }];
}

- (void)healthWithCompletion:(void (^)(RSHealth * _Nullable, NSError * _Nullable))completion {
    [self healthForServerURLString:[RSSettings sharedSettings].serverURLString completion:completion];
}

- (void)providersWithCompletion:(void (^)(RSProviderList * _Nullable, NSError * _Nullable))completion {
    [self requestJSONObjectMethod:@"GET" path:@"/api/providers" queryPairs:nil body:nil timeout:12.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        completion([[RSProviderList alloc] initWithDictionary:dict], nil);
    }];
}

#pragma mark - Search / detail

- (void)searchWithQuery:(NSString *)query
               provider:(NSString *)provider
                   page:(NSInteger)page
                perPage:(NSInteger)perPage
             compatible:(BOOL)compatible
             completion:(void (^)(RSSearchResponse * _Nullable, NSError * _Nullable))completion {
    NSArray *pairs = @[
        @[@"q", query ?: @""],
        @[@"provider", provider.length > 0 ? provider : @"all"],
        @[@"page", [NSString stringWithFormat:@"%ld", (long)MAX(1, page)]],
        @[@"per_page", [NSString stringWithFormat:@"%ld", (long)perPage]],
        @[@"compatible", compatible ? @"1" : @"0"],
    ];
    [self requestJSONObjectMethod:@"GET" path:@"/api/search" queryPairs:pairs body:nil timeout:35.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        completion([[RSSearchResponse alloc] initWithDictionary:dict], nil);
    }];
}

- (void)appDetailForProvider:(NSString *)provider
                       appId:(NSString *)appId
                  completion:(void (^)(RSAppRecord * _Nullable, NSError * _Nullable))completion {
    NSString *path = [NSString stringWithFormat:@"/api/apps/%@/%@", RSPercentEncode(provider), RSPercentEncode(appId)];
    [self requestJSONObjectMethod:@"GET" path:path queryPairs:nil body:nil timeout:30.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        completion([[RSAppRecord alloc] initWithDictionary:dict], nil);
    }];
}

#pragma mark - Install / jobs

- (void)installProvider:(NSString *)provider
                  appId:(NSString *)appId
             completion:(void (^)(RSInstallResponse * _Nullable, NSError * _Nullable))completion {
    NSDictionary *body = @{@"provider": provider ?: @"", @"app_id": appId ?: @""};
    [self requestJSONObjectMethod:@"POST" path:@"/api/install" queryPairs:nil body:body timeout:40.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        RSInstallResponse *response = [[RSInstallResponse alloc] initWithDictionary:dict];
        if (response.job.jobId.length == 0) {
            completion(nil, RSMakeError(RSErrorCodeInvalidResponse, @"Réponse d'installation invalide."));
            return;
        }
        completion(response, nil);
    }];
}

- (void)jobsWithLimit:(NSInteger)limit completion:(void (^)(RSJobList * _Nullable, NSError * _Nullable))completion {
    NSInteger clamped = MAX(1, MIN(200, limit));
    NSArray *pairs = @[@[@"limit", [NSString stringWithFormat:@"%ld", (long)clamped]]];
    [self requestJSONObjectMethod:@"GET" path:@"/api/jobs" queryPairs:pairs body:nil timeout:15.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        completion([[RSJobList alloc] initWithDictionary:dict], nil);
    }];
}

- (void)jobWithId:(NSString *)jobId completion:(void (^)(RSJob * _Nullable, NSError * _Nullable))completion {
    NSString *path = [NSString stringWithFormat:@"/api/jobs/%@", RSPercentEncode(jobId)];
    [self requestJSONObjectMethod:@"GET" path:path queryPairs:nil body:nil timeout:15.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        RSJob *job = [[RSJob alloc] initWithDictionary:dict];
        if (job.jobId.length == 0) {
            completion(nil, RSMakeError(RSErrorCodeInvalidResponse, @"Réponse de tâche invalide."));
            return;
        }
        completion(job, nil);
    }];
}

- (void)cancelJobWithId:(NSString *)jobId completion:(void (^)(RSJob * _Nullable, NSError * _Nullable))completion {
    NSString *path = [NSString stringWithFormat:@"/api/jobs/%@/cancel", RSPercentEncode(jobId)];
    [self requestJSONObjectMethod:@"POST" path:path queryPairs:nil body:@{} timeout:15.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        RSJob *job = [[RSJob alloc] initWithDictionary:dict];
        completion(job.jobId.length > 0 ? job : nil, job.jobId.length > 0 ? nil : RSMakeError(RSErrorCodeInvalidResponse, @"Réponse d'annulation invalide."));
    }];
}

#pragma mark - Device

- (void)deviceConfigWithCompletion:(void (^)(RSDeviceConfig * _Nullable, NSError * _Nullable))completion {
    [self requestJSONObjectMethod:@"GET" path:@"/api/device/config" queryPairs:nil body:nil timeout:12.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        completion([[RSDeviceConfig alloc] initWithDictionary:dict], nil);
    }];
}

- (void)updateDeviceConfig:(RSDeviceConfigPayload *)payload completion:(void (^)(RSDeviceConfig * _Nullable, NSError * _Nullable))completion {
    [self requestJSONObjectMethod:@"PUT" path:@"/api/device/config" queryPairs:nil body:[payload dictionaryRepresentation] timeout:15.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        completion([[RSDeviceConfig alloc] initWithDictionary:dict], nil);
    }];
}

- (void)deviceStatusWithRefresh:(BOOL)refresh completion:(void (^)(RSDeviceStatus * _Nullable, NSError * _Nullable))completion {
    NSArray *pairs = refresh ? @[@[@"refresh", @"1"]] : nil;
    [self requestJSONObjectMethod:@"GET" path:@"/api/device/status" queryPairs:pairs body:nil timeout:35.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        completion([[RSDeviceStatus alloc] initWithDictionary:dict], nil);
    }];
}

- (void)testDeviceConfig:(RSDeviceConfigPayload *)payload completion:(void (^)(RSDeviceStatus * _Nullable, NSError * _Nullable))completion {
    [self requestJSONObjectMethod:@"POST" path:@"/api/device/test" queryPairs:nil body:[payload dictionaryRepresentation] timeout:40.0 completion:^(NSDictionary *dict, NSError *error) {
        if (error != nil) {
            completion(nil, error);
            return;
        }
        completion([[RSDeviceStatus alloc] initWithDictionary:dict], nil);
    }];
}

@end
