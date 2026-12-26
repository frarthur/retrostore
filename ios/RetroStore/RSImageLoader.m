#import "RSImageLoader.h"
#import "RSAPIClient.h"
#import "RSSettings.h"

@interface RSImageLoader ()
@property (nonatomic, strong) NSCache<NSString *, UIImage *> *images;
@property (nonatomic, strong) NSMutableDictionary<NSString *, NSMutableArray *> *inFlight;
@property (nonatomic, strong) NSURLSession *session;
@end

@implementation RSImageLoader

+ (instancetype)sharedLoader {
    static RSImageLoader *instance = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        instance = [[RSImageLoader alloc] init];
    });
    return instance;
}

- (instancetype)init {
    self = [super init];
    if (self) {
        _images = [[NSCache alloc] init];
        _images.countLimit = 160;
        _images.totalCostLimit = 24 * 1024 * 1024;
        _inFlight = [NSMutableDictionary dictionary];
        NSURLSessionConfiguration *configuration = [NSURLSessionConfiguration defaultSessionConfiguration];
        configuration.HTTPMaximumConnectionsPerHost = 4;
        configuration.HTTPShouldSetCookies = NO;
        configuration.timeoutIntervalForRequest = 25.0;
        _session = [NSURLSession sessionWithConfiguration:configuration];
        [[NSNotificationCenter defaultCenter] addObserver:self
                                                 selector:@selector(serverDidChange:)
                                                     name:RSServerDidChangeNotification
                                                   object:nil];
    }
    return self;
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)serverDidChange:(NSNotification *)notification {
    (void)notification;
    [self.images removeAllObjects];
}

- (nullable NSString *)cacheKeyForPath:(nullable NSString *)path {
    if (path.length == 0) {
        return nil;
    }
    NSURL *url = [[RSAPIClient sharedClient] imageURLForPath:path];
    return url.absoluteString;
}

- (nullable UIImage *)cachedImageForPath:(nullable NSString *)path {
    NSString *key = [self cacheKeyForPath:path];
    if (key == nil) {
        return nil;
    }
    return [self.images objectForKey:key];
}

- (void)loadImageForPath:(nullable NSString *)path completion:(void (^)(UIImage * _Nullable image, BOOL fromCache))completion {
    if (completion == nil) {
        return;
    }
    NSString *key = [self cacheKeyForPath:path];
    NSURL *url = key != nil ? [NSURL URLWithString:key] : nil;
    if (url == nil) {
        dispatch_async(dispatch_get_main_queue(), ^{
            completion(nil, NO);
        });
        return;
    }
    UIImage *cached = [self.images objectForKey:key];
    if (cached != nil) {
        dispatch_async(dispatch_get_main_queue(), ^{
            completion(cached, YES);
        });
        return;
    }

    void (^handler)(UIImage * _Nullable, BOOL) = [completion copy];
    NSMutableArray *waiters = self.inFlight[key];
    if (waiters != nil) {
        [waiters addObject:handler];
        return;
    }
    waiters = [NSMutableArray arrayWithObject:handler];
    self.inFlight[key] = waiters;

    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url
                                                           cachePolicy:NSURLRequestReturnCacheDataElseLoad
                                                       timeoutInterval:25.0];
    request.HTTPShouldHandleCookies = NO;
    [request setValue:@"RetroStore-iOS/0.2.0" forHTTPHeaderField:@"User-Agent"];

    __weak typeof(self) weakSelf = self;
    NSURLSessionDataTask *task = [self.session dataTaskWithRequest:request completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
        UIImage *image = nil;
        if (error == nil && data.length > 0) {
            NSInteger status = [response isKindOfClass:[NSHTTPURLResponse class]] ? [(NSHTTPURLResponse *)response statusCode] : 0;
            if (status >= 200 && status < 300) {
                image = [UIImage imageWithData:data];
            }
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            RSImageLoader *strongSelf = weakSelf;
            if (strongSelf == nil) {
                return;
            }
            if (image != nil) {
                NSUInteger cost = data.length;
                [strongSelf.images setObject:image forKey:key cost:cost];
            }
            NSArray *callbacks = [strongSelf.inFlight[key] copy];
            [strongSelf.inFlight removeObjectForKey:key];
            for (void (^callback)(UIImage * _Nullable, BOOL) in callbacks) {
                callback(image, NO);
            }
        });
    }];
    [task resume];
}

@end
