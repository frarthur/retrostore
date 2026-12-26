#import <Foundation/Foundation.h>
#import "RSModels.h"

NS_ASSUME_NONNULL_BEGIN

/// Posted on the main thread after every poll or local refresh attempt.
extern NSString * const RSJobsDidChangeNotification;

/// App-wide job poller: polls GET /api/jobs?limit=60 (every 1.1 s while a job is active,
/// every 5 s when idle) and keeps the latest job list for the badge and the jobs screen.
@interface RSJobMonitor : NSObject

+ (instancetype)sharedMonitor;

@property (nonatomic, copy, readonly) NSArray<RSJob *> *jobs;
@property (nonatomic, assign, readonly) NSInteger activeCount;
@property (nonatomic, strong, readonly, nullable) NSError *lastError;
@property (nonatomic, assign, readonly) BOOL loaded;

/// Starts polling (idempotent). Called when the app becomes active.
- (void)start;
/// Stops polling (screen locked / app in background).
- (void)stop;
/// Refreshes immediately (e.g. right after POST /api/install or cancel).
- (void)refreshNow;
/// Most recent job (active or finished) submitted for the given app, if any.
- (nullable RSJob *)latestJobForProvider:(NSString *)provider appId:(NSString *)appId;

@end

NS_ASSUME_NONNULL_END
