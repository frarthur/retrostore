#import <UIKit/UIKit.h>
#import "RSTheme.h"

NS_ASSUME_NONNULL_BEGIN

/// UILabel with padding — used for coloured notice boxes and compatibility notes.
@interface RSInsetLabel : UILabel
@property (nonatomic, assign) UIEdgeInsets textInsets;
+ (instancetype)insetLabelWithInsets:(UIEdgeInsets)insets;
@end

/// Small rounded badge ("Compatible iOS 9", "32-bit", "Installé"…).
@interface RSTagView : UIView
@property (nonatomic, strong, readonly) UILabel *label;
@property (nonatomic, assign) UIEdgeInsets contentInsets;
+ (instancetype)tagWithText:(NSString *)text background:(UIColor *)background foreground:(UIColor *)foreground;
- (void)setText:(NSString *)text background:(UIColor *)background foreground:(UIColor *)foreground;
@end

/// Wraps RSTagView badges onto as many rows as needed for the available width.
@interface RSFlowView : UIView
- (void)setTags:(NSArray<RSTagView *> *)tags;
@end

typedef NS_ENUM(NSInteger, RSButtonStyle) {
    RSButtonStylePrimary, // orange call-to-action
    RSButtonStyleDark,    // ink secondary action
    RSButtonStyleGhost,   // outlined light button
};

@interface RSButton : UIButton
@property (nonatomic, assign) RSButtonStyle style;
+ (instancetype)buttonWithTitle:(NSString *)title style:(RSButtonStyle)style;
@end

/// Bordered rounded panel with a vertical UIStackView.
@interface RSCardView : UIView
@property (nonatomic, strong, readonly) UIStackView *stack;
@property (nonatomic, strong, readonly, nullable) UILabel *titleLabel;
- (instancetype)initWithTitle:(nullable NSString *)title;
- (instancetype)initWithTitle:(nullable NSString *)title dark:(BOOL)dark;
- (void)addArrangedSubview:(UIView *)view;
@end

/// Thin rounded progress bar (frame based, no UIProgressView quirks).
@interface RSProgressBar : UIView
@property (nonatomic, assign) CGFloat progress;
@property (nonatomic, strong) UIColor *fillColor;
- (void)setProgress:(CGFloat)progress animated:(BOOL)animated;
@end

/// Centred loading / empty / error state with up to two action buttons.
@interface RSEmptyStateView : UIView
- (void)showLoadingWithMessage:(NSString *)message;
- (void)showWithGlyph:(NSString *)glyph
                title:(NSString *)title
              message:(NSString *)message
         primaryTitle:(nullable NSString *)primaryTitle
       primaryHandler:(nullable void (^)(void))primaryHandler
       secondaryTitle:(nullable NSString *)secondaryTitle
     secondaryHandler:(nullable void (^)(void))secondaryHandler;
@end

/// UIImageView that loads an API image path asynchronously and ignores stale completions.
@interface RSRemoteImageView : UIImageView
@property (nonatomic, copy, nullable) NSString *imagePath;
- (void)loadPath:(nullable NSString *)path placeholder:(nullable UIImage *)placeholder;
@end

/// Small uppercase caption above a value — used in info and device cards.
@interface RSKeyValueRow : UIView
@property (nonatomic, strong, readonly) UILabel *keyLabel;
@property (nonatomic, strong, readonly) UILabel *valueLabel;
+ (instancetype)rowWithKey:(NSString *)key value:(NSString *)value;
+ (instancetype)rowWithKey:(NSString *)key value:(NSString *)value valueColor:(nullable UIColor *)color;
- (void)setValue:(NSString *)value color:(nullable UIColor *)color;
@end

/// Caption + padded UITextField used by the device and server forms.
@interface RSFormField : UIView
@property (nonatomic, strong, readonly) UILabel *captionLabel;
@property (nonatomic, strong, readonly) UITextField *textField;
+ (instancetype)fieldWithCaption:(NSString *)caption placeholder:(NSString *)placeholder;
@end

NS_ASSUME_NONNULL_END
