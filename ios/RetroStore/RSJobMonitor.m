#import "RSJobMonitor.h"
#import "RSAPIClient.h"
#import "RSSettings.h"

NSString * const RSJobsDidChangeNotification = @"RSJobsDidChangeNotification";

static const NSTimeInterval RSJobPollActiveInterval = 1.1;
static const NSTimeInterval RSJobPollIdleInterval = 5.0;
static const NSTimeInterval RSJobPollErrorInterval = 6.0;

@interface RSJobMonitor ()
@property (nonatomic, copy, readwrite) NSArray<RSJob *> *jobs;
@property (nonatomic, assign, readwrite) NSInteger activeCount;
@property (nonatomic, strong, readwrite, nullable) NSError *lastError;
@property (nonatomic, assign, readwrite) BOOL loaded;
@property (nonatomic, assign) BOOL started;
@property (nonatomic, assign) BOOL refreshing;
@property (nonatomic, assign) BOOL needsRefresh;
@property (nonatomic, assign) NSUInteger generation;
@property (nonatomic, strong, nullable) NSTimer *timer;
@end

@implementation RSJobMonitor

+ (instancetype)sharedMonitor {
    static RSJobMonitor *instance = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        instance = [[RSJobMonitor alloc] init];
    });
    return instance;
}

- (instancetype)init {
    self = [super init];
    if (self) {
        _jobs = @[];
        _activeCount = 0;
        _loaded = NO;
        [[NSNotificationCenter defaultCenter] addObserver:self
                                                 selector:@selector(serverDidChange:)
                                                     name:RSServerDidChangeNotification
                                                   object:nil];
    }
    return self;
}

- (void)dealloc {
    [self.timer invalidate];
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)serverDidChange:(NSNotification *)notification {
    (void)notification;
    self.generation += 1; // invalidates in-flight responses from the previous server
    self.jobs = @[];
    self.activeCount = 0;
    self.lastError = nil;
    self.loaded = NO;
    self.refreshing = NO;
    self.needsRefresh = NO;
    [self postChange];
    if (self.started) {
        [self refreshNow];
    }
}

- (void)start {
    if (self.started) {
        return;
    }
    self.started = YES;
    [self refreshNow];
}

- (void)stop {
    self.started = NO;
    self.generation += 1;
    self.refreshing = NO;
    self.needsRefresh = NO;
    [self.timer invalidate];
    self.timer = nil;
}

- (void)postChange {
    [[NSNotificationCenter defaultCenter] postNotificationName:RSJobsDidChangeNotification object:self];
}

- (void)scheduleNext {
    [self.timer invalidate];
    self.timer = nil;
    if (!self.started) {
        return;
    }
    NSTimeInterval interval = RSJobPollIdleInterval;
    if (self.lastError != nil) {
        interval = RSJobPollErrorInterval;
    } else if (self.activeCount > 0) {
        interval = RSJobPollActiveInterval;
    }
    self.timer = [NSTimer timerWithTimeInterval:interval target:self selector:@selector(timerFired:) userInfo:nil repeats:NO];
    [[NSRunLoop mainRunLoop] addTimer:self.timer forMode:NSRunLoopCommonModes];
}

- (void)timerFired:(NSTimer *)timer {
    (void)timer;
    self.timer = nil;
    if (!self.started) {
        return;
    }
    [self refreshNow];
}

- (void)refreshNow {
    // A forced refresh supersedes any pending scheduled poll.
    [self.timer invalidate];
    self.timer = nil;
    if (self.refreshing) {
        self.needsRefresh = YES;
        return;
    }
    self.refreshing = YES;
    self.needsRefresh = NO;
    NSUInteger generation = self.generation;

    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] jobsWithLimit:60 completion:^(RSJobList * _Nullable list, NSError * _Nullable error) {
        RSJobMonitor *strongSelf = weakSelf;
        if (strongSelf == nil) {
            return;
        }
        if (generation != strongSelf.generation) {
            return; // response for a previous server; a newer request is already scheduled
        }
        strongSelf.refreshing = NO;
        if (list != nil && error == nil) {
            strongSelf.jobs = list.jobs;
            strongSelf.activeCount = list.active;
            strongSelf.lastError = nil;
        } else {
            // Keep the previous list visible; surface the error (unreachable server, etc.).
            strongSelf.lastError = error;
        }
        strongSelf.loaded = YES;
        [strongSelf postChange];
        if (strongSelf.needsRefresh && strongSelf.started) {
            strongSelf.needsRefresh = NO;
            [strongSelf refreshNow];
        } else {
            [strongSelf scheduleNext];
        }
    }];
}

- (RSJob *)latestJobForProvider:(NSString *)provider appId:(NSString *)appId {
    for (RSJob *job in self.jobs) {
        if ([job.provider isEqualToString:provider] && [job.appId isEqualToString:appId]) {
            return job;
        }
    }
    return nil;
}

@end
