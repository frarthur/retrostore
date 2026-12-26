#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

// RetroStore palette (shared with the web UI).
FOUNDATION_EXPORT UIColor *RSColorHex(uint32_t rgb);
FOUNDATION_EXPORT UIColor *RSInkColor(void);          // #12172B
FOUNDATION_EXPORT UIColor *RSInkDeepColor(void);      // #0D1020
FOUNDATION_EXPORT UIColor *RSInkPanelColor(void);     // #1C2548
FOUNDATION_EXPORT UIColor *RSInkChipColor(void);      // #2C3554
FOUNDATION_EXPORT UIColor *RSPaperColor(void);        // #F4ECD8
FOUNDATION_EXPORT UIColor *RSCreamColor(void);        // #FFF7E6
FOUNDATION_EXPORT UIColor *RSCardColor(void);         // #FFFAF0
FOUNDATION_EXPORT UIColor *RSOrangeColor(void);       // #FF6B3D
FOUNDATION_EXPORT UIColor *RSOrangeDarkColor(void);   // #C94724
FOUNDATION_EXPORT UIColor *RSMintColor(void);         // #2FBF9F
FOUNDATION_EXPORT UIColor *RSMintBrightColor(void);   // #4FE0BD
FOUNDATION_EXPORT UIColor *RSGreenInkColor(void);     // #1B7F6B (text on light backgrounds)
FOUNDATION_EXPORT UIColor *RSYellowColor(void);       // #FFD166
FOUNDATION_EXPORT UIColor *RSAmberInkColor(void);     // #8A6410
FOUNDATION_EXPORT UIColor *RSRedColor(void);          // #D64545
FOUNDATION_EXPORT UIColor *RSMutedColor(void);        // #5B6484
FOUNDATION_EXPORT UIColor *RSSoftTextColor(void);     // #8B93AD
FOUNDATION_EXPORT UIColor *RSLineColor(void);         // #D9D2C2
FOUNDATION_EXPORT UIColor *RSSuccessTintColor(void);  // #D9F8EC
FOUNDATION_EXPORT UIColor *RSWarnTintColor(void);     // #FFF0C2
FOUNDATION_EXPORT UIColor *RSErrorTintColor(void);    // #FFE3DF
FOUNDATION_EXPORT UIColor *RSInfoTintColor(void);     // #E3ECFF
FOUNDATION_EXPORT UIColor *RSInfoInkColor(void);      // #233B7A

/// Avenir Next with the system font as fallback.
FOUNDATION_EXPORT UIFont *RSFont(CGFloat size, CGFloat weight);
/// Menlo (monospace) for brand, section labels and tags.
FOUNDATION_EXPORT UIFont *RSMonoFont(CGFloat size, BOOL bold);

/// Rounded solid (or outlined) image usable as a resizable button background.
FOUNDATION_EXPORT UIImage *RSImageWithColor(UIColor *fill,
                                            UIColor * _Nullable border,
                                            CGFloat borderWidth,
                                            CGFloat cornerRadius);

FOUNDATION_EXPORT UILabel *RSLabel(NSString * _Nullable text, UIFont *font, UIColor *color, NSInteger lines);
FOUNDATION_EXPORT void RSShowAlert(UIViewController *viewController, NSString *title, NSString *message);
/// Body text with comfortable paragraph/line spacing (descriptions).
FOUNDATION_EXPORT NSAttributedString *RSBodyAttributedString(NSString *text, UIFont *font, UIColor *color);

NS_ASSUME_NONNULL_END
