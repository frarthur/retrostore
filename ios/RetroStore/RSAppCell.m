#import "RSAppCell.h"
#import "RSFormatter.h"
#import "RSTheme.h"
#import "RSViews.h"

@interface RSAppCell ()
@property (nonatomic, strong) RSRemoteImageView *iconView;
@property (nonatomic, strong) UILabel *developerLabel;
@property (nonatomic, strong) UILabel *metaLabel;
@property (nonatomic, strong) UILabel *genreLabel;
@property (nonatomic, copy, readwrite) NSString *recordKey;
@end

@implementation RSAppCell

- (instancetype)initWithStyle:(UITableViewCellStyle)style reuseIdentifier:(NSString *)reuseIdentifier {
    self = [super initWithStyle:style reuseIdentifier:reuseIdentifier];
    if (self) {
        self.backgroundColor = [UIColor clearColor];
        self.contentView.backgroundColor = [UIColor clearColor];
        self.selectionStyle = UITableViewCellSelectionStyleDefault;
        self.separatorInset = UIEdgeInsetsMake(0, 82, 0, 12);

        _iconView = [[RSRemoteImageView alloc] initWithFrame:CGRectZero];
        _iconView.translatesAutoresizingMaskIntoConstraints = NO;
        _iconView.contentMode = UIViewContentModeScaleAspectFit;
        _iconView.backgroundColor = RSCardColor();
        _iconView.layer.cornerRadius = 12.0;
        _iconView.layer.borderWidth = 1.0;
        _iconView.layer.borderColor = RSLineColor().CGColor;
        _iconView.clipsToBounds = YES;
        [self.contentView addSubview:_iconView];

        _titleLabel = RSLabel(@"", RSFont(16.0, UIFontWeightBold), RSInkColor(), 2);
        _developerLabel = RSLabel(@"", RSFont(12.0, UIFontWeightRegular), RSMutedColor(), 1);
        _metaLabel = RSLabel(@"", RSFont(12.0, UIFontWeightMedium), RSColorHex(0x3C4566), 1);
        _compatLabel = RSLabel(@"", RSFont(12.0, UIFontWeightBold), RSGreenInkColor(), 1);
        _genreLabel = RSLabel(@"", RSFont(12.0, UIFontWeightRegular), RSMutedColor(), 1);
        [_compatLabel setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
        [_compatLabel setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
        [_genreLabel setContentCompressionResistancePriority:UILayoutPriorityDefaultLow forAxis:UILayoutConstraintAxisHorizontal];

        UIStackView *badgeRow = [[UIStackView alloc] initWithArrangedSubviews:@[_compatLabel, _genreLabel]];
        badgeRow.axis = UILayoutConstraintAxisHorizontal;
        badgeRow.alignment = UIStackViewAlignmentFirstBaseline;
        badgeRow.spacing = 6.0;

        UIStackView *textStack = [[UIStackView alloc] initWithArrangedSubviews:@[_titleLabel, _developerLabel, _metaLabel, badgeRow]];
        textStack.translatesAutoresizingMaskIntoConstraints = NO;
        textStack.axis = UILayoutConstraintAxisVertical;
        textStack.alignment = UIStackViewAlignmentFill;
        textStack.spacing = 2.0;
        [self.contentView addSubview:textStack];

        [NSLayoutConstraint activateConstraints:@[
            [_iconView.leadingAnchor constraintEqualToAnchor:self.contentView.leadingAnchor constant:12.0],
            [_iconView.centerYAnchor constraintEqualToAnchor:self.contentView.centerYAnchor],
            [_iconView.widthAnchor constraintEqualToConstant:60.0],
            [_iconView.heightAnchor constraintEqualToConstant:60.0],
            [_iconView.topAnchor constraintGreaterThanOrEqualToAnchor:self.contentView.topAnchor constant:9.0],
            [textStack.leadingAnchor constraintEqualToAnchor:_iconView.trailingAnchor constant:10.0],
            [textStack.trailingAnchor constraintEqualToAnchor:self.contentView.trailingAnchor constant:-12.0],
            [textStack.topAnchor constraintEqualToAnchor:self.contentView.topAnchor constant:9.0],
            [textStack.bottomAnchor constraintEqualToAnchor:self.contentView.bottomAnchor constant:-9.0],
        ]];
    }
    return self;
}

- (void)prepareForReuse {
    [super prepareForReuse];
    self.recordKey = @"";
    self.iconView.imagePath = nil;
    self.iconView.image = nil;
}

- (void)configureWithRecord:(RSAppRecord *)record providerName:(NSString *)providerName placeholder:(nullable UIImage *)placeholder {
    self.recordKey = [NSString stringWithFormat:@"%@:%@", record.provider, record.appId];
    self.titleLabel.text = record.title;
    self.developerLabel.text = record.developer.length > 0 ? record.developer : @"Développeur inconnu";

    NSMutableArray<NSString *> *meta = [NSMutableArray array];
    if (providerName.length > 0) {
        [meta addObject:providerName];
    }
    if (record.version.length > 0) {
        [meta addObject:[@"v" stringByAppendingString:record.version]];
    }
    if (record.size != nil && record.size.doubleValue > 0) {
        [meta addObject:RSFormatBytes(record.size)];
    }
    if (record.minIos.length > 0) {
        [meta addObject:[NSString stringWithFormat:@"iOS %@+", record.minIos]];
    }
    self.metaLabel.text = [meta componentsJoinedByString:@" · "];

    if ([record isCompatible]) {
        self.compatLabel.text = @"✓ Compatible iOS 9 · 32-bit";
        self.compatLabel.textColor = RSGreenInkColor();
    } else if ([record isIncompatible]) {
        self.compatLabel.text = @"✕ Incompatible iOS 9";
        self.compatLabel.textColor = RSRedColor();
    } else {
        self.compatLabel.text = @"⚠ Compatibilité à vérifier";
        self.compatLabel.textColor = RSAmberInkColor();
    }
    self.genreLabel.text = record.genre.length > 0 ? record.genre : @"";
    self.genreLabel.hidden = record.genre.length == 0;

    [self.iconView loadPath:record.iconPath placeholder:placeholder];
    self.accessibilityLabel = [NSString stringWithFormat:@"%@, %@", record.title, self.compatLabel.text ?: @""];
    [self setNeedsLayout];
}

@end
