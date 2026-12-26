#import <UIKit/UIKit.h>
#import "RSModels.h"

NS_ASSUME_NONNULL_BEGIN

/// App detail: banner, badges, install button with live job progress, metadata, description and screenshots.
@interface RSAppDetailViewController : UIViewController

- (instancetype)initWithRecord:(RSAppRecord *)record;

@end

NS_ASSUME_NONNULL_END
