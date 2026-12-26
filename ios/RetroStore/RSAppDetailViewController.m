#import "RSAppDetailViewController.h"
#import "RSAPIClient.h"
#import "RSFormatter.h"
#import "RSJobMonitor.h"
#import "RSTheme.h"
#import "RSViews.h"

@interface RSAppDetailViewController ()
// Scroll content
@property (nonatomic, strong) UIScrollView *scrollView;
@property (nonatomic, strong) UIStackView *contentStack;

// Hero
@property (nonatomic, strong) RSCardView *heroCard;
@property (nonatomic, strong) RSRemoteImageView *iconView;
@property (nonatomic, strong) UILabel *eyebrowLabel;
@property (nonatomic, strong) UILabel *titleLabel;
@property (nonatomic, strong) UILabel *developerLabel;
@property (nonatomic, strong) RSFlowView *tagsFlow;
@property (nonatomic, strong) RSButton *installButton;
@property (nonatomic, strong) UILabel *installNoteLabel;
@property (nonatomic, strong) RSInsetLabel *detailErrorLabel;

// Job panel
@property (nonatomic, strong) RSCardView *jobCard;
@property (nonatomic, strong) RSTagView *jobStatusTag;
@property (nonatomic, strong) UILabel *jobMetaLabel;
@property (nonatomic, strong) RSProgressBar *jobProgressBar;
@property (nonatomic, strong) UILabel *jobMessageLabel;
@property (nonatomic, strong) RSInsetLabel *jobErrorLabel;
@property (nonatomic, strong) UILabel *jobInspectionLabel;
@property (nonatomic, strong) RSInsetLabel *jobResultLabel;
@property (nonatomic, strong) UIStackView *jobActionsRow;
@property (nonatomic, strong) RSButton *cancelButton;
@property (nonatomic, strong) RSButton *retryButton;
@property (nonatomic, strong) RSButton *jobsButton;
@property (nonatomic, strong) RSJob *job;
@property (nonatomic, strong, nullable) NSTimer *jobTimer;
@property (nonatomic, assign) BOOL pollingJob;
@property (nonatomic, assign) BOOL canceling;

// Info / description / screenshots
@property (nonatomic, strong) RSCardView *infoCard;
@property (nonatomic, strong) RSCardView *descCard;
@property (nonatomic, strong) UILabel *descLabel;
@property (nonatomic, strong) RSCardView *shotsCard;
@property (nonatomic, strong) UIScrollView *shotsScroll;
@property (nonatomic, strong) UIStackView *shotsStack;

// State
@property (nonatomic, strong) RSAppRecord *record;
@property (nonatomic, copy, nullable) NSString *installErrorMessage;
@property (nonatomic, assign) BOOL installingRequest;
@property (nonatomic, assign) NSUInteger detailSeq;
@property (nonatomic, copy) NSString *targetIos;
@end

@implementation RSAppDetailViewController

- (instancetype)initWithRecord:(RSAppRecord *)record {
    self = [super initWithNibName:nil bundle:nil];
    if (self) {
        _record = record;
        _targetIos = @"9.3.5";
    }
    return self;
}

- (void)dealloc {
    [self.jobTimer invalidate];
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = RSPaperColor();
    self.edgesForExtendedLayout = UIRectEdgeNone;
    self.title = self.record.title;

    self.scrollView = [[UIScrollView alloc] initWithFrame:CGRectZero];
    self.scrollView.translatesAutoresizingMaskIntoConstraints = NO;
    self.scrollView.alwaysBounceVertical = YES;
    self.scrollView.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    [self.view addSubview:self.scrollView];
    [NSLayoutConstraint activateConstraints:@[
        [self.scrollView.topAnchor constraintEqualToAnchor:self.view.topAnchor],
        [self.scrollView.leadingAnchor constraintEqualToAnchor:self.view.leadingAnchor],
        [self.scrollView.trailingAnchor constraintEqualToAnchor:self.view.trailingAnchor],
        [self.scrollView.bottomAnchor constraintEqualToAnchor:self.view.bottomAnchor],
    ]];

    self.contentStack = [[UIStackView alloc] initWithFrame:CGRectZero];
    self.contentStack.translatesAutoresizingMaskIntoConstraints = NO;
    self.contentStack.axis = UILayoutConstraintAxisVertical;
    self.contentStack.alignment = UIStackViewAlignmentFill;
    self.contentStack.spacing = 14.0;
    [self.scrollView addSubview:self.contentStack];
    [NSLayoutConstraint activateConstraints:@[
        [self.contentStack.topAnchor constraintEqualToAnchor:self.scrollView.topAnchor constant:12.0],
        [self.contentStack.leadingAnchor constraintEqualToAnchor:self.scrollView.leadingAnchor constant:12.0],
        [self.contentStack.widthAnchor constraintEqualToAnchor:self.scrollView.widthAnchor constant:-24.0],
        [self.contentStack.bottomAnchor constraintEqualToAnchor:self.scrollView.bottomAnchor constant:-24.0],
    ]];

    [self buildHeroCard];
    [self buildJobCard];
    [self buildInfoCard];
    [self buildDescriptionCard];
    [self buildScreenshotsCard];

    self.detailErrorLabel = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(9, 11, 9, 11)];
    self.detailErrorLabel.font = RSFont(12.5, UIFontWeightMedium);
    self.detailErrorLabel.textColor = RSColorHex(0x8F2A2A);
    self.detailErrorLabel.backgroundColor = RSErrorTintColor();
    self.detailErrorLabel.layer.cornerRadius = 10.0;
    self.detailErrorLabel.layer.masksToBounds = YES;
    self.detailErrorLabel.hidden = YES;
    [self.contentStack insertArrangedSubview:self.detailErrorLabel atIndex:1];

    [self applyRecord];
    [self refreshJobFromMonitor];
    [self loadDetail];
}

- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    if (self.job == nil) {
        [self refreshJobFromMonitor];
    }
    if (self.job != nil && !self.job.active) {
        self.canceling = NO;
    }
    if (self.job.active) {
        [self startJobPolling];
    }
}

- (void)viewWillDisappear:(BOOL)animated {
    [super viewWillDisappear:animated];
    [self stopJobPolling];
}

#pragma mark - Construction

- (void)buildHeroCard {
    self.heroCard = [[RSCardView alloc] initWithTitle:nil dark:YES];
    self.heroCard.backgroundColor = RSInkColor();
    self.heroCard.layer.borderColor = RSInkColor().CGColor;

    self.iconView = [[RSRemoteImageView alloc] initWithFrame:CGRectZero];
    self.iconView.translatesAutoresizingMaskIntoConstraints = NO;
    self.iconView.contentMode = UIViewContentModeScaleAspectFit;
    self.iconView.backgroundColor = RSInkPanelColor();
    self.iconView.layer.cornerRadius = 16.0;
    self.iconView.layer.borderWidth = 2.0;
    self.iconView.layer.borderColor = RSInkChipColor().CGColor;
    self.iconView.clipsToBounds = YES;
    [NSLayoutConstraint activateConstraints:@[
        [self.iconView.widthAnchor constraintEqualToConstant:86.0],
        [self.iconView.heightAnchor constraintEqualToConstant:86.0],
    ]];

    self.eyebrowLabel = RSLabel(@"", RSMonoFont(11.0, YES), RSMintBrightColor(), 0);
    self.titleLabel = RSLabel(@"", RSFont(22.0, UIFontWeightHeavy), RSCreamColor(), 0);
    self.developerLabel = RSLabel(@"", RSFont(13.5, UIFontWeightMedium), RSColorHex(0xC3CAE0), 0);

    UIStackView *nameStack = [[UIStackView alloc] initWithArrangedSubviews:@[self.eyebrowLabel, self.titleLabel, self.developerLabel]];
    nameStack.axis = UILayoutConstraintAxisVertical;
    nameStack.alignment = UIStackViewAlignmentFill;
    nameStack.spacing = 3.0;

    UIStackView *topRow = [[UIStackView alloc] initWithArrangedSubviews:@[self.iconView, nameStack]];
    topRow.axis = UILayoutConstraintAxisHorizontal;
    topRow.alignment = UIStackViewAlignmentTop;
    topRow.spacing = 12.0;
    [self.heroCard addArrangedSubview:topRow];

    self.tagsFlow = [[RSFlowView alloc] initWithFrame:CGRectZero];
    [self.heroCard addArrangedSubview:self.tagsFlow];

    self.installButton = [RSButton buttonWithTitle:@"Installer sur l'appareil" style:RSButtonStylePrimary];
    [self.installButton addTarget:self action:@selector(installTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.heroCard addArrangedSubview:self.installButton];

    self.installNoteLabel = RSLabel(@"", RSFont(13.0, UIFontWeightRegular), RSColorHex(0xC3CAE0), 0);
    [self.heroCard addArrangedSubview:self.installNoteLabel];

    [self.contentStack addArrangedSubview:self.heroCard];
}

- (void)buildJobCard {
    self.jobCard = [[RSCardView alloc] initWithTitle:@"Installation"];
    self.jobCard.hidden = YES;

    self.jobStatusTag = [RSTagView tagWithText:@"En attente" background:RSOrangeColor() foreground:[UIColor whiteColor]];
    self.jobMetaLabel = RSLabel(@"", RSFont(12.0, UIFontWeightRegular), RSMutedColor(), 1);
    UIStackView *statusRow = [[UIStackView alloc] initWithArrangedSubviews:@[self.jobStatusTag, self.jobMetaLabel]];
    statusRow.axis = UILayoutConstraintAxisHorizontal;
    statusRow.alignment = UIStackViewAlignmentCenter;
    statusRow.spacing = 8.0;
    [self.jobStatusTag setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.jobStatusTag setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
    [self.jobCard addArrangedSubview:statusRow];

    self.jobProgressBar = [[RSProgressBar alloc] initWithFrame:CGRectZero];
    [self.jobCard addArrangedSubview:self.jobProgressBar];

    self.jobMessageLabel = RSLabel(@"", RSFont(14.0, UIFontWeightMedium), RSInkColor(), 0);
    [self.jobCard addArrangedSubview:self.jobMessageLabel];

    self.jobErrorLabel = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(9, 11, 9, 11)];
    self.jobErrorLabel.font = RSFont(13.0, UIFontWeightMedium);
    self.jobErrorLabel.textColor = RSColorHex(0x8F2A2A);
    self.jobErrorLabel.backgroundColor = RSErrorTintColor();
    self.jobErrorLabel.layer.cornerRadius = 8.0;
    self.jobErrorLabel.layer.masksToBounds = YES;
    self.jobErrorLabel.hidden = YES;
    [self.jobCard addArrangedSubview:self.jobErrorLabel];

    self.jobInspectionLabel = RSLabel(@"", RSFont(12.0, UIFontWeightRegular), RSMutedColor(), 0);
    self.jobInspectionLabel.hidden = YES;
    [self.jobCard addArrangedSubview:self.jobInspectionLabel];

    self.jobResultLabel = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(9, 11, 9, 11)];
    self.jobResultLabel.font = RSFont(13.0, UIFontWeightMedium);
    self.jobResultLabel.layer.cornerRadius = 8.0;
    self.jobResultLabel.layer.masksToBounds = YES;
    self.jobResultLabel.hidden = YES;
    [self.jobCard addArrangedSubview:self.jobResultLabel];

    self.cancelButton = [RSButton buttonWithTitle:@"Annuler" style:RSButtonStyleGhost];
    [self.cancelButton addTarget:self action:@selector(cancelTapped) forControlEvents:UIControlEventTouchUpInside];
    self.retryButton = [RSButton buttonWithTitle:@"Relancer" style:RSButtonStylePrimary];
    [self.retryButton addTarget:self action:@selector(retryTapped) forControlEvents:UIControlEventTouchUpInside];
    self.jobsButton = [RSButton buttonWithTitle:@"Voir la file" style:RSButtonStyleDark];
    [self.jobsButton addTarget:self action:@selector(showJobsTapped) forControlEvents:UIControlEventTouchUpInside];
    self.jobActionsRow = [[UIStackView alloc] initWithArrangedSubviews:@[self.cancelButton, self.retryButton, self.jobsButton]];
    self.jobActionsRow.axis = UILayoutConstraintAxisHorizontal;
    self.jobActionsRow.alignment = UIStackViewAlignmentFill;
    self.jobActionsRow.distribution = UIStackViewDistributionFillEqually;
    self.jobActionsRow.spacing = 8.0;
    [self.jobCard addArrangedSubview:self.jobActionsRow];

    [self.contentStack addArrangedSubview:self.jobCard];
}

- (void)buildInfoCard {
    self.infoCard = [[RSCardView alloc] initWithTitle:@"Fiche technique"];
    [self.contentStack addArrangedSubview:self.infoCard];
}

- (void)buildDescriptionCard {
    self.descCard = [[RSCardView alloc] initWithTitle:@"À propos"];
    self.descLabel = RSLabel(@"", RSFont(15.0, UIFontWeightRegular), RSInkColor(), 0);
    [self.descCard addArrangedSubview:self.descLabel];
    [self.contentStack addArrangedSubview:self.descCard];
}

- (void)buildScreenshotsCard {
    self.shotsCard = [[RSCardView alloc] initWithTitle:@"Captures d'écran"];
    self.shotsCard.hidden = YES;

    self.shotsScroll = [[UIScrollView alloc] initWithFrame:CGRectZero];
    self.shotsScroll.translatesAutoresizingMaskIntoConstraints = NO;
    self.shotsScroll.showsHorizontalScrollIndicator = YES;
    self.shotsScroll.alwaysBounceHorizontal = YES;
    [self.shotsScroll.heightAnchor constraintEqualToConstant:300.0].active = YES;
    [self.shotsCard addArrangedSubview:self.shotsScroll];

    self.shotsStack = [[UIStackView alloc] initWithFrame:CGRectZero];
    self.shotsStack.translatesAutoresizingMaskIntoConstraints = NO;
    self.shotsStack.axis = UILayoutConstraintAxisHorizontal;
    self.shotsStack.alignment = UIStackViewAlignmentFill;
    self.shotsStack.spacing = 8.0;
    [self.shotsScroll addSubview:self.shotsStack];
    [NSLayoutConstraint activateConstraints:@[
        [self.shotsStack.topAnchor constraintEqualToAnchor:self.shotsScroll.topAnchor],
        [self.shotsStack.leadingAnchor constraintEqualToAnchor:self.shotsScroll.leadingAnchor],
        [self.shotsStack.bottomAnchor constraintEqualToAnchor:self.shotsScroll.bottomAnchor],
        [self.shotsStack.heightAnchor constraintEqualToAnchor:self.shotsScroll.heightAnchor],
    ]];
    [self.contentStack addArrangedSubview:self.shotsCard];
}

#pragma mark - Loading detail

- (void)loadDetail {
    self.detailSeq += 1;
    NSUInteger seq = self.detailSeq;
    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] appDetailForProvider:self.record.provider
                                               appId:self.record.appId
                                          completion:^(RSAppRecord * _Nullable record, NSError * _Nullable error) {
        RSAppDetailViewController *strongSelf = weakSelf;
        if (strongSelf == nil || seq != strongSelf.detailSeq) {
            return;
        }
        if (error != nil || record == nil) {
            strongSelf.detailErrorLabel.text = [NSString stringWithFormat:@"Impossible de charger la fiche complète : %@\nLes informations affichées proviennent de la liste.",
                                                error.localizedDescription ?: @"erreur inconnue."];
            strongSelf.detailErrorLabel.hidden = NO;
            return;
        }
        strongSelf.detailErrorLabel.hidden = YES;
        strongSelf.record = record;
        strongSelf.title = record.title;
        [strongSelf applyRecord];
    }];
}

#pragma mark - Applying the record

- (void)applyRecord {
    RSAppRecord *app = self.record;
    NSString *eyebrow = RSProviderLongName(app.provider);
    if (app.genre.length > 0) {
        eyebrow = [eyebrow stringByAppendingFormat:@" · %@", app.genre];
    }
    self.eyebrowLabel.text = [eyebrow uppercaseString];
    self.titleLabel.text = app.title;
    self.developerLabel.text = app.developer.length > 0 ? app.developer : @"Développeur inconnu";
    [self.iconView loadPath:app.iconPath placeholder:[UIImage imageNamed:@"placeholder"]];

    // Badges
    NSMutableArray<RSTagView *> *tags = [NSMutableArray array];
    if ([app isCompatible]) {
        [tags addObject:[RSTagView tagWithText:@"Compatible iOS 9 (32-bit)" background:RSMintBrightColor() foreground:RSInkColor()]];
    } else if ([app isIncompatible]) {
        [tags addObject:[RSTagView tagWithText:@"Incompatible iOS 9" background:RSRedColor() foreground:[UIColor whiteColor]]];
    } else {
        [tags addObject:[RSTagView tagWithText:@"Compatibilité à vérifier" background:RSYellowColor() foreground:RSInkColor()]];
    }
    if (app.version.length > 0) {
        [tags addObject:[RSTagView tagWithText:[@"v" stringByAppendingString:app.version] background:RSInkChipColor() foreground:RSCreamColor()]];
    }
    if (app.size != nil && app.size.doubleValue > 0) {
        [tags addObject:[RSTagView tagWithText:RSFormatBytes(app.size) background:RSInkChipColor() foreground:RSCreamColor()]];
    }
    if (app.minIos.length > 0) {
        [tags addObject:[RSTagView tagWithText:[NSString stringWithFormat:@"iOS %@+", app.minIos] background:RSInkChipColor() foreground:RSCreamColor()]];
    }
    if (app.architectures.count > 0) {
        [tags addObject:[RSTagView tagWithText:[app.architectures componentsJoinedByString:@" / "] background:RSInkChipColor() foreground:RSCreamColor()]];
    }
    if (app.genre.length > 0) {
        [tags addObject:[RSTagView tagWithText:app.genre background:RSOrangeColor() foreground:[UIColor whiteColor]]];
    }
    [self.tagsFlow setTags:tags];

    [self applyInstallState];
    [self rebuildInfoCard];
    [self applyDescription];
    [self rebuildScreenshots];
}

- (void)applyInstallState {
    RSAppRecord *app = self.record;
    BOOL canInstall = [app canInstall];
    NSString *title;
    NSString *note;
    BOOL noteIsError = NO;

    if ([app isIncompatible]) {
        title = @"Incompatible avec iOS 9";
        note = [@"Installation désactivée : " stringByAppendingString:(app.compatibilityNote.length > 0 ? app.compatibilityNote : @"cette application n'est pas compatible avec iOS 9 32 bits.")];
        noteIsError = YES;
    } else if (app.installable != nil && !app.installable.boolValue) {
        canInstall = NO;
        title = @"Copie non installable";
        note = app.compatibilityNote.length > 0 ? app.compatibilityNote : @"Cette copie archivée n'est pas installable.";
        noteIsError = YES;
    } else if ([app isCompatible]) {
        title = @"Installer sur l'appareil";
        note = @"Le paquet IPA est téléchargé, vérifié (ZIP, Info.plist, Mach-O) puis transféré à l'appareil configuré. Il est supprimé de l'appareil après installation réussie.";
    } else {
        title = @"Télécharger, analyser et installer";
        note = [NSString stringWithFormat:@"Compatibilité inconnue avant analyse : RetroStore vérifie la présence d'une tranche armv7 et un iOS minimum ≤ %@, et refuse l'installation si l'IPA est incompatible. Rien n'est transféré dans ce cas.", self.targetIos];
    }

    self.installButton.enabled = canInstall && !self.installingRequest;
    [self.installButton setTitle:(self.installingRequest ? @"Envoi de la demande…" : title) forState:UIControlStateNormal];

    if (self.installErrorMessage.length > 0) {
        self.installNoteLabel.text = self.installErrorMessage;
        self.installNoteLabel.textColor = RSColorHex(0xFFB4A8);
    } else {
        self.installNoteLabel.text = note;
        self.installNoteLabel.textColor = noteIsError ? RSColorHex(0xFFB4A8) : RSColorHex(0xC3CAE0);
    }
}

- (void)rebuildInfoCard {
    for (UIView *view in [self.infoCard.stack.arrangedSubviews copy]) {
        [self.infoCard.stack removeArrangedSubview:view];
        [view removeFromSuperview];
    }
    if (self.infoCard.titleLabel != nil) {
        [self.infoCard.stack addArrangedSubview:self.infoCard.titleLabel];
    }
    RSAppRecord *app = self.record;

    NSString *architectures = app.architectures.count > 0 ? [app.architectures componentsJoinedByString:@", "] : @"Inconnues avant analyse";
    NSString *minIos = app.minIos.length > 0 ? [@"iOS " stringByAppendingString:app.minIos] : @"Inconnu";
    NSArray<RSKeyValueRow *> *rows = @[
        [RSKeyValueRow rowWithKey:@"Fournisseur" value:RSProviderLongName(app.provider)],
        [RSKeyValueRow rowWithKey:@"Développeur" value:(app.developer.length > 0 ? app.developer : @"—")],
        [RSKeyValueRow rowWithKey:@"Genre" value:(app.genre.length > 0 ? app.genre : @"—")],
        [RSKeyValueRow rowWithKey:@"Identifiant" value:(app.bundleId.length > 0 ? app.bundleId : @"—")],
        [RSKeyValueRow rowWithKey:@"Version" value:(app.version.length > 0 ? app.version : @"—")],
        [RSKeyValueRow rowWithKey:@"Taille" value:RSFormatBytes(app.size)],
        [RSKeyValueRow rowWithKey:@"iOS minimum" value:minIos],
        [RSKeyValueRow rowWithKey:@"Architectures" value:architectures],
    ];
    for (RSKeyValueRow *row in rows) {
        [self.infoCard.stack addArrangedSubview:row];
    }

    if (app.compatibilityNote.length > 0) {
        RSInsetLabel *noteBox = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(9, 11, 9, 11)];
        noteBox.font = RSFont(13.0, UIFontWeightMedium);
        noteBox.layer.cornerRadius = 8.0;
        noteBox.layer.masksToBounds = YES;
        noteBox.text = app.compatibilityNote;
        if ([app isCompatible]) {
            noteBox.backgroundColor = RSSuccessTintColor();
            noteBox.textColor = RSGreenInkColor();
        } else if ([app isIncompatible]) {
            noteBox.backgroundColor = RSErrorTintColor();
            noteBox.textColor = RSColorHex(0x8F2A2A);
        } else {
            noteBox.backgroundColor = RSWarnTintColor();
            noteBox.textColor = RSAmberInkColor();
        }
        [self.infoCard.stack addArrangedSubview:noteBox];
    }

    if ([app sourceLinkURL] != nil) {
        RSButton *sourceButton = [RSButton buttonWithTitle:@"Voir la fiche source ↗" style:RSButtonStyleGhost];
        [sourceButton addTarget:self action:@selector(openSourceTapped) forControlEvents:UIControlEventTouchUpInside];
        [self.infoCard.stack addArrangedSubview:sourceButton];
    }
}

- (void)applyDescription {
    NSString *text = self.record.appDescription;
    if (text.length == 0) {
        text = @"Aucune description fournie pour cette application.";
    }
    self.descLabel.attributedText = RSBodyAttributedString(text, RSFont(15.0, UIFontWeightRegular), RSInkColor());
}

- (void)rebuildScreenshots {
    for (UIView *view in [self.shotsStack.arrangedSubviews copy]) {
        [self.shotsStack removeArrangedSubview:view];
        [view removeFromSuperview];
    }
    NSArray<NSString *> *shots = self.record.screenshots;
    self.shotsCard.hidden = shots.count == 0;
    for (NSString *path in shots) {
        UIView *frame = [[UIView alloc] initWithFrame:CGRectZero];
        frame.translatesAutoresizingMaskIntoConstraints = NO;
        frame.backgroundColor = RSInkColor();
        frame.layer.cornerRadius = 10.0;
        frame.layer.masksToBounds = YES;
        [frame.widthAnchor constraintEqualToConstant:176.0].active = YES;
        [frame.heightAnchor constraintEqualToConstant:300.0].active = YES;

        RSRemoteImageView *imageView = [[RSRemoteImageView alloc] initWithFrame:CGRectZero];
        imageView.translatesAutoresizingMaskIntoConstraints = NO;
        imageView.contentMode = UIViewContentModeScaleAspectFit;
        imageView.backgroundColor = RSInkColor();
        [frame addSubview:imageView];
        [NSLayoutConstraint activateConstraints:@[
            [imageView.topAnchor constraintEqualToAnchor:frame.topAnchor],
            [imageView.leadingAnchor constraintEqualToAnchor:frame.leadingAnchor],
            [imageView.trailingAnchor constraintEqualToAnchor:frame.trailingAnchor],
            [imageView.bottomAnchor constraintEqualToAnchor:frame.bottomAnchor],
        ]];
        [imageView loadPath:path placeholder:nil];
        [self.shotsStack addArrangedSubview:frame];
    }
}

#pragma mark - Actions

- (void)openSourceTapped {
    NSURL *url = [self.record sourceLinkURL];
    if (url != nil) {
        [[UIApplication sharedApplication] openURL:url];
    }
}

- (void)installTapped {
    if (self.installingRequest || ![self.record canInstall]) {
        return;
    }
    self.installingRequest = YES;
    self.installErrorMessage = nil;
    [self applyInstallState];

    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] installProvider:self.record.provider appId:self.record.appId completion:^(RSInstallResponse * _Nullable response, NSError * _Nullable error) {
        RSAppDetailViewController *strongSelf = weakSelf;
        if (strongSelf == nil) {
            return;
        }
        strongSelf.installingRequest = NO;
        if (error != nil || response == nil) {
            NSString *message = error.localizedDescription ?: @"Erreur inconnue.";
            strongSelf.installErrorMessage = [@"Installation impossible : " stringByAppendingString:message];
            [strongSelf applyInstallState];
            RSShowAlert(strongSelf, @"Installation impossible", message);
            return;
        }
        [strongSelf applyInstallState];
        strongSelf.canceling = NO;
        strongSelf.job = response.job;
        [strongSelf updateJobPanel];
        // If the user already navigated away (tab switch / back) do not leave a timer running
        // off-screen: viewWillAppear restarts polling when the detail is shown again.
        if (strongSelf.view.window != nil) {
            [strongSelf startJobPolling];
        }
        [[RSJobMonitor sharedMonitor] refreshNow];
    }];
}

- (void)retryTapped {
    [self installTapped];
}

- (void)cancelTapped {
    RSJob *job = self.job;
    if (job == nil || !job.canCancel || self.canceling) {
        return;
    }
    self.canceling = YES;
    [self updateJobPanel];
    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] cancelJobWithId:job.jobId completion:^(RSJob * _Nullable updated, NSError * _Nullable error) {
        RSAppDetailViewController *strongSelf = weakSelf;
        if (strongSelf == nil) {
            return;
        }
        strongSelf.canceling = NO;
        if (error != nil) {
            [strongSelf updateJobPanel];
            RSShowAlert(strongSelf, @"Annulation impossible", error.localizedDescription);
            return;
        }
        if (updated != nil) {
            strongSelf.job = updated;
        }
        [strongSelf updateJobPanel];
        [[RSJobMonitor sharedMonitor] refreshNow];
        if (strongSelf.job.active) {
            [strongSelf pollJob];
        } else {
            [strongSelf stopJobPolling];
        }
    }];
}

- (void)showJobsTapped {
    self.tabBarController.selectedIndex = 1;
}

#pragma mark - Job panel

- (void)refreshJobFromMonitor {
    RSJobMonitor *monitor = [RSJobMonitor sharedMonitor];
    if (!monitor.loaded) {
        return;
    }
    RSJob *latest = [monitor latestJobForProvider:self.record.provider appId:self.record.appId];
    if (latest != nil && self.job == nil) {
        self.job = latest;
        [self updateJobPanel];
        if (latest.active) {
            [self startJobPolling];
        }
    }
}

- (void)startJobPolling {
    [self stopJobPolling];
    if (self.job == nil || !self.job.active) {
        return;
    }
    self.jobTimer = [NSTimer timerWithTimeInterval:1.1 target:self selector:@selector(pollTimerFired:) userInfo:nil repeats:YES];
    [[NSRunLoop mainRunLoop] addTimer:self.jobTimer forMode:NSRunLoopCommonModes];
}

- (void)stopJobPolling {
    [self.jobTimer invalidate];
    self.jobTimer = nil;
}

- (void)pollTimerFired:(NSTimer *)timer {
    (void)timer;
    [self pollJob];
}

- (void)pollJob {
    if (self.pollingJob || self.job == nil) {
        return;
    }
    self.pollingJob = YES;
    NSString *jobId = self.job.jobId;
    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] jobWithId:jobId completion:^(RSJob * _Nullable job, NSError * _Nullable error) {
        RSAppDetailViewController *strongSelf = weakSelf;
        if (strongSelf == nil) {
            return;
        }
        strongSelf.pollingJob = NO;
        if (strongSelf.job == nil || ![strongSelf.job.jobId isEqualToString:jobId]) {
            return;
        }
        if (job != nil) {
            strongSelf.job = job;
            [strongSelf updateJobPanel];
            if (!job.active) {
                [strongSelf stopJobPolling];
                [[RSJobMonitor sharedMonitor] refreshNow];
            }
        } else if (error != nil && error.code == 404) {
            [strongSelf stopJobPolling];
        }
    }];
}

- (void)updateJobPanel {
    RSJob *job = self.job;
    if (job == nil) {
        self.jobCard.hidden = YES;
        return;
    }
    self.jobCard.hidden = NO;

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
    } else if ([job.status isEqualToString:@"queued"]) {
        fill = RSOrangeColor();
        tagBackground = RSOrangeColor();
        tagForeground = [UIColor whiteColor];
    }
    [self.jobStatusTag setText:RSJobStatusLabel(job.status) background:tagBackground foreground:tagForeground];
    NSString *shortId = job.jobId.length > 8 ? [job.jobId substringToIndex:8] : job.jobId;
    self.jobMetaLabel.text = [NSString stringWithFormat:@"Tâche %@ · %@", shortId, RSFormatDateISO(job.createdAt)];
    self.jobProgressBar.fillColor = fill;
    [self.jobProgressBar setProgress:(CGFloat)MAX(0, MIN(100, job.progress)) / 100.0 animated:YES];
    self.jobMessageLabel.text = job.message.length > 0 ? job.message : @"…";

    self.jobErrorLabel.hidden = job.error.length == 0;
    self.jobErrorLabel.text = job.error;

    self.jobInspectionLabel.hidden = job.inspection == nil;
    self.jobInspectionLabel.text = job.inspection != nil ? [job.inspection summaryText] : @"";

    // Result box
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
    self.jobResultLabel.hidden = (resultText.length == 0);
    if (resultText.length > 0) {
        self.jobResultLabel.text = resultText;
        self.jobResultLabel.backgroundColor = resultBackground;
        self.jobResultLabel.textColor = resultForeground;
    }

    // Buttons
    self.cancelButton.hidden = !(job.canCancel || self.canceling);
    self.cancelButton.enabled = !self.canceling;
    [self.cancelButton setTitle:(self.canceling ? @"Annulation…" : @"Annuler") forState:UIControlStateNormal];
    self.retryButton.hidden = !([job canRetry] && !self.installingRequest);
    [self.retryButton setTitle:@"Relancer" forState:UIControlStateNormal];
    self.jobsButton.hidden = NO;
    [self.jobCard setNeedsLayout];
    [self.jobCard layoutIfNeeded];
}

@end
