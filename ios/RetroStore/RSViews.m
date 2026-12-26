#import "RSViews.h"
#import "RSImageLoader.h"

#pragma mark - RSInsetLabel

@implementation RSInsetLabel

+ (instancetype)insetLabelWithInsets:(UIEdgeInsets)insets {
    RSInsetLabel *label = [[RSInsetLabel alloc] initWithFrame:CGRectZero];
    label.translatesAutoresizingMaskIntoConstraints = NO;
    label.textInsets = insets;
    label.numberOfLines = 0;
    label.lineBreakMode = NSLineBreakByWordWrapping;
    return label;
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        _textInsets = UIEdgeInsetsMake(10, 12, 10, 12);
        self.numberOfLines = 0;
        self.lineBreakMode = NSLineBreakByWordWrapping;
    }
    return self;
}

- (void)setTextInsets:(UIEdgeInsets)textInsets {
    _textInsets = textInsets;
    [self invalidateIntrinsicContentSize];
    [self setNeedsLayout];
}

// Canonical padded-UILabel behaviour: the text rect (used for drawing, intrinsic size
// and sizeThatFits:) is inset, and preferredMaxLayoutWidth is reduced accordingly so
// multiline text wraps at the padded width instead of being clipped by one line.
- (CGRect)textRectForBounds:(CGRect)bounds limitedToNumberOfLines:(NSInteger)numberOfLines {
    UIEdgeInsets insets = self.textInsets;
    CGRect rect = [super textRectForBounds:UIEdgeInsetsInsetRect(bounds, insets) limitedToNumberOfLines:numberOfLines];
    rect.origin.x -= insets.left;
    rect.origin.y -= insets.top;
    rect.size.width += insets.left + insets.right;
    rect.size.height += insets.top + insets.bottom;
    return rect;
}

- (void)drawTextInRect:(CGRect)rect {
    [super drawTextInRect:UIEdgeInsetsInsetRect(rect, self.textInsets)];
}

- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat available = self.bounds.size.width - self.textInsets.left - self.textInsets.right;
    if (available > 0.0 && fabs(self.preferredMaxLayoutWidth - available) > 0.5) {
        self.preferredMaxLayoutWidth = available;
        [super layoutSubviews];
    }
}

@end

#pragma mark - RSTagView

@interface RSTagView ()
@property (nonatomic, strong, readwrite) UILabel *label;
@end

@implementation RSTagView

+ (instancetype)tagWithText:(NSString *)text background:(UIColor *)background foreground:(UIColor *)foreground {
    RSTagView *tag = [[RSTagView alloc] initWithFrame:CGRectZero];
    tag.translatesAutoresizingMaskIntoConstraints = NO;
    [tag setText:text background:background foreground:foreground];
    return tag;
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        _contentInsets = UIEdgeInsetsMake(3, 8, 3, 8);
        _label = [[UILabel alloc] initWithFrame:CGRectZero];
        _label.font = RSFont(11.5, UIFontWeightBold);
        _label.textAlignment = NSTextAlignmentCenter;
        _label.lineBreakMode = NSLineBreakByTruncatingTail;
        _label.numberOfLines = 1;
        [self addSubview:_label];
        self.layer.cornerRadius = 6.0;
        self.layer.masksToBounds = YES;
        self.backgroundColor = RSInkChipColor();
    }
    return self;
}

- (void)setText:(NSString *)text background:(UIColor *)background foreground:(UIColor *)foreground {
    self.label.text = text ?: @"";
    self.label.textColor = foreground ?: RSCreamColor();
    self.backgroundColor = background ?: RSInkChipColor();
    [self invalidateIntrinsicContentSize];
    [self setNeedsLayout];
}

- (void)setContentInsets:(UIEdgeInsets)contentInsets {
    _contentInsets = contentInsets;
    [self invalidateIntrinsicContentSize];
    [self setNeedsLayout];
}

- (CGSize)intrinsicContentSize {
    CGSize labelSize = [self.label sizeThatFits:CGSizeMake(CGFLOAT_MAX, CGFLOAT_MAX)];
    return CGSizeMake(ceil(labelSize.width) + self.contentInsets.left + self.contentInsets.right,
                      ceil(labelSize.height) + self.contentInsets.top + self.contentInsets.bottom);
}

- (CGSize)sizeThatFits:(CGSize)size {
    (void)size;
    return [self intrinsicContentSize];
}

- (void)layoutSubviews {
    [super layoutSubviews];
    self.label.frame = UIEdgeInsetsInsetRect(self.bounds, self.contentInsets);
}

@end

#pragma mark - RSFlowView

@interface RSFlowView ()
@property (nonatomic, copy) NSArray<RSTagView *> *tags;
@property (nonatomic, assign) CGFloat lastHeight;
@end

@implementation RSFlowView

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        _tags = @[];
        _lastHeight = 0;
        self.backgroundColor = [UIColor clearColor];
    }
    return self;
}

- (void)setTags:(NSArray<RSTagView *> *)tags {
    for (UIView *view in self.tags) {
        [view removeFromSuperview];
    }
    _tags = [tags copy] ?: @[];
    for (RSTagView *tag in _tags) {
        [self addSubview:tag];
    }
    self.lastHeight = 0;
    [self invalidateIntrinsicContentSize];
    [self setNeedsLayout];
}

- (CGFloat)layoutTagsForWidth:(CGFloat)width apply:(BOOL)apply {
    if (width <= 0) {
        width = 320.0;
    }
    CGFloat spacingX = 6.0;
    CGFloat spacingY = 6.0;
    CGFloat x = 0.0;
    CGFloat y = 0.0;
    CGFloat rowHeight = 0.0;
    for (RSTagView *tag in self.tags) {
        CGSize size = [tag sizeThatFits:CGSizeZero];
        if (x > 0 && x + size.width > width) {
            x = 0.0;
            y += rowHeight + spacingY;
            rowHeight = 0.0;
        }
        if (apply) {
            tag.frame = CGRectMake(x, y, MIN(size.width, width), size.height);
        }
        rowHeight = MAX(rowHeight, size.height);
        x += size.width + spacingX;
    }
    return self.tags.count > 0 ? y + rowHeight : 0.0;
}

- (CGSize)intrinsicContentSize {
    CGFloat height = self.lastHeight > 0 ? self.lastHeight : (self.tags.count > 0 ? 24.0 : 0.0);
    return CGSizeMake(UIViewNoIntrinsicMetric, height);
}

- (CGSize)sizeThatFits:(CGSize)size {
    CGFloat width = size.width > 0 ? size.width : self.bounds.size.width;
    return CGSizeMake(width, [self layoutTagsForWidth:width apply:NO]);
}

- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat height = [self layoutTagsForWidth:self.bounds.size.width apply:YES];
    if (fabs(height - self.lastHeight) > 0.5) {
        self.lastHeight = height;
        [self invalidateIntrinsicContentSize];
    }
}

@end

#pragma mark - RSButton

@implementation RSButton

+ (instancetype)buttonWithTitle:(NSString *)title style:(RSButtonStyle)style {
    RSButton *button = [RSButton buttonWithType:UIButtonTypeCustom];
    button.translatesAutoresizingMaskIntoConstraints = NO;
    button.titleLabel.font = RSFont(15.0, UIFontWeightSemibold);
    button.titleLabel.adjustsFontSizeToFitWidth = YES;
    button.titleLabel.minimumScaleFactor = 0.72;
    button.titleLabel.lineBreakMode = NSLineBreakByTruncatingTail;
    button.contentEdgeInsets = UIEdgeInsetsMake(10, 14, 10, 14);
    button.adjustsImageWhenDisabled = NO;
    [button setTitle:title forState:UIControlStateNormal];
    button.style = style;
    return button;
}

- (void)setStyle:(RSButtonStyle)style {
    _style = style;
    UIColor *normalFill = nil;
    UIColor *highlightFill = nil;
    UIColor *disabledFill = nil;
    UIColor *normalBorder = nil;
    UIColor *highlightBorder = nil;
    UIColor *disabledBorder = nil;
    UIColor *normalTitle = RSCreamColor();
    UIColor *highlightTitle = RSCreamColor();
    UIColor *disabledTitle = RSColorHex(0xF2EBDD);

    if (style == RSButtonStylePrimary) {
        normalFill = RSOrangeColor();
        highlightFill = RSOrangeDarkColor();
        disabledFill = RSColorHex(0xC9BBAA);
        disabledTitle = RSColorHex(0xFFFAF0);
    } else if (style == RSButtonStyleDark) {
        normalFill = RSInkColor();
        highlightFill = RSInkPanelColor();
        disabledFill = RSColorHex(0x9AA2B8);
    } else {
        normalFill = [UIColor clearColor];
        highlightFill = [RSInkColor() colorWithAlphaComponent:0.10];
        disabledFill = [UIColor clearColor];
        normalBorder = RSInkColor();
        highlightBorder = RSInkColor();
        disabledBorder = RSColorHex(0xBDB6A6);
        normalTitle = RSInkColor();
        highlightTitle = RSInkColor();
        disabledTitle = RSColorHex(0x9A927F);
    }

    CGFloat radius = 9.0;
    self.layer.cornerRadius = radius;
    self.layer.masksToBounds = YES;
    [self setBackgroundImage:RSImageWithColor(normalFill, normalBorder, normalBorder ? 1.5 : 0.0, radius) forState:UIControlStateNormal];
    [self setBackgroundImage:RSImageWithColor(highlightFill, highlightBorder, highlightBorder ? 1.5 : 0.0, radius) forState:UIControlStateHighlighted];
    [self setBackgroundImage:RSImageWithColor(disabledFill, disabledBorder, disabledBorder ? 1.5 : 0.0, radius) forState:UIControlStateDisabled];
    [self setTitleColor:normalTitle forState:UIControlStateNormal];
    [self setTitleColor:highlightTitle forState:UIControlStateHighlighted];
    [self setTitleColor:disabledTitle forState:UIControlStateDisabled];
}

- (void)setEnabled:(BOOL)enabled {
    [super setEnabled:enabled];
    self.alpha = enabled ? 1.0 : 0.85;
}

- (CGSize)intrinsicContentSize {
    CGSize size = [super intrinsicContentSize];
    if (size.height < 44.0) {
        size.height = 44.0;
    }
    return size;
}

@end

#pragma mark - RSCardView

@interface RSCardView ()
@property (nonatomic, strong, readwrite) UIStackView *stack;
@property (nonatomic, strong, readwrite, nullable) UILabel *titleLabel;
@end

@implementation RSCardView

- (instancetype)initWithTitle:(nullable NSString *)title {
    return [self initWithTitle:title dark:NO];
}

- (instancetype)initWithTitle:(nullable NSString *)title dark:(BOOL)dark {
    self = [super initWithFrame:CGRectZero];
    if (self) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        self.backgroundColor = dark ? RSInkPanelColor() : RSCardColor();
        self.layer.cornerRadius = 14.0;
        self.layer.borderWidth = 1.5;
        self.layer.borderColor = (dark ? RSInkChipColor() : RSLineColor()).CGColor;

        _stack = [[UIStackView alloc] initWithFrame:CGRectZero];
        _stack.translatesAutoresizingMaskIntoConstraints = NO;
        _stack.axis = UILayoutConstraintAxisVertical;
        _stack.alignment = UIStackViewAlignmentFill;
        _stack.spacing = 10.0;
        [self addSubview:_stack];

        UILayoutGuide *margins = self.layoutMarginsGuide;
        [NSLayoutConstraint activateConstraints:@[
            [_stack.topAnchor constraintEqualToAnchor:margins.topAnchor],
            [_stack.leadingAnchor constraintEqualToAnchor:margins.leadingAnchor],
            [_stack.trailingAnchor constraintEqualToAnchor:margins.trailingAnchor],
            [_stack.bottomAnchor constraintEqualToAnchor:margins.bottomAnchor],
        ]];
        self.layoutMargins = UIEdgeInsetsMake(14, 14, 14, 14);

        if (title.length > 0) {
            _titleLabel = RSLabel([title uppercaseString],
                                  RSMonoFont(12.5, YES),
                                  dark ? RSMintBrightColor() : RSMutedColor(),
                                  0);
            [_stack addArrangedSubview:_titleLabel];
        }
    }
    return self;
}

- (void)addArrangedSubview:(UIView *)view {
    [self.stack addArrangedSubview:view];
}

@end

#pragma mark - RSProgressBar

@interface RSProgressBar ()
@property (nonatomic, strong) UIView *fillView;
@end

@implementation RSProgressBar

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        _progress = 0.0;
        _fillColor = RSOrangeColor();
        self.backgroundColor = RSColorHex(0xE4DCCB);
        self.layer.cornerRadius = 5.0;
        self.layer.masksToBounds = YES;
        _fillView = [[UIView alloc] initWithFrame:CGRectZero];
        _fillView.backgroundColor = _fillColor;
        [self addSubview:_fillView];
        [self.heightAnchor constraintEqualToConstant:10.0].active = YES;
    }
    return self;
}

- (void)setFillColor:(UIColor *)fillColor {
    _fillColor = fillColor ?: RSOrangeColor();
    self.fillView.backgroundColor = _fillColor;
}

- (void)setProgress:(CGFloat)progress {
    [self setProgress:progress animated:NO];
}

- (void)setProgress:(CGFloat)progress animated:(BOOL)animated {
    _progress = MAX(0.0, MIN(1.0, progress));
    if (animated) {
        [UIView animateWithDuration:0.25 animations:^{
            [self layoutFill];
        }];
    } else {
        [self layoutFill];
    }
}

- (void)layoutFill {
    CGFloat width = self.bounds.size.width * self.progress;
    self.fillView.frame = CGRectMake(0, 0, width, self.bounds.size.height);
}

- (void)layoutSubviews {
    [super layoutSubviews];
    [self layoutFill];
}

@end

#pragma mark - RSEmptyStateView

@interface RSEmptyStateView ()
@property (nonatomic, strong) UIStackView *stack;
@property (nonatomic, strong) UIActivityIndicatorView *spinner;
@property (nonatomic, strong) UILabel *glyphLabel;
@property (nonatomic, strong) UILabel *titleLabel;
@property (nonatomic, strong) UILabel *messageLabel;
@property (nonatomic, strong) RSButton *primaryButton;
@property (nonatomic, strong) RSButton *secondaryButton;
@property (nonatomic, copy, nullable) void (^primaryHandler)(void);
@property (nonatomic, copy, nullable) void (^secondaryHandler)(void);
@end

@implementation RSEmptyStateView

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        self.backgroundColor = [UIColor clearColor];

        _stack = [[UIStackView alloc] initWithFrame:CGRectZero];
        _stack.translatesAutoresizingMaskIntoConstraints = NO;
        _stack.axis = UILayoutConstraintAxisVertical;
        _stack.alignment = UIStackViewAlignmentCenter;
        _stack.spacing = 12.0;
        [self addSubview:_stack];

        _spinner = [[UIActivityIndicatorView alloc] initWithActivityIndicatorStyle:UIActivityIndicatorViewStyleGray];
        _spinner.translatesAutoresizingMaskIntoConstraints = NO;
        _spinner.hidesWhenStopped = YES;

        _glyphLabel = RSLabel(@"", RSMonoFont(46.0, YES), RSOrangeColor(), 1);
        _glyphLabel.textAlignment = NSTextAlignmentCenter;
        _titleLabel = RSLabel(@"", RSFont(20.0, UIFontWeightBold), RSInkColor(), 0);
        _titleLabel.textAlignment = NSTextAlignmentCenter;
        _messageLabel = RSLabel(@"", RSFont(15.0, UIFontWeightRegular), RSMutedColor(), 0);
        _messageLabel.textAlignment = NSTextAlignmentCenter;

        _primaryButton = [RSButton buttonWithTitle:@"OK" style:RSButtonStylePrimary];
        [_primaryButton addTarget:self action:@selector(primaryTapped) forControlEvents:UIControlEventTouchUpInside];
        _secondaryButton = [RSButton buttonWithTitle:@"Annuler" style:RSButtonStyleGhost];
        [_secondaryButton addTarget:self action:@selector(secondaryTapped) forControlEvents:UIControlEventTouchUpInside];

        [_stack addArrangedSubview:_spinner];
        [_stack addArrangedSubview:_glyphLabel];
        [_stack addArrangedSubview:_titleLabel];
        [_stack addArrangedSubview:_messageLabel];
        [_stack addArrangedSubview:_primaryButton];
        [_stack addArrangedSubview:_secondaryButton];

        UILayoutGuide *margins = self.layoutMarginsGuide;
        // Fix the stack width to the available width so multiline labels wrap predictably;
        // the stack's centre alignment keeps glyphs, buttons and spinner centred.
        [NSLayoutConstraint activateConstraints:@[
            [_stack.centerYAnchor constraintEqualToAnchor:self.centerYAnchor constant:-12.0],
            [_stack.centerXAnchor constraintEqualToAnchor:self.centerXAnchor],
            [_stack.leadingAnchor constraintEqualToAnchor:margins.leadingAnchor constant:8.0],
            [_stack.trailingAnchor constraintEqualToAnchor:margins.trailingAnchor constant:-8.0],
        ]];
        // Buttons should never exceed a comfortable reading width.
        [_primaryButton.widthAnchor constraintLessThanOrEqualToConstant:320.0].active = YES;
        [_secondaryButton.widthAnchor constraintLessThanOrEqualToConstant:320.0].active = YES;
    }
    return self;
}

- (void)layoutSubviews {
    CGFloat available = MAX(0.0, self.bounds.size.width - 48.0);
    if (available > 0.0 && fabs(self.messageLabel.preferredMaxLayoutWidth - available) > 0.5) {
        self.messageLabel.preferredMaxLayoutWidth = available;
        [self.messageLabel invalidateIntrinsicContentSize];
    }
    [super layoutSubviews];
}

- (void)showLoadingWithMessage:(NSString *)message {
    self.primaryHandler = nil;
    self.secondaryHandler = nil;
    self.glyphLabel.hidden = YES;
    self.titleLabel.hidden = YES;
    self.primaryButton.hidden = YES;
    self.secondaryButton.hidden = YES;
    self.messageLabel.hidden = NO;
    self.messageLabel.font = RSFont(14.5, UIFontWeightMedium);
    self.messageLabel.textColor = RSMutedColor();
    self.messageLabel.text = message ?: @"";
    [self.spinner startAnimating];
}

- (void)showWithGlyph:(NSString *)glyph
                title:(NSString *)title
              message:(NSString *)message
         primaryTitle:(nullable NSString *)primaryTitle
       primaryHandler:(nullable void (^)(void))primaryHandler
       secondaryTitle:(nullable NSString *)secondaryTitle
     secondaryHandler:(nullable void (^)(void))secondaryHandler {
    [self.spinner stopAnimating];
    self.spinner.hidden = YES;
    self.glyphLabel.hidden = glyph.length == 0;
    self.glyphLabel.text = glyph ?: @"";
    self.titleLabel.hidden = title.length == 0;
    self.titleLabel.text = title ?: @"";
    self.messageLabel.hidden = message.length == 0;
    self.messageLabel.font = RSFont(15.0, UIFontWeightRegular);
    self.messageLabel.textColor = RSMutedColor();
    self.messageLabel.text = message ?: @"";

    self.primaryHandler = primaryHandler;
    self.secondaryHandler = secondaryHandler;
    self.primaryButton.hidden = primaryTitle.length == 0;
    [self.primaryButton setTitle:primaryTitle ?: @"" forState:UIControlStateNormal];
    self.secondaryButton.hidden = secondaryTitle.length == 0;
    [self.secondaryButton setTitle:secondaryTitle ?: @"" forState:UIControlStateNormal];
    [self setNeedsLayout];
}

- (void)primaryTapped {
    if (self.primaryHandler != nil) {
        self.primaryHandler();
    }
}

- (void)secondaryTapped {
    if (self.secondaryHandler != nil) {
        self.secondaryHandler();
    }
}

@end

#pragma mark - RSRemoteImageView

@implementation RSRemoteImageView

- (void)loadPath:(nullable NSString *)path placeholder:(nullable UIImage *)placeholder {
    self.imagePath = path;
    self.image = placeholder;
    if (path.length == 0) {
        return;
    }
    __weak typeof(self) weakSelf = self;
    [[RSImageLoader sharedLoader] loadImageForPath:path completion:^(UIImage * _Nullable image, BOOL fromCache) {
        (void)fromCache;
        RSRemoteImageView *strongSelf = weakSelf;
        if (strongSelf == nil) {
            return;
        }
        if (![strongSelf.imagePath isEqualToString:path]) {
            return; // cell was reused for another app
        }
        if (image != nil) {
            strongSelf.image = image;
        } else {
            strongSelf.image = placeholder;
        }
    }];
}

@end

#pragma mark - RSKeyValueRow

@interface RSKeyValueRow ()
@property (nonatomic, strong, readwrite) UILabel *keyLabel;
@property (nonatomic, strong, readwrite) UILabel *valueLabel;
@end

@implementation RSKeyValueRow

+ (instancetype)rowWithKey:(NSString *)key value:(NSString *)value {
    return [self rowWithKey:key value:value valueColor:nil];
}

+ (instancetype)rowWithKey:(NSString *)key value:(NSString *)value valueColor:(nullable UIColor *)color {
    RSKeyValueRow *row = [[RSKeyValueRow alloc] initWithFrame:CGRectZero];
    row.translatesAutoresizingMaskIntoConstraints = NO;
    row.keyLabel.text = [key uppercaseString];
    [row setValue:value color:color];
    return row;
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        _keyLabel = RSLabel(@"", RSMonoFont(10.5, YES), RSMutedColor(), 0);
        _valueLabel = RSLabel(@"", RSFont(14.5, UIFontWeightMedium), RSInkColor(), 0);

        UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[_keyLabel, _valueLabel]];
        stack.translatesAutoresizingMaskIntoConstraints = NO;
        stack.axis = UILayoutConstraintAxisVertical;
        stack.alignment = UIStackViewAlignmentFill;
        stack.spacing = 1.0;
        [self addSubview:stack];
        [NSLayoutConstraint activateConstraints:@[
            [stack.topAnchor constraintEqualToAnchor:self.topAnchor],
            [stack.leadingAnchor constraintEqualToAnchor:self.leadingAnchor],
            [stack.trailingAnchor constraintEqualToAnchor:self.trailingAnchor],
            [stack.bottomAnchor constraintEqualToAnchor:self.bottomAnchor],
        ]];
    }
    return self;
}

- (void)setValue:(NSString *)value color:(nullable UIColor *)color {
    self.valueLabel.text = value ?: @"—";
    self.valueLabel.textColor = color ?: RSInkColor();
}

@end

#pragma mark - RSFormField

@interface RSFormField ()
@property (nonatomic, strong, readwrite) UILabel *captionLabel;
@property (nonatomic, strong, readwrite) UITextField *textField;
@end

@implementation RSFormField

+ (instancetype)fieldWithCaption:(NSString *)caption placeholder:(NSString *)placeholder {
    RSFormField *field = [[RSFormField alloc] initWithFrame:CGRectZero];
    field.translatesAutoresizingMaskIntoConstraints = NO;
    field.captionLabel.text = [caption uppercaseString];
    field.textField.placeholder = placeholder;
    NSDictionary *attrs = @{
        NSFontAttributeName: RSFont(14.5, UIFontWeightRegular),
        NSForegroundColorAttributeName: RSSoftTextColor(),
    };
    field.textField.attributedPlaceholder = [[NSAttributedString alloc] initWithString:(placeholder ?: @"") attributes:attrs];
    return field;
}

- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.translatesAutoresizingMaskIntoConstraints = NO;
        _captionLabel = RSLabel(@"", RSMonoFont(10.5, YES), RSMutedColor(), 1);
        _textField = [[UITextField alloc] initWithFrame:CGRectZero];
        _textField.translatesAutoresizingMaskIntoConstraints = NO;
        _textField.font = RSFont(15.0, UIFontWeightRegular);
        _textField.textColor = RSInkColor();
        _textField.tintColor = RSOrangeColor();
        _textField.backgroundColor = [UIColor whiteColor];
        _textField.layer.cornerRadius = 8.0;
        _textField.layer.borderWidth = 1.0;
        _textField.layer.borderColor = RSLineColor().CGColor;
        _textField.autocorrectionType = UITextAutocorrectionTypeNo;
        _textField.autocapitalizationType = UITextAutocapitalizationTypeNone;
        _textField.spellCheckingType = UITextSpellCheckingTypeNo;
        _textField.clearButtonMode = UITextFieldViewModeWhileEditing;
        _textField.returnKeyType = UIReturnKeyDone;
        UIView *pad = [[UIView alloc] initWithFrame:CGRectMake(0, 0, 10, 40)];
        _textField.leftView = pad;
        _textField.leftViewMode = UITextFieldViewModeAlways;
        [_textField.heightAnchor constraintEqualToConstant:40.0].active = YES;

        UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[_captionLabel, _textField]];
        stack.translatesAutoresizingMaskIntoConstraints = NO;
        stack.axis = UILayoutConstraintAxisVertical;
        stack.alignment = UIStackViewAlignmentFill;
        stack.spacing = 5.0;
        [self addSubview:stack];
        [NSLayoutConstraint activateConstraints:@[
            [stack.topAnchor constraintEqualToAnchor:self.topAnchor],
            [stack.leadingAnchor constraintEqualToAnchor:self.leadingAnchor],
            [stack.trailingAnchor constraintEqualToAnchor:self.trailingAnchor],
            [stack.bottomAnchor constraintEqualToAnchor:self.bottomAnchor],
        ]];
    }
    return self;
}

@end
