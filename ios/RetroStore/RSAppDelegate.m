#import "RSAppDelegate.h"
#import "RSJobMonitor.h"
#import "RSRootTabBarController.h"
#import "RSServerSettingsViewController.h"
#import "RSSettings.h"
#import "RSTheme.h"

@implementation RSAppDelegate

- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)launchOptions {
    (void)application;
    (void)launchOptions;
    [self applyAppearance];

    self.window = [[UIWindow alloc] initWithFrame:[[UIScreen mainScreen] bounds]];
    self.window.backgroundColor = RSInkColor();
    RSRootTabBarController *root = [[RSRootTabBarController alloc] init];
    self.window.rootViewController = root;
    [self.window makeKeyAndVisible];

    [[RSJobMonitor sharedMonitor] start];

    // First launch: ask for the RetroStore server address before anything else.
    if (![[RSSettings sharedSettings] hasSavedServerURL]) {
        RSServerSettingsViewController *settings = [[RSServerSettingsViewController alloc] initWithFirstLaunch:YES];
        UINavigationController *navigation = [[UINavigationController alloc] initWithRootViewController:settings];
        [root presentViewController:navigation animated:NO completion:nil];
    }
    return YES;
}

- (void)applicationDidBecomeActive:(UIApplication *)application {
    (void)application;
    [[RSJobMonitor sharedMonitor] start];
}

- (void)applicationWillResignActive:(UIApplication *)application {
    (void)application;
    [[RSJobMonitor sharedMonitor] stop];
}

- (void)applyAppearance {
    UINavigationBar *navigationBar = [UINavigationBar appearance];
    navigationBar.barStyle = UIBarStyleBlack;
    navigationBar.translucent = NO;
    navigationBar.barTintColor = RSInkColor();
    navigationBar.tintColor = RSOrangeColor();
    navigationBar.titleTextAttributes = @{
        NSForegroundColorAttributeName: RSCreamColor(),
        NSFontAttributeName: RSMonoFont(16.5, YES),
    };

    UITabBar *tabBar = [UITabBar appearance];
    tabBar.barStyle = UIBarStyleBlack;
    tabBar.translucent = NO;
    tabBar.barTintColor = RSInkColor();
    tabBar.tintColor = RSOrangeColor();

    [[UITabBarItem appearance] setTitleTextAttributes:@{
        NSForegroundColorAttributeName: RSSoftTextColor(),
        NSFontAttributeName: RSFont(10.5, UIFontWeightSemibold),
    } forState:UIControlStateNormal];
    [[UITabBarItem appearance] setTitleTextAttributes:@{
        NSForegroundColorAttributeName: RSOrangeColor(),
        NSFontAttributeName: RSFont(10.5, UIFontWeightSemibold),
    } forState:UIControlStateSelected];

    [[UIBarButtonItem appearance] setTitleTextAttributes:@{
        NSFontAttributeName: RSFont(15.5, UIFontWeightSemibold),
    } forState:UIControlStateNormal];
}

@end
