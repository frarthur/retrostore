#import "RSRootTabBarController.h"
#import "RSDeviceViewController.h"
#import "RSJobMonitor.h"
#import "RSJobsViewController.h"
#import "RSStoreViewController.h"

@implementation RSRootTabBarController

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = [UIColor blackColor];

    RSStoreViewController *store = [[RSStoreViewController alloc] init];
    UINavigationController *storeNav = [[UINavigationController alloc] initWithRootViewController:store];
    storeNav.tabBarItem = [self tabItemWithTitle:@"Boutique" imageName:@"TabStore"];

    RSJobsViewController *jobs = [[RSJobsViewController alloc] init];
    UINavigationController *jobsNav = [[UINavigationController alloc] initWithRootViewController:jobs];
    jobsNav.tabBarItem = [self tabItemWithTitle:@"File" imageName:@"TabJobs"];

    RSDeviceViewController *device = [[RSDeviceViewController alloc] init];
    UINavigationController *deviceNav = [[UINavigationController alloc] initWithRootViewController:device];
    deviceNav.tabBarItem = [self tabItemWithTitle:@"Appareil" imageName:@"TabDevice"];

    self.viewControllers = @[storeNav, jobsNav, deviceNav];
    self.selectedIndex = 0;

    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(jobsDidChange:)
                                                 name:RSJobsDidChangeNotification
                                               object:nil];
    [self updateBadge];
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (UITabBarItem *)tabItemWithTitle:(NSString *)title imageName:(NSString *)imageName {
    UIImage *image = [[UIImage imageNamed:imageName] imageWithRenderingMode:UIImageRenderingModeAlwaysTemplate];
    return [[UITabBarItem alloc] initWithTitle:title image:image tag:0];
}

- (void)jobsDidChange:(NSNotification *)notification {
    (void)notification;
    [self updateBadge];
}

- (void)updateBadge {
    NSInteger active = [RSJobMonitor sharedMonitor].activeCount;
    if (self.viewControllers.count > 1) {
        UIViewController *jobsNav = self.viewControllers[1];
        jobsNav.tabBarItem.badgeValue = active > 0 ? [NSString stringWithFormat:@"%ld", (long)active] : nil;
    }
}

@end
