#import "RSServerSettingsViewController.h"
#import "RSAPIClient.h"
#import "RSFormatter.h"
#import "RSSettings.h"
#import "RSTheme.h"
#import "RSURLBuilder.h"
#import "RSViews.h"

@interface RSServerSettingsViewController () <UITextFieldDelegate>
@property (nonatomic, assign) BOOL firstLaunch;
@property (nonatomic, strong) UIScrollView *scrollView;
@property (nonatomic, strong) UIStackView *stack;
@property (nonatomic, strong) RSFormField *urlField;
@property (nonatomic, strong) RSButton *testButton;
@property (nonatomic, strong) RSInsetLabel *resultLabel;
@property (nonatomic, strong) UILabel *currentURLLabel;
@property (nonatomic, assign) BOOL testing;
@property (nonatomic, assign) NSUInteger testGeneration;
@end

@implementation RSServerSettingsViewController

- (instancetype)initWithFirstLaunch:(BOOL)firstLaunch {
    self = [super initWithNibName:nil bundle:nil];
    if (self) {
        _firstLaunch = firstLaunch;
    }
    return self;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = RSPaperColor();
    self.edgesForExtendedLayout = UIRectEdgeNone;
    self.title = self.firstLaunch ? @"Connexion au serveur" : @"Serveur RetroStore";

    UIBarButtonItem *saveItem = [[UIBarButtonItem alloc] initWithTitle:@"Enregistrer"
                                                                 style:UIBarButtonItemStyleDone
                                                                target:self
                                                                action:@selector(saveTapped)];
    self.navigationItem.rightBarButtonItem = saveItem;
    if (!self.firstLaunch) {
        UIBarButtonItem *cancelItem = [[UIBarButtonItem alloc] initWithTitle:@"Annuler"
                                                                       style:UIBarButtonItemStylePlain
                                                                      target:self
                                                                      action:@selector(cancelTapped)];
        self.navigationItem.leftBarButtonItem = cancelItem;
    }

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
        [self.stack.topAnchor constraintEqualToAnchor:self.scrollView.topAnchor constant:16.0],
        [self.stack.leadingAnchor constraintEqualToAnchor:self.scrollView.leadingAnchor constant:16.0],
        [self.stack.widthAnchor constraintEqualToAnchor:self.scrollView.widthAnchor constant:-32.0],
        [self.stack.bottomAnchor constraintEqualToAnchor:self.scrollView.bottomAnchor constant:-24.0],
    ]];

    // --- Brand / intro card -------------------------------------------------
    RSCardView *introCard = [[RSCardView alloc] initWithTitle:nil dark:YES];
    introCard.backgroundColor = RSInkColor();
    NSMutableAttributedString *brand = [[NSMutableAttributedString alloc] initWithString:@"RetroStore"
                                                                              attributes:@{
        NSFontAttributeName: RSMonoFont(25.0, YES),
        NSForegroundColorAttributeName: RSCreamColor(),
    }];
    [brand addAttribute:NSForegroundColorAttributeName value:RSOrangeColor() range:NSMakeRange(5, 5)];
    UILabel *brandLabel = RSLabel(nil, RSMonoFont(25.0, YES), RSCreamColor(), 1);
    brandLabel.attributedText = brand;
    [introCard addArrangedSubview:brandLabel];
    UILabel *intro = RSLabel(@"Connecte l'application au serveur RetroStore lancé sur ton ordinateur (WSL ou Windows) via le réseau local.",
                             RSFont(15.0, UIFontWeightMedium), RSCreamColor(), 0);
    intro.textColor = [RSCreamColor() colorWithAlphaComponent:0.88];
    [introCard addArrangedSubview:intro];
    UILabel *introNote = RSLabel(@"Lance scripts/serve_wsl.sh ou scripts/serve_windows.ps1 sur l'ordinateur, puis saisis l'adresse IP locale du PC et le port 8000.",
                                 RSFont(13.0, UIFontWeightRegular), RSColorHex(0xB9C0D8), 0);
    [introCard addArrangedSubview:introNote];
    [self.stack addArrangedSubview:introCard];

    // --- Address card -------------------------------------------------------
    RSCardView *addressCard = [[RSCardView alloc] initWithTitle:@"Adresse du serveur"];
    self.urlField = [RSFormField fieldWithCaption:@"Adresse du serveur (URL)"
                                      placeholder:RSDefaultServerURLString];
    self.urlField.textField.text = [RSSettings sharedSettings].serverURLString;
    self.urlField.textField.keyboardType = UIKeyboardTypeURL;
    self.urlField.textField.returnKeyType = UIReturnKeyDone;
    self.urlField.textField.delegate = self;
    [addressCard addArrangedSubview:self.urlField];

    UILabel *hint = RSLabel(@"Adresse par défaut : http://192.168.1.28:8000\nExemple : http://192.168.1.28:8000 ou http://192.168.1.42:8000",
                            RSFont(12.5, UIFontWeightRegular), RSMutedColor(), 0);
    [addressCard addArrangedSubview:hint];

    self.currentURLLabel = RSLabel(@"", RSMonoFont(11.5, NO), RSMutedColor(), 0);
    [self updateCurrentURLLabel];
    [addressCard addArrangedSubview:self.currentURLLabel];
    [self.stack addArrangedSubview:addressCard];

    // --- Test -----------------------------------------------------------------
    self.testButton = [RSButton buttonWithTitle:@"Tester la connexion" style:RSButtonStylePrimary];
    [self.testButton addTarget:self action:@selector(testTapped) forControlEvents:UIControlEventTouchUpInside];
    [self.stack addArrangedSubview:self.testButton];

    self.resultLabel = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(11, 13, 11, 13)];
    self.resultLabel.font = RSFont(14.0, UIFontWeightMedium);
    self.resultLabel.layer.cornerRadius = 10.0;
    self.resultLabel.layer.masksToBounds = YES;
    self.resultLabel.hidden = YES;
    [self.stack addArrangedSubview:self.resultLabel];

    // --- Help card ------------------------------------------------------------
    RSCardView *helpCard = [[RSCardView alloc] initWithTitle:@"Aide"];
    NSArray<NSString *> *tips = @[
        @"Le serveur et l'appareil doivent être connectés au même réseau Wi-Fi.",
        @"Le serveur RetroStore écoute sur le port 8000 par défaut.",
        @"Sur Windows, autorise Python dans le pare-feu (scripts/lan_setup.ps1).",
        @"L'adresse est enregistrée sur l'appareil et reste modifiable via le bouton « Serveur » de la boutique.",
        @"La connexion se fait en HTTP clair : utilise RetroStore uniquement sur un réseau de confiance.",
    ];
    for (NSString *tip in tips) {
        UILabel *line = RSLabel([@"• " stringByAppendingString:tip], RSFont(13.0, UIFontWeightRegular), RSMutedColor(), 0);
        [helpCard addArrangedSubview:line];
    }
    [self.stack addArrangedSubview:helpCard];

    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(keyboardWillChange:)
                                                 name:UIKeyboardWillChangeFrameNotification
                                               object:nil];
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    self.urlField.textField.text = [RSSettings sharedSettings].serverURLString;
    [self updateCurrentURLLabel];
}

- (void)updateCurrentURLLabel {
    self.currentURLLabel.text = [NSString stringWithFormat:@"Adresse enregistrée : %@", [RSSettings sharedSettings].serverURLString];
}

- (void)keyboardWillChange:(NSNotification *)notification {
    CGRect keyboardFrame = [notification.userInfo[UIKeyboardFrameEndUserInfoKey] CGRectValue];
    CGRect keyboardInView = [self.view convertRect:keyboardFrame fromView:nil];
    CGFloat overlap = MAX(0.0, CGRectGetMaxY(self.view.bounds) - CGRectGetMinY(keyboardInView));
    UIEdgeInsets insets = UIEdgeInsetsMake(0, 0, overlap, 0);
    self.scrollView.contentInset = insets;
    self.scrollView.scrollIndicatorInsets = insets;
}

#pragma mark - Actions

- (void)showResultText:(NSString *)text kind:(NSInteger)kind {
    // kind: 0 = info, 1 = success, 2 = error
    if (kind == 1) {
        self.resultLabel.backgroundColor = RSSuccessTintColor();
        self.resultLabel.textColor = RSGreenInkColor();
    } else if (kind == 2) {
        self.resultLabel.backgroundColor = RSErrorTintColor();
        self.resultLabel.textColor = RSColorHex(0x8F2A2A);
    } else {
        self.resultLabel.backgroundColor = RSInfoTintColor();
        self.resultLabel.textColor = RSInfoInkColor();
    }
    self.resultLabel.text = text;
    self.resultLabel.hidden = text.length == 0;
}

- (void)setControlsEnabled:(BOOL)enabled {
    self.testButton.enabled = enabled;
    self.navigationItem.rightBarButtonItem.enabled = enabled;
    self.urlField.textField.enabled = enabled;
}

- (void)testTapped {
    if (self.testing) {
        return;
    }
    [self.view endEditing:YES];
    NSString *raw = self.urlField.textField.text;
    NSString *normalized = RSNormalizeServerURL(raw);
    if (normalized.length == 0) {
        [self showResultText:@"Adresse invalide. Exemple : http://192.168.1.28:8000" kind:2];
        return;
    }
    self.testGeneration += 1;
    NSUInteger generation = self.testGeneration;
    self.testing = YES;
    [self setControlsEnabled:NO];
    [self showResultText:[NSString stringWithFormat:@"Test de connexion à %@…", normalized] kind:0];

    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] healthForServerURLString:normalized completion:^(RSHealth * _Nullable health, NSError * _Nullable error) {
        __strong typeof(weakSelf) strongSelf = weakSelf;
        if (strongSelf == nil || generation != strongSelf.testGeneration) {
            return;
        }
        strongSelf.testing = NO;
        [strongSelf setControlsEnabled:YES];
        if (error != nil || health == nil) {
            NSString *message = error.localizedDescription ?: @"Le serveur RetroStore ne répond pas.";
            [strongSelf showResultText:[NSString stringWithFormat:@"Connexion impossible.\n%@\nVérifie que le serveur est lancé et que l'appareil est sur le même Wi-Fi.", message]
                                  kind:2];
            return;
        }
        NSMutableArray<NSString *> *providerNames = [NSMutableArray array];
        for (NSString *providerId in health.providers) {
            [providerNames addObject:RSProviderShortName(providerId)];
        }
        NSString *providersText = providerNames.count > 0 ? [providerNames componentsJoinedByString:@", "] : @"aucun";
        NSString *deviceText = [health.deviceBackend isEqualToString:@"ssh"] ? @"SSH réel" : @"Simulé";
        NSString *text = [NSString stringWithFormat:@"Connexion réussie · %@ %@\nFournisseurs : %@\nAppareil configuré : %@ · cible iOS %@",
                          health.name.length > 0 ? health.name : @"RetroStore",
                          health.version,
                          providersText,
                          deviceText,
                          health.targetIos];
        [strongSelf showResultText:text kind:1];
    }];
}

- (void)saveTapped {
    if (self.testing) {
        return;
    }
    NSString *raw = self.urlField.textField.text;
    NSString *normalized = RSNormalizeServerURL(raw);
    if (normalized.length == 0) {
        RSShowAlert(self, @"Adresse invalide", @"Saisis une adresse comme http://192.168.1.28:8000");
        return;
    }
    [self.view endEditing:YES];
    if (![[RSSettings sharedSettings] setServerURLStringFromUserInput:normalized]) {
        RSShowAlert(self, @"Adresse invalide", @"Saisis une adresse comme http://192.168.1.28:8000");
        return;
    }
    [self dismiss];
}

- (void)cancelTapped {
    [self dismiss];
}

- (void)dismiss {
    void (^done)(void) = self.onDismiss;
    [self dismissViewControllerAnimated:YES completion:^{
        if (done != nil) {
            done();
        }
    }];
}

#pragma mark - UITextFieldDelegate

- (void)textFieldDidBeginEditing:(UITextField *)textField {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.35 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        if (textField.window == nil) {
            return;
        }
        [self scrollFieldIntoView:textField];
    });
}

/// Scrolls manually so the URL field clears the keyboard (scrollRectToVisible: ignores
/// contentInset on iOS 9). On the 320×568 iPod touch the field sits right under the keyboard.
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
    [textField resignFirstResponder];
    return YES;
}

@end
