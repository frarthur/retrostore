#import "RSJobCell.h"
#import "RSFormatter.h"
#import "RSTheme.h"
#import "RSViews.h"

@interface RSJobCell ()
@property (nonatomic, strong) UIView *card;
@property (nonatomic, strong) UIStackView *stack;
@property (nonatomic, strong) RSRemoteImageView *iconView;
@property (nonatomic, strong) UILabel *titleLabel;
@property (nonatomic, strong) UILabel *subLabel;
@property (nonatomic, strong) RSTagView *statusTag;
@property (nonatomic, strong) RSProgressBar *progressBar;
@property (nonatomic, strong) UILabel *messageLabel;
@property (nonatomic, strong) RSInsetLabel *errorLabel;
@property (nonatomic, strong) UILabel *inspectionLabel;
@property (nonatomic, strong) RSInsetLabel *resultLabel;
@property (nonatomic, strong) UILabel *metaLabel;
@property (nonatomic, strong) UIStackView *actionsRow;
@property (nonatomic, strong) RSButton *cancelButton;
@property (nonatomic, strong) RSButton *retryButton;
@end

@implementation RSJobCell

- (instancetype)initWithStyle:(UITableViewCellStyle)style reuseIdentifier:(NSString *)reuseIdentifier {
    self = [super initWithStyle:style reuseIdentifier:reuseIdentifier];
    if (self) {
        self.backgroundColor = [UIColor clearColor];
        self.contentView.backgroundColor = [UIColor clearColor];
        self.selectionStyle = UITableViewCellSelectionStyleNone;

        _card = [[UIView alloc] initWithFrame:CGRectZero];
        _card.translatesAutoresizingMaskIntoConstraints = NO;
        _card.backgroundColor = RSCardColor();
        _card.layer.cornerRadius = 14.0;
        _card.layer.borderWidth = 1.5;
        _card.layer.borderColor = RSLineColor().CGColor;
        [self.contentView addSubview:_card];

        _iconView = [[RSRemoteImageView alloc] initWithFrame:CGRectZero];
        _iconView.translatesAutoresizingMaskIntoConstraints = NO;
        _iconView.contentMode = UIViewContentModeScaleAspectFit;
        _iconView.backgroundColor = RSPaperColor();
        _iconView.layer.cornerRadius = 10.0;
        _iconView.layer.borderWidth = 1.0;
        _iconView.layer.borderColor = RSLineColor().CGColor;
        _iconView.clipsToBounds = YES;
        [_iconView.widthAnchor constraintEqualToConstant:48.0].active = YES;
        [_iconView.heightAnchor constraintEqualToConstant:48.0].active = YES;

        _titleLabel = RSLabel(@"", RSFont(15.0, UIFontWeightBold), RSInkColor(), 2);
        _subLabel = RSLabel(@"", RSFont(11.5, UIFontWeightRegular), RSMutedColor(), 1);
        UIStackView *titleStack = [[UIStackView alloc] initWithArrangedSubviews:@[_titleLabel, _subLabel]];
        titleStack.axis = UILayoutConstraintAxisVertical;
        titleStack.alignment = UIStackViewAlignmentFill;
        titleStack.spacing = 1.0;

        _statusTag = [RSTagView tagWithText:@"En attente" background:RSOrangeColor() foreground:[UIColor whiteColor]];
        [_statusTag setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
        [_statusTag setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];

        UIStackView *topRow = [[UIStackView alloc] initWithArrangedSubviews:@[_iconView, titleStack, _statusTag]];
        topRow.axis = UILayoutConstraintAxisHorizontal;
        topRow.alignment = UIStackViewAlignmentCenter;
        topRow.spacing = 10.0;

        _progressBar = [[RSProgressBar alloc] initWithFrame:CGRectZero];
        _messageLabel = RSLabel(@"", RSFont(13.5, UIFontWeightMedium), RSInkColor(), 0);

        _errorLabel = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(8, 10, 8, 10)];
        _errorLabel.font = RSFont(12.5, UIFontWeightMedium);
        _errorLabel.textColor = RSColorHex(0x8F2A2A);
        _errorLabel.backgroundColor = RSErrorTintColor();
        _errorLabel.layer.cornerRadius = 8.0;
        _errorLabel.layer.masksToBounds = YES;

        _inspectionLabel = RSLabel(@"", RSFont(12.0, UIFontWeightRegular), RSMutedColor(), 0);

        _resultLabel = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(8, 10, 8, 10)];
        _resultLabel.font = RSFont(12.5, UIFontWeightMedium);
        _resultLabel.layer.cornerRadius = 8.0;
        _resultLabel.layer.masksToBounds = YES;

        _metaLabel = RSLabel(@"", RSFont(11.5, UIFontWeightRegular), RSMutedColor(), 0);

        _cancelButton = [RSButton buttonWithTitle:@"Annuler" style:RSButtonStyleGhost];
        [_cancelButton addTarget:self action:@selector(cancelTapped) forControlEvents:UIControlEventTouchUpInside];
        _retryButton = [RSButton buttonWithTitle:@"Relancer" style:RSButtonStylePrimary];
        [_retryButton addTarget:self action:@selector(retryTapped) forControlEvents:UIControlEventTouchUpInside];
        _actionsRow = [[UIStackView alloc] initWithArrangedSubviews:@[_cancelButton, _retryButton]];
        _actionsRow.axis = UILayoutConstraintAxisHorizontal;
        _actionsRow.alignment = UIStackViewAlignmentFill;
        _actionsRow.distribution = UIStackViewDistributionFillEqually;
        _actionsRow.spacing = 8.0;

        _stack = [[UIStackView alloc] initWithArrangedSubviews:@[topRow, _progressBar, _messageLabel, _errorLabel, _inspectionLabel, _resultLabel, _metaLabel, _actionsRow]];
        _stack.translatesAutoresizingMaskIntoConstraints = NO;
        _stack.axis = UILayoutConstraintAxisVertical;
        _stack.alignment = UIStackViewAlignmentFill;
        _stack.spacing = 8.0;
        [_card addSubview:_stack];

        [NSLayoutConstraint activateConstraints:@[
            [_card.topAnchor constraintEqualToAnchor:self.contentView.topAnchor constant:6.0],
            [_card.leadingAnchor constraintEqualToAnchor:self.contentView.leadingAnchor constant:12.0],
            [_card.trailingAnchor constraintEqualToAnchor:self.contentView.trailingAnchor constant:-12.0],
            [_card.bottomAnchor constraintEqualToAnchor:self.contentView.bottomAnchor constant:-6.0],
            [_stack.topAnchor constraintEqualToAnchor:_card.topAnchor constant:14.0],
            [_stack.leadingAnchor constraintEqualToAnchor:_card.leadingAnchor constant:14.0],
            [_stack.trailingAnchor constraintEqualToAnchor:_card.trailingAnchor constant:-14.0],
            [_stack.bottomAnchor constraintEqualToAnchor:_card.bottomAnchor constant:-14.0],
        ]];
    }
    return self;
}

- (void)prepareForReuse {
    [super prepareForReuse];
    self.onCancel = nil;
    self.onRetry = nil;
    self.iconView.imagePath = nil;
    self.iconView.image = nil;
}

- (void)cancelTapped {
    if (self.onCancel != nil) {
        self.onCancel();
    }
}

- (void)retryTapped {
    if (self.onRetry != nil) {
        self.onRetry();
    }
}

- (void)configureWithJob:(RSJob *)job providerName:(NSString *)providerName placeholder:(nullable UIImage *)placeholder {
    NSString *title = job.appTitle;
    if (job.appVersion.length > 0) {
        title = [NSString stringWithFormat:@"%@ v%@", job.appTitle, job.appVersion];
    }
    self.titleLabel.text = title;
    self.subLabel.text = [NSString stringWithFormat:@"%@ · %@", providerName, RSFormatDateISO(job.createdAt)];
    [self.iconView loadPath:job.appIconPath placeholder:placeholder];

    UIColor *fill = RSOrangeColor();
    UIColor *tagBackground = RSOrangeColor();
    UIColor *tagForeground = [UIColor whiteColor];
    if ([job.status isEqualToString:@"completed"]) {
        fill = RSMintColor();
        tagBackground = RSMintBrightColor();
        tagForeground = RSInkColor();
    } else if ([job.status isEqualToString:@"transferred"]) {
        fill = RSYellowColor();
        tagBackground = RSYellowColor();
        tagForeground = RSInkColor();
    } else if ([job.status isEqualToString:@"failed"]) {
        fill = RSRedColor();
        tagBackground = RSRedColor();
        tagForeground = [UIColor whiteColor];
    } else if ([job.status isEqualToString:@"cancelled"]) {
        fill = RSColorHex(0xB9B1A0);
        tagBackground = RSColorHex(0xE4DCCB);
        tagForeground = RSInkColor();
    }
    [self.statusTag setText:RSJobStatusLabel(job.status) background:tagBackground foreground:tagForeground];
    self.progressBar.fillColor = fill;
    [self.progressBar setProgress:(CGFloat)MAX(0, MIN(100, job.progress)) / 100.0 animated:NO];
    self.messageLabel.text = job.message.length > 0 ? job.message : @"…";
    self.messageLabel.hidden = NO;

    self.errorLabel.hidden = job.error.length == 0;
    self.errorLabel.text = job.error;

    self.inspectionLabel.hidden = job.inspection == nil;
    self.inspectionLabel.text = job.inspection != nil ? [job.inspection summaryText] : @"";

    NSString *resultText = nil;
    UIColor *resultBackground = RSSuccessTintColor();
    UIColor *resultForeground = RSGreenInkColor();
    if (job.result != nil && [job.result.status isEqualToString:@"transferred"]) {
        resultText = [NSString stringWithFormat:@"Fichier transféré : %@\nOuvre Filza sur l'appareil, va dans /var/mobile/Documents puis installe le fichier IPA.",
                      job.result.remotePath.length > 0 ? job.result.remotePath : @"/var/mobile/Documents"];
        resultBackground = RSWarnTintColor();
        resultForeground = RSAmberInkColor();
    } else if (job.result != nil && [job.result.status isEqualToString:@"installed"]) {
        NSString *device = job.result.deviceLabel.length > 0 ? job.result.deviceLabel :
                           (job.result.deviceBackend.length > 0 ? job.result.deviceBackend : @"appareil");
        resultText = [@"Installé sur : " stringByAppendingString:device];
    } else if ([job.status isEqualToString:@"completed"]) {
        resultText = @"Installation terminée.";
    } else if ([job.status isEqualToString:@"transferred"]) {
        resultText = @"Transféré — ouvrez Filza pour installer l'IPA.";
        resultBackground = RSWarnTintColor();
        resultForeground = RSAmberInkColor();
    }
    self.resultLabel.hidden = (resultText.length == 0);
    if (resultText.length > 0) {
        self.resultLabel.text = resultText;
        self.resultLabel.backgroundColor = resultBackground;
        self.resultLabel.textColor = resultForeground;
    }

    NSMutableArray<NSString *> *meta = [NSMutableArray array];
    if (job.fileSize != nil && job.fileSize.doubleValue > 0) {
        [meta addObject:[@"paquet : " stringByAppendingString:RSFormatBytes(job.fileSize)]];
    }
    if (job.cacheHit) {
        [meta addObject:@"paquet réutilisé depuis le cache"];
    }
    if (job.filename.length > 0) {
        [meta addObject:[@"fichier : " stringByAppendingString:job.filename]];
    }
    if (job.finishedAt.length > 0) {
        NSString *date = RSFormatDateISO(job.finishedAt);
        if (date.length > 0) {
            [meta addObject:[@"terminé le " stringByAppendingString:date]];
        }
    }
    self.metaLabel.hidden = meta.count == 0;
    self.metaLabel.text = [meta componentsJoinedByString:@" · "];

    self.cancelButton.hidden = !job.canCancel;
    [self.cancelButton setTitle:@"Annuler" forState:UIControlStateNormal];
    self.retryButton.hidden = ![job canRetry];
    [self.retryButton setTitle:@"Relancer" forState:UIControlStateNormal];
    self.actionsRow.hidden = (self.cancelButton.hidden && self.retryButton.hidden);
    [self setNeedsLayout];
}

@end
