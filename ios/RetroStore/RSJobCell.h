#import <UIKit/UIKit.h>
#import "RSModels.h"

NS_ASSUME_NONNULL_BEGIN

/// Jobs list card: icon, status tag, progress bar, message, error, inspection, result and actions.
@interface RSJobCell : UITableViewCell

@property (nonatomic, copy, nullable) void (^onCancel)(void);
@property (nonatomic, copy, nullable) void (^onRetry)(void);

- (void)configureWithJob:(RSJob *)job providerName:(NSString *)providerName placeholder:(nullable UIImage *)placeholder;

@end

NS_ASSUME_NONNULL_END
