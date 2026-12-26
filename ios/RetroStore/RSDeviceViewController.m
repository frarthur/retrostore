#import "RSDeviceViewController.h"
#import "RSAPIClient.h"
#import "RSFormatter.h"
#import "RSServerSettingsViewController.h"
#import "RSSettings.h"
#import "RSTheme.h"
#import "RSViews.h"

@interface RSDeviceViewController () <UITextFieldDelegate>
@property (nonatomic, strong) UIScrollView *scrollView;
@property (nonatomic, strong) UIStackView *stack;

// Status card (rebuilt on every state change)
@property (nonatomic, strong) RSCardView *statusCard;

// Config card
@property (nonatomic, strong) RSCardView *configCard;
@property (nonatomic, strong) UISegmentedControl *backendControl;
@property (nonatomic, strong) RSFormField *hostField;
@property (nonatomic, strong) RSFormField *portField;
@property (nonatomic, strong) RSFormField *userField;
@property (nonatomic, strong) RSFormField *passwordField;
@property (nonatomic, strong) UILabel *modeHelpLabel;
@property (nonatomic, strong) RSButton *testButton;
@property (nonatomic, strong) RSButton *saveButton;
@property (nonatomic, strong) RSInsetLabel *resultBox;

// Server card
@property (nonatomic, strong) UILabel *serverLabel;

// State
@property (nonatomic, strong, nullable) RSDeviceConfig *config;
@property (nonatomic, strong, nullable) RSDeviceStatus *status;
@property (nonatomic, strong, nullable) NSError *statusError;
@property (nonatomic, assign) BOOL loadingStatus;
@property (nonatomic, assign) BOOL testing;
@property (nonatomic, assign) BOOL saving;
@property (nonatomic, assign) BOOL hasLoaded;
@property (nonatomic, assign) BOOL configLoaded;
@property (nonatomic, copy, nullable) NSString *loadedServerURL;
@property (nonatomic, assign) NSUInteger statusSeq;
@property (nonatomic, assign) NSUInteger configSeq;
@property (nonatomic, assign) NSUInteger actionSeq;
@property (nonatomic, assign) BOOL saveStatusFollowUp;
@end

@implementation RSDeviceViewController

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = RSPaperColor();
    self.edgesForExtendedLayout = UIRectEdgeNone;
    self.title = @"Appareil";
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"Serveur"
                                                                              style:UIBarButtonItemStylePlain
                                                                             target:self
                                                                             action:@selector(presentServerSettings)];

    self.scrollView = [[UIScrollView alloc] initWithFrame:CGRectZero];
    self.scrollView.translatesAutoresizingMaskIntoConstraints = NO;
    self.scrollView.alwaysBounceVertical = YES;
    self.scrollView.keyboardDismissMode = UIScrollViewKeyboardDismissModeInteractive;
    [self.view addSubview:self.scrollView];
    [NSLayoutConstraint activateConstraints:@[
        [self.scrollView.topAnchor constraintEqualToAnchor:self.view.topAnchor],
        [self.scrollView.leadingAnchor constraintEqualToAnchor:self.view.leadingAnchor],
        [self.scrollView.trailingAnchor constraintEqualToAnchor:self.view.trailingAnchor],
        [self.scrollView.bottomAnchor constraintEqualToAnchor:self.view.bottomAnchor],
    ]];

    self.stack = [[UIStackView alloc] initWithFrame:CGRectZero];
    self.stack.translatesAutoresizingMaskIntoConstraints = NO;
    self.stack.axis = UILayoutConstraintAxisVertical;
    self.stack.alignment = UIStackViewAlignmentFill;
    self.stack.spacing = 14.0;
    [self.scrollView addSubview:self.stack];
    [NSLayoutConstraint activateConstraints:@[
        [self.stack.topAnchor constraintEqualToAnchor:self.scrollView.topAnchor constant:12.0],
        [self.stack.leadingAnchor constraintEqualToAnchor:self.scrollView.leadingAnchor constant:12.0],
        [self.stack.widthAnchor constraintEqualToAnchor:self.scrollView.widthAnchor constant:-24.0],
        [self.stack.bottomAnchor constraintEqualToAnchor:self.scrollView.bottomAnchor constant:-24.0],
    ]];

    [self buildStatusCard];
    [self buildConfigCard];
    [self buildServerCard];
    [self renderStatusCard];
    [self updateServerLabel];
    [self toggleFields];
    [self refreshButtonsEnabled];

    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(keyboardWillChange:)
                                                 name:UIKeyboardWillChangeFrameNotification
                                               object:nil];
    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(serverDidChange:)
                                                 name:RSServerDidChangeNotification
                                               object:nil];
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    NSString *current = [RSSettings sharedSettings].serverURLString;
    if (!self.hasLoaded || !self.configLoaded || self.loadedServerURL == nil || ![self.loadedServerURL isEqualToString:current]) {
        [self loadConfigAndStatus];
    }
}

#pragma mark - Construction

- (void)buildStatusCard {
    self.statusCard = [[RSCardView alloc] initWithTitle:@"État de l'appareil"];
    [self.stack addArrangedSubview:self.statusCard];
}

- (void)buildConfigCard {
    self.configCard = [[RSCardView alloc] initWithTitle:@"Réglages de l'appareil"];

    UILabel *backendCaption = RSLabel(@"MODE DE CONNEXION", RSMonoFont(10.5, YES), RSMutedColor(), 1);
    [self.configCard addArrangedSubview:backendCaption];
    self.backendControl = [[UISegmentedControl alloc] initWithItems:@[@"Simulé", @"SSH réel"]];
    self.backendControl.translatesAutoresizingMaskIntoConstraints = NO;
    self.backendControl.tintColor = RSOrangeColor();
    [self.backendControl setTitleTextAttributes:@{NSFontAttributeName: RSFont(13.5, UIFontWeightSemibold)} forState:UIControlStateNormal];
    [self.backendControl addTarget:self action:@selector(backendChanged:) forControlEvents:UIControlEventValueChanged];
    [self.backendControl.heightAnchor constraintEqualToConstant:36.0].active = YES;
    [self.configCard addArrangedSubview:self.backendControl];

    self.hostField = [RSFormField fieldWithCaption:@"Adresse IP de l'appareil" placeholder:@"192.168.1.50"];
    self.hostField.textField.keyboardType = UIKeyboardTypeURL;
    self.hostField.textField.returnKeyType = UIReturnKeyNext;
    self.hostField.textField.delegate = self;
    [self.configCard addArrangedSubview:self.hostField];

    self.portField = [RSFormField fieldWithCaption:@"Port SSH" placeholder:@"22"];
    self.portField.textField.keyboardType = UIKeyboardTypeNumberPad;
    self.portField.textField.delegate = self;
    self.portField.textField.clearButtonMode = UITextFieldViewModeNever;
    UIToolbar *numberToolbar = [[UIToolbar alloc] initWithFrame:CGRectMake(0, 0, 320, 44)];
    numberToolbar.barStyle = UIBarStyleDefault;
    numberToolbar.items = @[
        [[UIBarButtonItem alloc] initWithBarButtonSystemItem:UIBarButtonSystemItemFlexibleSpace target:nil action:nil],
        [[UIBarButtonItem alloc] initWithTitle:@"Terminé" style:UIBarButtonItemStyleDone target:self action:@selector(dismissKeyboard)],
    ];
    [numberToolbar sizeToFit];
    self.portField.textField.inputAccessoryView = numberToolbar;
    [self.configCard addArrangedSubview:self.portField];

    self.userField = [RSFormField fieldWithCaption:@"Utilisateur SSH" placeholder:@"root"];
    self.userField.textField.returnKeyType = UIReturnKeyNext;
    self.userField.textField.delegate = self;
    [self.configCard addArrangedSubview:self.userField];

    self.passwordField = [RSFormField fieldWithCaption:@"Mot de passe SSH" placeholder:@"Laisser vide pour conserver (alpine par défaut)"];
    self.passwordField.textField.secureTextEntry = YES;
    self.passwordField.textField.returnKeyType = UIReturnKeyDone;
    self.passwordField.textField.clearButtonMode = UITextFieldViewModeNever;
    self.passwordField.textField.delegate = self;
    [self.configCard addArrangedSubview:self.passwordField];

    self.modeHelpLabel = RSLabel(@"", RSFont(13.0, UIFontWeightRegular), RSMutedColor(), 0);
    [self.configCard addArrangedSubview:self.modeHelpLabel];

    UILabel *reminder = RSLabel(@"Sur l'appareil : active OpenSSH et AppSync Unified, règle Réglages > Général > Verrouillage auto sur Jamais pendant les installations, et garde l'écran allumé. Algorithmes legacy activés automatiquement : ssh-rsa, diffie-hellman-group14-sha1, aes128-cbc, hmac-sha1. Le mot de passe n'est jamais enregistré sur l'iPhone/iPad ni renvoyé par l'API.",
                                 RSFont(12.5, UIFontWeightRegular), RSMutedColor(), 0);
    [self.configCard addArrangedSubview:reminder];

    self.testButton = [RSButton buttonWithTitle:@"Tester la connexion" style:RSButtonStylePrimary];
    [self.testButton addTarget:self action:@selector(testTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.configCard addArrangedSubview:self.testButton];

    self.saveButton = [RSButton buttonWithTitle:@"Enregistrer" style:RSButtonStyleDark];
    [self.saveButton addTarget:self action:@selector(saveTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.configCard addArrangedSubview:self.saveButton];

    self.resultBox = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(11, 13, 11, 13)];
    self.resultBox.font = RSFont(13.5, UIFontWeightMedium);
    self.resultBox.layer.cornerRadius = 10.0;
    self.resultBox.layer.masksToBounds = YES;
    self.resultBox.hidden = YES;
    [self.configCard addArrangedSubview:self.resultBox];

    [self.stack addArrangedSubview:self.configCard];
}

- (void)buildServerCard {
    RSCardView *serverCard = [[RSCardView alloc] initWithTitle:@"Serveur RetroStore"];
    self.serverLabel = RSLabel(@"", RSFont(14.0, UIFontWeightMedium), RSInkColor(), 0);
    [serverCard addArrangedSubview:self.serverLabel];
    UILabel *help = RSLabel(@"Adresse du serveur auquel l'application est connectée. Modifie-la si l'ordinateur change d'adresse IP sur le réseau local.",
                            RSFont(12.5, UIFontWeightRegular), RSMutedColor(), 0);
    [serverCard addArrangedSubview:help];
    RSButton *button = [RSButton buttonWithTitle:@"Réglages du serveur" style:RSButtonStyleGhost];
    [button addTarget:self action:@selector(presentServerSettings) forControlEvents:UIControlEventTouchUpInside];
    [serverCard addArrangedSubview:button];
    [self.stack addArrangedSubview:serverCard];
}

- (void)updateServerLabel {
    self.serverLabel.text = [NSString stringWithFormat:@"Adresse actuelle : %@", [RSSettings sharedSettings].serverURLString];
}

#pragma mark - Status card rendering

- (void)clearCard:(RSCardView *)card {
    for (UIView *view in [card.stack.arrangedSubviews copy]) {
        [card.stack removeArrangedSubview:view];
        [view removeFromSuperview];
    }
    if (card.titleLabel != nil) {
        [card.stack addArrangedSubview:card.titleLabel];
    }
}

- (UIColor *)colorForBool:(nullable NSNumber *)value {
    if (value == nil) {
        return RSMutedColor();
    }
    return value.boolValue ? RSGreenInkColor() : RSRedColor();
}

- (void)renderStatusCard {
    [self clearCard:self.statusCard];
    RSCardView *card = self.statusCard;

    if (self.statusError != nil && (self.status == nil || !self.loadingStatus)) {
        RSInsetLabel *box = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(9, 11, 9, 11)];
        box.font = RSFont(13.0, UIFontWeightMedium);
        box.textColor = RSColorHex(0x8F2A2A);
        box.backgroundColor = RSErrorTintColor();
        box.layer.cornerRadius = 8.0;
        box.layer.masksToBounds = YES;
        box.text = [NSString stringWithFormat:@"Test impossible. %@", self.statusError.localizedDescription ?: @"Le serveur RetroStore ne répond pas."];
        [card addArrangedSubview:box];
    }

    if (self.loadingStatus) {
        UIActivityIndicatorView *spinner = [[UIActivityIndicatorView alloc] initWithActivityIndicatorStyle:UIActivityIndicatorViewStyleGray];
        [spinner startAnimating];
        UILabel *label = RSLabel(@"Connexion à l'appareil (jusqu'à quelques secondes en SSH)…", RSFont(13.5, UIFontWeightMedium), RSMutedColor(), 0);
        UIStackView *row = [[UIStackView alloc] initWithArrangedSubviews:@[spinner, label]];
        row.axis = UILayoutConstraintAxisHorizontal;
        row.alignment = UIStackViewAlignmentCenter;
        row.spacing = 10.0;
        [card addArrangedSubview:row];
    } else if (self.status != nil) {
        RSDeviceStatus *status = self.status;

        // LED + label + backend tag
        UIView *led = [[UIView alloc] initWithFrame:CGRectZero];
        led.translatesAutoresizingMaskIntoConstraints = NO;
        led.layer.cornerRadius = 5.0;
        [led.widthAnchor constraintEqualToConstant:10.0].active = YES;
        [led.heightAnchor constraintEqualToConstant:10.0].active = YES;
        if ([status.state isEqualToString:@"ready"]) {
            led.backgroundColor = RSMintColor();
        } else if ([status.state isEqualToString:@"transferred_only"]) {
            led.backgroundColor = RSYellowColor();
        } else if ([status.state isEqualToString:@"auth_failed"] || [status.state isEqualToString:@"error"]) {
            led.backgroundColor = RSRedColor();
        } else {
            led.backgroundColor = RSSoftTextColor();
        }

        UILabel *label = RSLabel(status.label.length > 0 ? status.label : @"État inconnu", RSFont(15.5, UIFontWeightBold), RSInkColor(), 2);
        [label setContentCompressionResistancePriority:UILayoutPriorityDefaultLow forAxis:UILayoutConstraintAxisHorizontal];
        RSTagView *backendTag = [RSTagView tagWithText:([status.backend isEqualToString:@"ssh"] ? @"SSH réel" : @"Simulé")
                                           background:([status.backend isEqualToString:@"ssh"] ? RSInkChipColor() : RSColorHex(0xE4DCCB))
                                           foreground:([status.backend isEqualToString:@"ssh"] ? RSCreamColor() : RSInkColor())];
        [backendTag setContentCompressionResistancePriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
        [backendTag setContentHuggingPriority:UILayoutPriorityRequired forAxis:UILayoutConstraintAxisHorizontal];
        UIStackView *header = [[UIStackView alloc] initWithArrangedSubviews:@[led, label, backendTag]];
        header.axis = UILayoutConstraintAxisHorizontal;
        header.alignment = UIStackViewAlignmentCenter;
        header.spacing = 8.0;
        [card addArrangedSubview:header];

        if (status.message.length > 0) {
            [card addArrangedSubview:RSLabel(status.message, RSFont(13.5, UIFontWeightRegular), RSMutedColor(), 0)];
        }

        NSString *ipainstallerValue = status.ipainstallerPath.length > 0 ? status.ipainstallerPath :
                                      (status.ipainstaller != nil && !status.ipainstaller.boolValue ? @"Absent" : @"Inconnu");
        UIColor *ipainstallerColor = status.ipainstaller == nil ? RSMutedColor() : (status.ipainstaller.boolValue ? RSGreenInkColor() : RSRedColor());
        NSString *checked = RSFormatDateISO(status.checkedAt);

        NSArray<RSKeyValueRow *> *rows = @[
            [RSKeyValueRow rowWithKey:@"Architecture" value:(status.arch.length > 0 ? status.arch : @"—")],
            [RSKeyValueRow rowWithKey:@"Version iOS" value:(status.iosVersion.length > 0 ? status.iosVersion : @"—")],
            [RSKeyValueRow rowWithKey:@"Jailbreak" value:RSYesNo(status.jailbreak) valueColor:[self colorForBool:status.jailbreak]],
            [RSKeyValueRow rowWithKey:@"Cydia" value:RSYesNo(status.cydia) valueColor:[self colorForBool:status.cydia]],
            [RSKeyValueRow rowWithKey:@"Filza" value:RSYesNo(status.filza) valueColor:[self colorForBool:status.filza]],
            [RSKeyValueRow rowWithKey:@"ipainstaller" value:ipainstallerValue valueColor:ipainstallerColor],
            [RSKeyValueRow rowWithKey:@"AppSync Unified" value:RSYesNo(status.appsync) valueColor:[self colorForBool:status.appsync]],
            [RSKeyValueRow rowWithKey:@"Espace libre" value:RSFormatBytes(status.freeBytes)],
            [RSKeyValueRow rowWithKey:@"Documents accessible" value:RSYesNo(status.docsWritable) valueColor:[self colorForBool:status.docsWritable]],
            [RSKeyValueRow rowWithKey:@"Dernière vérification" value:(checked.length > 0 ? checked : @"—")],
        ];
        for (RSKeyValueRow *row in rows) {
            [card addArrangedSubview:row];
        }

        if (status.errorCode.length > 0) {
            [card addArrangedSubview:RSLabel([@"Code d'erreur : " stringByAppendingString:status.errorCode],
                                             RSMonoFont(11.5, NO), RSMutedColor(), 0)];
        }
        if (status.notes.count > 0) {
            NSMutableArray<NSString *> *lines = [NSMutableArray array];
            for (NSString *note in status.notes) {
                [lines addObject:[@"• " stringByAppendingString:note]];
            }
            [card addArrangedSubview:RSLabel([lines componentsJoinedByString:@"\n"], RSFont(12.5, UIFontWeightRegular), RSMutedColor(), 0)];
        }
    } else if (self.statusError == nil) {
        [card addArrangedSubview:RSLabel(@"État inconnu. Appuie sur « Rafraîchir » pour tester l'appareil.", RSFont(13.5, UIFontWeightRegular), RSMutedColor(), 0)];
    }

    RSButton *refresh = [RSButton buttonWithTitle:@"Rafraîchir" style:RSButtonStyleGhost];
    refresh.enabled = !self.loadingStatus && !self.testing && !self.saving;
    [refresh addTarget:self action:@selector(refreshStatusTapped) forControlEvents:UIControlEventTouchUpInside];
    [card addArrangedSubview:refresh];
    [card setNeedsLayout];
    [card layoutIfNeeded];
}

#pragma mark - Config helpers

- (void)applyConfig:(RSDeviceConfig *)config {
    self.backendControl.selectedSegmentIndex = [config.backend isEqualToString:@"ssh"] ? 1 : 0;
    self.hostField.textField.text = config.host ?: @"";
    self.portField.textField.text = [NSString stringWithFormat:@"%ld", (long)(config.port > 0 ? config.port : 22)];
    self.userField.textField.text = config.username.length > 0 ? config.username : @"root";
    self.passwordField.textField.text = @"";
    [self toggleFields];
}

- (void)backendChanged:(UISegmentedControl *)sender {
    (void)sender;
    [self toggleFields];
}

- (NSString *)selectedBackend {
    return self.backendControl.selectedSegmentIndex == 1 ? @"ssh" : @"mock";
}

- (void)toggleFields {
    BOOL ssh = [[self selectedBackend] isEqualToString:@"ssh"];
    NSArray<RSFormField *> *fields = @[self.hostField, self.portField, self.userField, self.passwordField];
    for (RSFormField *field in fields) {
        field.textField.enabled = ssh;
        field.alpha = ssh ? 1.0 : 0.45;
    }
    if (ssh) {
        self.modeHelpLabel.text = @"Mode SSH réel : connexion à OpenSSH sur l'appareil (root / alpine par défaut), algorithmes legacy activés automatiquement (ssh-rsa, diffie-hellman-group14-sha1, aes128-cbc, hmac-sha1). Le mot de passe reste en mémoire du serveur, n'est jamais écrit sur disque ni renvoyé par l'API.";
    } else {
        self.modeHelpLabel.text = @"Mode simulé : aucun appareil n'est contacté. Le transfert et l'installation via ipainstaller sont simulés, ce qui permet de tester toute la boutique hors ligne.";
    }
}

- (NSString *)trimmedText:(UITextField *)field {
    return [field.text stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]] ?: @"";
}

- (nullable RSDeviceConfigPayload *)payloadWithError:(NSString **)errorMessage {
    RSDeviceConfigPayload *payload = [[RSDeviceConfigPayload alloc] init];
    payload.backend = [self selectedBackend];
    payload.host = [self trimmedText:self.hostField.textField];
    NSString *portText = [self trimmedText:self.portField.textField];
    NSInteger port = 22;
    BOOL portValid = YES;
    if (portText.length > 0) {
        NSScanner *scanner = [NSScanner scannerWithString:portText];
        NSInteger parsed = 0;
        if ([scanner scanInteger:&parsed] && scanner.isAtEnd) {
            port = parsed;
        } else {
            portValid = NO;
        }
    }
    payload.port = port;
    NSString *username = [self trimmedText:self.userField.textField];
    payload.username = username.length > 0 ? username : @"root";
    NSString *password = self.passwordField.textField.text;
    payload.password = password.length > 0 ? password : nil;

    if ([payload.backend isEqualToString:@"ssh"] && payload.host.length == 0) {
        if (errorMessage != NULL) {
            *errorMessage = @"Adresse IP ou nom d'hôte requis pour le mode SSH.";
        }
        return nil;
    }
    if (!portValid || payload.port < 1 || payload.port > 65535) {
        if (errorMessage != NULL) {
            *errorMessage = @"Le port SSH doit être compris entre 1 et 65535.";
        }
        return nil;
    }
    if (payload.username.length == 0) {
        if (errorMessage != NULL) {
            *errorMessage = @"Nom d'utilisateur SSH requis.";
        }
        return nil;
    }
    return payload;
}

- (void)showResultText:(NSString *)text kind:(NSInteger)kind {
    // kind: 0 = info, 1 = success, 2 = error
    if (kind == 1) {
        self.resultBox.backgroundColor = RSSuccessTintColor();
        self.resultBox.textColor = RSGreenInkColor();
    } else if (kind == 2) {
        self.resultBox.backgroundColor = RSErrorTintColor();
        self.resultBox.textColor = RSColorHex(0x8F2A2A);
    } else {
        self.resultBox.backgroundColor = RSInfoTintColor();
        self.resultBox.textColor = RSInfoInkColor();
    }
    self.resultBox.text = text;
    self.resultBox.hidden = text.length == 0;
}

/// Test/Save are only usable once the current server configuration has been loaded and no
/// request is in flight — never PUT an empty form that would wipe the server's SSH settings.
- (void)refreshButtonsEnabled {
    BOOL ready = self.configLoaded && self.config != nil && !self.loadingStatus && !self.testing && !self.saving;
    self.testButton.enabled = ready;
    self.saveButton.enabled = ready;
}

#pragma mark - Network

- (void)loadConfigAndStatus {
    self.loadedServerURL = [RSSettings sharedSettings].serverURLString;
    self.hasLoaded = YES;
    self.configSeq += 1;
    NSUInteger seq = self.configSeq;
    self.loadingStatus = YES;
    self.statusError = nil;
    [self updateServerLabel];
    [self refreshButtonsEnabled];
    [self renderStatusCard];

    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] deviceConfigWithCompletion:^(RSDeviceConfig * _Nullable config, NSError * _Nullable error) {
        RSDeviceViewController *strongSelf = weakSelf;
        if (strongSelf == nil || seq != strongSelf.configSeq) {
            return; // stale response (server changed or a newer reload started)
        }
        if (error != nil || config == nil) {
            strongSelf.loadingStatus = NO;
            strongSelf.configLoaded = NO;
            strongSelf.statusError = error ?: [NSError errorWithDomain:RSErrorDomain
                                                                  code:RSErrorCodeInvalidResponse
                                                              userInfo:@{NSLocalizedDescriptionKey: @"Configuration illisible."}];
            [strongSelf refreshButtonsEnabled];
            [strongSelf renderStatusCard];
            return;
        }
        strongSelf.config = config;
        strongSelf.configLoaded = YES;
        [strongSelf applyConfig:config];
        [strongSelf loadStatusWithRefresh:YES];
    }];
}

- (void)loadStatusWithRefresh:(BOOL)refresh {
    self.statusSeq += 1;
    NSUInteger seq = self.statusSeq;
    self.loadingStatus = YES;
    [self refreshButtonsEnabled];
    [self renderStatusCard];

    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] deviceStatusWithRefresh:refresh completion:^(RSDeviceStatus * _Nullable status, NSError * _Nullable error) {
        RSDeviceViewController *strongSelf = weakSelf;
        if (strongSelf == nil || seq != strongSelf.statusSeq) {
            return;
        }
        strongSelf.loadingStatus = NO;
        if (error != nil || status == nil) {
            strongSelf.statusError = error;
        } else {
            strongSelf.status = status;
            strongSelf.statusError = nil;
        }
        if (strongSelf.saveStatusFollowUp) {
            strongSelf.saveStatusFollowUp = NO;
            if (error == nil && status != nil) {
                BOOL good = [status isReachableState];
                NSMutableString *text = [NSMutableString stringWithFormat:@"Réglages enregistrés. %@ · %@",
                                         good ? @"Test réussi" : @"Test en échec", status.label ?: @"État inconnu"];
                if (status.message.length > 0) {
                    [text appendFormat:@"\n%@", status.message];
                }
                [strongSelf showResultText:text kind:(good ? 1 : 2)];
            } else {
                NSString *message = error.localizedDescription ?: @"Le serveur RetroStore ne répond pas.";
                [strongSelf showResultText:[NSString stringWithFormat:@"Réglages enregistrés, mais le test de l'appareil a échoué.\n%@", message] kind:2];
            }
        }
        [strongSelf refreshButtonsEnabled];
        [strongSelf renderStatusCard];
    }];
}

- (void)refreshStatusTapped {
    if (self.loadingStatus || self.testing || self.saving) {
        return;
    }
    self.statusError = nil;
    if (!self.configLoaded || self.config == nil) {
        // The initial config fetch failed earlier: reload config + status together.
        [self loadConfigAndStatus];
        return;
    }
    [self loadStatusWithRefresh:YES];
}

- (void)testTapped {
    if (self.testing || self.saving) {
        return;
    }
    [self.view endEditing:YES];
    NSString *validationError = nil;
    RSDeviceConfigPayload *payload = [self payloadWithError:&validationError];
    if (payload == nil) {
        [self showResultText:[NSString stringWithFormat:@"Test impossible. %@", validationError] kind:2];
        RSShowAlert(self, @"Réglages incomplets", validationError ?: @"Vérifie les champs.");
        return;
    }
    self.testing = YES;
    self.actionSeq += 1;
    NSUInteger seq = self.actionSeq;
    [self refreshButtonsEnabled];
    [self showResultText:@"Test de connexion en cours…" kind:0];

    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] testDeviceConfig:payload completion:^(RSDeviceStatus * _Nullable status, NSError * _Nullable error) {
        RSDeviceViewController *strongSelf = weakSelf;
        if (strongSelf == nil || seq != strongSelf.actionSeq) {
            return; // stale response (server changed meanwhile)
        }
        strongSelf.testing = NO;
        [strongSelf refreshButtonsEnabled];
        if (error != nil || status == nil) {
            NSString *message = error.localizedDescription ?: @"Le serveur RetroStore ne répond pas.";
            [strongSelf showResultText:[NSString stringWithFormat:@"Test impossible.\n%@", message] kind:2];
            RSShowAlert(strongSelf, @"Test impossible", message);
            return;
        }
        BOOL good = [status isReachableState];
        NSMutableArray<NSString *> *details = [NSMutableArray array];
        if (status.arch.length > 0) {
            [details addObject:[@"architecture : " stringByAppendingString:status.arch]];
        }
        if (status.iosVersion.length > 0) {
            [details addObject:[@"iOS : " stringByAppendingString:status.iosVersion]];
        }
        if (status.ipainstaller != nil) {
            [details addObject:[@"ipainstaller : " stringByAppendingString:RSYesNo(status.ipainstaller)]];
        }
        if (status.appsync != nil) {
            [details addObject:[@"AppSync : " stringByAppendingString:RSYesNo(status.appsync)]];
        }
        NSMutableString *text = [NSMutableString stringWithFormat:@"%@ · %@", good ? @"Test réussi" : @"Test en échec", status.label ?: @"État inconnu"];
        if (status.message.length > 0) {
            [text appendFormat:@"\n%@", status.message];
        }
        if (details.count > 0) {
            [text appendFormat:@"\n%@", [details componentsJoinedByString:@" · "]];
        }
        [strongSelf showResultText:text kind:(good ? 1 : 2)];
    }];
}

- (void)saveTapped {
    if (self.testing || self.saving) {
        return;
    }
    [self.view endEditing:YES];
    NSString *validationError = nil;
    RSDeviceConfigPayload *payload = [self payloadWithError:&validationError];
    if (payload == nil) {
        [self showResultText:[NSString stringWithFormat:@"Enregistrement impossible. %@", validationError] kind:2];
        RSShowAlert(self, @"Réglages incomplets", validationError ?: @"Vérifie les champs.");
        return;
    }
    self.saving = YES;
    self.saveStatusFollowUp = NO;
    self.actionSeq += 1;
    NSUInteger seq = self.actionSeq;
    [self refreshButtonsEnabled];
    [self showResultText:@"Enregistrement des réglages…" kind:0];

    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] updateDeviceConfig:payload completion:^(RSDeviceConfig * _Nullable config, NSError * _Nullable error) {
        RSDeviceViewController *strongSelf = weakSelf;
        if (strongSelf == nil || seq != strongSelf.actionSeq) {
            return; // stale response (server changed meanwhile)
        }
        strongSelf.saving = NO;
        if (error != nil || config == nil) {
            [strongSelf refreshButtonsEnabled];
            NSString *message = error.localizedDescription ?: @"Le serveur RetroStore ne répond pas.";
            [strongSelf showResultText:[NSString stringWithFormat:@"Enregistrement impossible.\n%@", message] kind:2];
            RSShowAlert(strongSelf, @"Enregistrement impossible", message);
            return;
        }
        strongSelf.config = config;
        strongSelf.configLoaded = YES;
        [strongSelf applyConfig:config];
        strongSelf.passwordField.textField.text = @"";
        strongSelf.saveStatusFollowUp = YES;
        [strongSelf showResultText:@"Enregistrement des réglages… Test de l'appareil…" kind:0];
        [strongSelf loadStatusWithRefresh:YES];
    }];
}

- (void)serverDidChange:(NSNotification *)notification {
    (void)notification;
    // Invalidate every in-flight response from the previous server.
    self.configSeq += 1;
    self.statusSeq += 1;
    self.actionSeq += 1;
    self.config = nil;
    self.configLoaded = NO;
    self.status = nil;
    self.statusError = nil;
    self.loadingStatus = NO;
    self.testing = NO;
    self.saving = NO;
    self.saveStatusFollowUp = NO;
    self.hasLoaded = NO;
    self.loadedServerURL = nil;
    self.resultBox.hidden = YES;
    [self updateServerLabel];
    [self refreshButtonsEnabled];
    if (self.isViewLoaded && self.view.window != nil) {
        [self loadConfigAndStatus];
    }
}

- (void)presentServerSettings {
    RSServerSettingsViewController *settings = [[RSServerSettingsViewController alloc] initWithFirstLaunch:NO];
    UINavigationController *navigation = [[UINavigationController alloc] initWithRootViewController:settings];
    [self presentViewController:navigation animated:YES completion:nil];
}

#pragma mark - Keyboard / UITextFieldDelegate

- (void)keyboardWillChange:(NSNotification *)notification {
    CGRect keyboardFrame = [notification.userInfo[UIKeyboardFrameEndUserInfoKey] CGRectValue];
    CGRect keyboardInView = [self.view convertRect:keyboardFrame fromView:nil];
    CGFloat overlap = MAX(0.0, CGRectGetMaxY(self.view.bounds) - CGRectGetMinY(keyboardInView));
    UIEdgeInsets insets = UIEdgeInsetsMake(0, 0, overlap, 0);
    self.scrollView.contentInset = insets;
    self.scrollView.scrollIndicatorInsets = insets;
}

- (void)dismissKeyboard {
    [self.view endEditing:YES];
}

- (void)textFieldDidBeginEditing:(UITextField *)textField {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.35 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        if (textField.window == nil) {
            return;
        }
        [self scrollFieldIntoView:textField];
    });
}

/// Scrolls the scroll view manually so the field clears the keyboard (scrollRectToVisible:
/// ignores contentInset on iOS 9).
- (void)scrollFieldIntoView:(UIView *)field {
    CGRect rect = [field convertRect:field.bounds toView:self.scrollView];
    CGFloat bottomInset = self.scrollView.contentInset.bottom;
    CGFloat visibleHeight = self.scrollView.bounds.size.height - bottomInset;
    CGFloat targetY = self.scrollView.contentOffset.y;
    if (CGRectGetMaxY(rect) + 16.0 > targetY + visibleHeight) {
        targetY = CGRectGetMaxY(rect) + 16.0 - visibleHeight;
    }
    if (CGRectGetMinY(rect) - 12.0 < targetY) {
        targetY = CGRectGetMinY(rect) - 12.0;
    }
    CGFloat maxY = MAX(0.0, self.scrollView.contentSize.height + bottomInset - self.scrollView.bounds.size.height);
    targetY = MAX(0.0, MIN(targetY, maxY));
    [self.scrollView setContentOffset:CGPointMake(0.0, targetY) animated:YES];
}

- (BOOL)textFieldShouldReturn:(UITextField *)textField {
    if (textField == self.hostField.textField) {
        [self.portField.textField becomeFirstResponder];
    } else if (textField == self.userField.textField) {
        [self.passwordField.textField becomeFirstResponder];
    } else {
        [textField resignFirstResponder];
    }
    return YES;
}

@end
