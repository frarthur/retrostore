#import <UIKit/UIKit.h>
#import "RSModels.h"

NS_ASSUME_NONNULL_BEGIN

/// Store list row: icon, title, developer, meta line and compatibility badge.
@interface RSAppCell : UITableViewCell

@property (nonatomic, copy, readonly) NSString *recordKey;
@property (nonatomic, strong, readonly) UILabel *titleLabel;
@property (nonatomic, strong, readonly) UILabel *compatLabel;

- (void)configureWithRecord:(RSAppRecord *)record providerName:(NSString *)providerName placeholder:(nullable UIImage *)placeholder;

@end

NS_ASSUME_NONNULL_END
