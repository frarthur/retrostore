#import "RSTheme.h"

UIColor *RSColorHex(uint32_t rgb) {
    return [UIColor colorWithRed:((rgb >> 16) & 0xFF) / 255.0
                           green:((rgb >> 8) & 0xFF) / 255.0
                            blue:(rgb & 0xFF) / 255.0
                           alpha:1.0];
}

UIColor *RSInkColor(void) { return RSColorHex(0x12172B); }
UIColor *RSInkDeepColor(void) { return RSColorHex(0x0D1020); }
UIColor *RSInkPanelColor(void) { return RSColorHex(0x1C2548); }
UIColor *RSInkChipColor(void) { return RSColorHex(0x2C3554); }
UIColor *RSPaperColor(void) { return RSColorHex(0xF4ECD8); }
UIColor *RSCreamColor(void) { return RSColorHex(0xFFF7E6); }
UIColor *RSCardColor(void) { return RSColorHex(0xFFFAF0); }
UIColor *RSOrangeColor(void) { return RSColorHex(0xFF6B3D); }
UIColor *RSOrangeDarkColor(void) { return RSColorHex(0xC94724); }
UIColor *RSMintColor(void) { return RSColorHex(0x2FBF9F); }
UIColor *RSMintBrightColor(void) { return RSColorHex(0x4FE0BD); }
UIColor *RSGreenInkColor(void) { return RSColorHex(0x1B7F6B); }
UIColor *RSYellowColor(void) { return RSColorHex(0xFFD166); }
UIColor *RSAmberInkColor(void) { return RSColorHex(0x8A6410); }
UIColor *RSRedColor(void) { return RSColorHex(0xD64545); }
UIColor *RSMutedColor(void) { return RSColorHex(0x5B6484); }
UIColor *RSSoftTextColor(void) { return RSColorHex(0x8B93AD); }
UIColor *RSLineColor(void) { return RSColorHex(0xD9D2C2); }
UIColor *RSSuccessTintColor(void) { return RSColorHex(0xD9F8EC); }
UIColor *RSWarnTintColor(void) { return RSColorHex(0xFFF0C2); }
UIColor *RSErrorTintColor(void) { return RSColorHex(0xFFE3DF); }
UIColor *RSInfoTintColor(void) { return RSColorHex(0xE3ECFF); }
UIColor *RSInfoInkColor(void) { return RSColorHex(0x233B7A); }

UIFont *RSFont(CGFloat size, CGFloat weight) {
    NSString *name = @"AvenirNext-Regular";
    if (weight >= UIFontWeightHeavy) {
        name = @"AvenirNext-Heavy";
    } else if (weight >= UIFontWeightBold) {
        name = @"AvenirNext-Bold";
    } else if (weight >= UIFontWeightSemibold) {
        name = @"AvenirNext-DemiBold";
    } else if (weight >= UIFontWeightMedium) {
        name = @"AvenirNext-Medium";
    }
    UIFont *font = [UIFont fontWithName:name size:size];
    if (font != nil) {
        return font;
    }
    return [UIFont systemFontOfSize:size weight:weight];
}

UIFont *RSMonoFont(CGFloat size, BOOL bold) {
    UIFont *font = [UIFont fontWithName:(bold ? @"Menlo-Bold" : @"Menlo-Regular") size:size];
    if (font != nil) {
        return font;
    }
    return [UIFont fontWithName:(bold ? @"Courier-Bold" : @"Courier") size:size] ?: [UIFont systemFontOfSize:size];
}

UIImage *RSImageWithColor(UIColor *fill, UIColor *border, CGFloat borderWidth, CGFloat cornerRadius) {
    CGFloat side = cornerRadius * 2.0 + 3.0;
    CGSize size = CGSizeMake(side, side);
    UIGraphicsBeginImageContextWithOptions(size, NO, 0.0);
    UIBezierPath *path = [UIBezierPath bezierPathWithRoundedRect:CGRectMake(0, 0, side, side) cornerRadius:cornerRadius];
    if (fill != nil) {
        [fill setFill];
        [path fill];
    }
    if (border != nil && borderWidth > 0) {
        [border setStroke];
        path.lineWidth = borderWidth;
        [path stroke];
    }
    UIImage *image = UIGraphicsGetImageFromCurrentImageContext();
    UIGraphicsEndImageContext();
    UIEdgeInsets insets = UIEdgeInsetsMake(cornerRadius, cornerRadius, cornerRadius, cornerRadius);
    return [image resizableImageWithCapInsets:insets];
}

UILabel *RSLabel(NSString *text, UIFont *font, UIColor *color, NSInteger lines) {
    UILabel *label = [[UILabel alloc] initWithFrame:CGRectZero];
    label.translatesAutoresizingMaskIntoConstraints = NO;
    label.backgroundColor = [UIColor clearColor];
    label.font = font;
    label.textColor = color;
    label.numberOfLines = lines;
    label.lineBreakMode = lines == 1 ? NSLineBreakByTruncatingTail : NSLineBreakByWordWrapping;
    label.text = text;
    return label;
}

void RSShowAlert(UIViewController *viewController, NSString *title, NSString *message) {
    if (viewController == nil) {
        return;
    }
    // Avoid stacking alerts if one is already on screen.
    if ([viewController.presentedViewController isKindOfClass:[UIAlertController class]]) {
        return;
    }
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:title
                                                                   message:message
                                                            preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"OK" style:UIAlertActionStyleDefault handler:nil]];
    [viewController presentViewController:alert animated:YES completion:nil];
}

NSAttributedString *RSBodyAttributedString(NSString *text, UIFont *font, UIColor *color) {
    NSMutableParagraphStyle *style = [[NSMutableParagraphStyle alloc] init];
    style.lineSpacing = 3.0;
    style.paragraphSpacing = 8.0;
    style.lineBreakMode = NSLineBreakByWordWrapping;
    NSDictionary *attributes = @{
        NSFontAttributeName: font,
        NSForegroundColorAttributeName: color,
        NSParagraphStyleAttributeName: style,
    };
    return [[NSAttributedString alloc] initWithString:(text ?: @"") attributes:attributes];
}
