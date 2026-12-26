#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

/// Server address screen: edit, test (GET /api/health) and persist the RetroStore server URL.
/// Shown automatically on first launch and from the "Serveur" button afterwards.
@interface RSServerSettingsViewController : UIViewController

- (instancetype)initWithFirstLaunch:(BOOL)firstLaunch;
@property (nonatomic, copy, nullable) void (^onDismiss)(void);

@end

NS_ASSUME_NONNULL_END
