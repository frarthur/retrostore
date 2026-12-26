#import "RSStoreViewController.h"
#import "RSAPIClient.h"
#import "RSAppCell.h"
#import "RSAppDetailViewController.h"
#import "RSFormatter.h"
#import "RSServerSettingsViewController.h"
#import "RSSettings.h"
#import "RSTheme.h"
#import "RSViews.h"

static const NSInteger RSStorePerPage = 12;

@interface RSStoreViewController () <UISearchBarDelegate, UITableViewDataSource, UITableViewDelegate>
// Header / chrome
@property (nonatomic, strong) UIView *headerView;
@property (nonatomic, strong) UISearchBar *searchBar;
@property (nonatomic, strong) UIScrollView *chipScroll;
@property (nonatomic, strong) UISwitch *compatSwitch;
@property (nonatomic, strong) UILabel *compatLabel;
@property (nonatomic, strong) UITableView *tableView;
@property (nonatomic, strong) UIRefreshControl *refreshControl;
@property (nonatomic, strong) RSEmptyStateView *stateView;
@property (nonatomic, strong, nullable) RSButton *loadMoreButton;

// Providers / filters
@property (nonatomic, copy) NSArray<RSProviderInfo *> *providers;
@property (nonatomic, copy) NSString *targetIos;
@property (nonatomic, copy) NSString *providerId;
@property (nonatomic, copy) NSString *query;
@property (nonatomic, assign) BOOL compatibleOnly;
@property (nonatomic, strong) NSMutableArray<UIButton *> *chipButtons;
@property (nonatomic, strong) NSMutableArray<NSString *> *chipIds;

// Results
@property (nonatomic, copy) NSArray<RSAppRecord *> *results;
@property (nonatomic, assign) NSInteger page;
@property (nonatomic, assign) NSInteger total;
@property (nonatomic, assign) BOOL hasMore;
@property (nonatomic, assign) BOOL loading;
@property (nonatomic, assign) BOOL loadingMore;
@property (nonatomic, assign) BOOL loadMoreFailed;
@property (nonatomic, assign) BOOL hasLoadedOnce;
@property (nonatomic, strong, nullable) NSError *lastError;
@property (nonatomic, strong, nullable) RSSearchResponse *lastResponse;
@property (nonatomic, assign) NSUInteger searchSeq;
@property (nonatomic, assign) NSUInteger providersSeq;
@property (nonatomic, copy, nullable) NSString *loadedServerURL;
@property (nonatomic, assign) CGFloat lastTableHeaderWidth;
@property (nonatomic, strong) UIImage *placeholderImage;
@end

@implementation RSStoreViewController

- (instancetype)initWithNibName:(NSString *)nibNameOrNil bundle:(NSBundle *)nibBundleOrNil {
    self = [super initWithNibName:nibNameOrNil bundle:nibBundleOrNil];
    if (self) {
        _providers = @[];
        _chipButtons = [NSMutableArray array];
        _chipIds = [NSMutableArray array];
        _results = @[];
        _providerId = @"all";
        _query = @"";
        _compatibleOnly = YES;
        _targetIos = @"9.3.5";
    }
    return self;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = RSPaperColor();
    self.edgesForExtendedLayout = UIRectEdgeNone;
    self.navigationItem.backBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"Retour"
                                                                             style:UIBarButtonItemStylePlain
                                                                            target:nil
                                                                            action:nil];
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"Serveur"
                                                                              style:UIBarButtonItemStylePlain
                                                                             target:self
                                                                             action:@selector(presentServerSettings)];
    self.placeholderImage = [UIImage imageNamed:@"placeholder"];

    [self buildNavigationTitle];
    [self buildHeader];
    [self buildTable];
    [self buildStateView];

    self.providers = [self fallbackProviders];
    [self rebuildChips];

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
    if (self.loadedServerURL == nil || ![self.loadedServerURL isEqualToString:current]) {
        [self reloadAll];
    }
}

- (void)buildNavigationTitle {
    NSString *title = @"RetroStore";
    NSMutableAttributedString *text = [[NSMutableAttributedString alloc] initWithString:title attributes:@{
        NSFontAttributeName: RSMonoFont(19.0, YES),
        NSForegroundColorAttributeName: RSCreamColor(),
    }];
    [text addAttribute:NSForegroundColorAttributeName value:RSOrangeColor() range:NSMakeRange(5, 5)];
    UILabel *label = RSLabel(nil, RSMonoFont(19.0, YES), RSCreamColor(), 1);
    label.attributedText = text;
    label.translatesAutoresizingMaskIntoConstraints = YES; // frame based UINavigationItem titleView
    [label sizeToFit];
    self.navigationItem.titleView = label;
}

#pragma mark - View construction

- (void)buildHeader {
    self.headerView = [[UIView alloc] initWithFrame:CGRectZero];
    self.headerView.backgroundColor = RSPaperColor();
    self.headerView.autoresizingMask = UIViewAutoresizingFlexibleWidth;
    [self.view addSubview:self.headerView];

    self.searchBar = [[UISearchBar alloc] initWithFrame:CGRectZero];
    self.searchBar.searchBarStyle = UISearchBarStyleMinimal;
    self.searchBar.placeholder = @"Rechercher une app…";
    self.searchBar.autocapitalizationType = UITextAutocapitalizationTypeNone;
    self.searchBar.autocorrectionType = UITextAutocorrectionTypeNo;
    self.searchBar.spellCheckingType = UITextSpellCheckingTypeNo;
    self.searchBar.returnKeyType = UIReturnKeySearch;
    self.searchBar.tintColor = RSOrangeColor();
    self.searchBar.delegate = self;
    self.searchBar.accessibilityLabel = @"Rechercher une application";
    [self.headerView addSubview:self.searchBar];

    self.chipScroll = [[UIScrollView alloc] initWithFrame:CGRectZero];
    self.chipScroll.showsHorizontalScrollIndicator = NO;
    self.chipScroll.alwaysBounceHorizontal = YES;
    self.chipScroll.backgroundColor = [UIColor clearColor];
    [self.headerView addSubview:self.chipScroll];

    self.compatSwitch = [[UISwitch alloc] initWithFrame:CGRectZero];
    self.compatSwitch.onTintColor = RSMintColor();
    self.compatSwitch.on = self.compatibleOnly;
    [self.compatSwitch addTarget:self action:@selector(compatChanged:) forControlEvents:UIControlEventValueChanged];
    self.compatSwitch.accessibilityLabel = @"Compatibles iOS 9 (32-bit)";
    [self.headerView addSubview:self.compatSwitch];

    self.compatLabel = RSLabel(@"Compatibles iOS 9 (32-bit)", RSFont(14.0, UIFontWeightSemibold), RSInkColor(), 1);
    [self.headerView addSubview:self.compatLabel];
}

- (void)buildTable {
    self.tableView = [[UITableView alloc] initWithFrame:CGRectZero style:UITableViewStylePlain];
    self.tableView.backgroundColor = RSPaperColor();
    self.tableView.separatorColor = RSLineColor();
    self.tableView.dataSource = self;
    self.tableView.delegate = self;
    self.tableView.rowHeight = UITableViewAutomaticDimension;
    self.tableView.estimatedRowHeight = 108.0;
    self.tableView.keyboardDismissMode = UIScrollViewKeyboardDismissModeOnDrag;
    self.tableView.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    [self.tableView registerClass:[RSAppCell class] forCellReuseIdentifier:@"RSAppCell"];
    [self.view addSubview:self.tableView];

    self.refreshControl = [[UIRefreshControl alloc] init];
    self.refreshControl.tintColor = RSOrangeColor();
    [self.refreshControl addTarget:self action:@selector(refreshPulled) forControlEvents:UIControlEventValueChanged];
    [self.tableView addSubview:self.refreshControl];
}

- (void)buildStateView {
    self.stateView = [[RSEmptyStateView alloc] initWithFrame:CGRectZero];
    self.stateView.translatesAutoresizingMaskIntoConstraints = YES;
    self.stateView.backgroundColor = RSPaperColor();
    self.stateView.hidden = YES;
    [self.view addSubview:self.stateView];
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    CGFloat width = self.view.bounds.size.width;
    CGFloat height = self.view.bounds.size.height;

    self.searchBar.frame = CGRectMake(0, 4.0, width, 46.0);
    CGFloat chipsY = CGRectGetMaxY(self.searchBar.frame) + 2.0;
    self.chipScroll.frame = CGRectMake(0, chipsY, width, 38.0);
    [self layoutChips];

    CGFloat filterY = chipsY + 38.0 + 2.0;
    self.compatSwitch.frame = CGRectMake(12.0, filterY + 3.0, 51.0, 31.0);
    CGFloat labelX = CGRectGetMaxX(self.compatSwitch.frame) + 8.0;
    self.compatLabel.frame = CGRectMake(labelX, filterY + 7.0, width - labelX - 12.0, 22.0);
    CGFloat headerHeight = filterY + 40.0;
    self.headerView.frame = CGRectMake(0, 0, width, headerHeight);

    self.tableView.frame = CGRectMake(0, headerHeight, width, MAX(0.0, height - headerHeight));
    self.stateView.frame = self.tableView.frame;

    if (fabs(self.lastTableHeaderWidth - width) > 0.5) {
        self.lastTableHeaderWidth = width;
        [self rebuildTableHeader];
    }
}

#pragma mark - Providers and chips

- (NSArray<RSProviderInfo *> *)fallbackProviders {
    NSArray<NSDictionary *> *dicts = @[
        @{@"id": @"demo", @"name": @"Démo (hors ligne)", @"offline": @YES, @"supports_compatibility_filter": @YES},
        @{@"id": @"legacystore", @"name": @"Legacy Store", @"supports_compatibility_filter": @YES},
        @{@"id": @"internetarchive", @"name": @"Internet Archive", @"supports_compatibility_filter": @NO},
    ];
    NSMutableArray<RSProviderInfo *> *items = [NSMutableArray array];
    for (NSDictionary *dict in dicts) {
        [items addObject:[[RSProviderInfo alloc] initWithDictionary:dict]];
    }
    return [items copy];
}

- (NSString *)shortNameForProvider:(RSProviderInfo *)provider {
    if ([provider.providerId isEqualToString:@"demo"]) {
        return @"Démo";
    }
    if ([provider.providerId isEqualToString:@"legacystore"]) {
        return @"Legacy Store";
    }
    if ([provider.providerId isEqualToString:@"internetarchive"]) {
        return @"Internet Archive";
    }
    return provider.name.length > 0 ? provider.name : provider.providerId;
}

- (void)rebuildChips {
    for (UIButton *button in self.chipButtons) {
        [button removeFromSuperview];
    }
    [self.chipButtons removeAllObjects];
    [self.chipIds removeAllObjects];

    NSMutableArray<NSString *> *titles = [NSMutableArray arrayWithObject:@"Tous"];
    [self.chipIds addObject:@"all"];
    for (RSProviderInfo *provider in self.providers) {
        if (provider.providerId.length == 0) {
            continue;
        }
        [self.chipIds addObject:provider.providerId];
        [titles addObject:[self shortNameForProvider:provider]];
    }
    for (NSUInteger index = 0; index < self.chipIds.count; index += 1) {
        UIButton *chip = [UIButton buttonWithType:UIButtonTypeCustom];
        chip.titleLabel.font = RSFont(13.0, UIFontWeightSemibold);
        chip.contentEdgeInsets = UIEdgeInsetsMake(6, 12, 6, 12);
        chip.layer.cornerRadius = 15.0;
        chip.layer.borderWidth = 1.5;
        chip.tag = (NSInteger)index;
        [chip setTitle:titles[index] forState:UIControlStateNormal];
        [chip addTarget:self action:@selector(chipTapped:) forControlEvents:UIControlEventTouchUpInside];
        [self.chipScroll addSubview:chip];
        [self.chipButtons addObject:chip];
    }
    if (![self.chipIds containsObject:self.providerId]) {
        self.providerId = @"all";
    }
    [self layoutChips];
}

- (void)layoutChips {
    CGFloat x = 12.0;
    for (NSUInteger index = 0; index < self.chipButtons.count; index += 1) {
        UIButton *chip = self.chipButtons[index];
        BOOL selected = index < self.chipIds.count && [self.chipIds[index] isEqualToString:self.providerId];
        if (selected) {
            chip.backgroundColor = RSOrangeColor();
            [chip setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
            chip.layer.borderColor = RSOrangeColor().CGColor;
        } else {
            chip.backgroundColor = RSCardColor();
            [chip setTitleColor:RSInkColor() forState:UIControlStateNormal];
            chip.layer.borderColor = RSLineColor().CGColor;
        }
        CGSize fit = [chip sizeThatFits:CGSizeMake(CGFLOAT_MAX, 30.0)];
        CGFloat width = MAX(44.0, ceil(fit.width));
        chip.frame = CGRectMake(x, 3.0, width, 30.0);
        x += width + 8.0;
    }
    self.chipScroll.contentSize = CGSizeMake(MAX(x, self.chipScroll.bounds.size.width), 36.0);
}

- (void)chipTapped:(UIButton *)sender {
    if (sender.tag < 0 || (NSUInteger)sender.tag >= self.chipIds.count) {
        return;
    }
    NSString *identifier = self.chipIds[(NSUInteger)sender.tag];
    if ([identifier isEqualToString:self.providerId]) {
        return;
    }
    self.providerId = identifier;
    [self layoutChips];
    [self performSearchPage:1 reset:YES];
    // Keep the selected chip visible.
    CGRect chipFrame = sender.frame;
    if (chipFrame.origin.x < self.chipScroll.contentOffset.x ||
        CGRectGetMaxX(chipFrame) > self.chipScroll.contentOffset.x + self.chipScroll.bounds.size.width) {
        [self.chipScroll scrollRectToVisible:CGRectInset(chipFrame, -12.0, 0.0) animated:YES];
    }
}

- (void)compatChanged:(UISwitch *)sender {
    self.compatibleOnly = sender.isOn;
    [self performSearchPage:1 reset:YES];
}

#pragma mark - Loading

- (void)reloadAll {
    self.loadedServerURL = [RSSettings sharedSettings].serverURLString;
    [self loadProviders];
    [self performSearchPage:1 reset:YES];
}

- (void)loadProviders {
    self.providersSeq += 1;
    NSUInteger seq = self.providersSeq;
    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] providersWithCompletion:^(RSProviderList * _Nullable list, NSError * _Nullable error) {
        RSStoreViewController *strongSelf = weakSelf;
        if (strongSelf == nil || seq != strongSelf.providersSeq) {
            return; // stale response (newer request or server changed)
        }
        if (error == nil && list.providers.count > 0) {
            strongSelf.providers = list.providers;
            strongSelf.targetIos = list.targetIos.length > 0 ? list.targetIos : strongSelf.targetIos;
            [strongSelf rebuildChips];
        }
    }];
}

- (void)serverDidChange:(NSNotification *)notification {
    (void)notification;
    if (!self.isViewLoaded) {
        self.loadedServerURL = nil;
        return;
    }
    self.providersSeq += 1; // invalidate an in-flight /api/providers response from the old server
    self.providers = [self fallbackProviders];
    self.targetIos = @"9.3.5";
    self.providerId = @"all";
    self.query = @"";
    self.compatibleOnly = YES;
    self.searchBar.text = @"";
    self.compatSwitch.on = YES;
    self.loadMoreButton = nil;
    self.tableView.tableFooterView = nil;
    [self rebuildChips];
    [self.chipScroll setContentOffset:CGPointZero animated:NO];
    [self reloadAll];
}

- (void)refreshPulled {
    [self loadProviders];
    [self performSearchPage:1 reset:YES];
}

- (void)performSearchPage:(NSInteger)page reset:(BOOL)reset {
    self.searchSeq += 1;
    NSUInteger seq = self.searchSeq;
    NSString *query = [self.query copy];
    NSString *provider = [self.providerId copy];
    BOOL compatible = self.compatibleOnly;

    if (reset) {
        self.loading = YES;
        self.loadingMore = NO;
        self.loadMoreFailed = NO;
        self.lastError = nil;
        self.lastResponse = nil;
        self.results = @[];
        self.total = 0;
        self.hasMore = NO;
        self.page = 1;
        self.tableView.tableFooterView = nil;
        self.loadMoreButton = nil;
        [self.tableView reloadData];
        if (self.tableView.contentOffset.y > 0.0) {
            [self.tableView setContentOffset:CGPointZero animated:NO];
        }
        [self rebuildTableHeader];
        [self updateStateView];
    } else {
        self.loadingMore = YES;
        [self refreshLoadMoreButton];
    }

    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] searchWithQuery:query
                                       provider:provider
                                           page:page
                                        perPage:RSStorePerPage
                                     compatible:compatible
                                     completion:^(RSSearchResponse * _Nullable response, NSError * _Nullable error) {
        RSStoreViewController *strongSelf = weakSelf;
        if (strongSelf == nil || seq != strongSelf.searchSeq) {
            return;
        }
        if (error != nil || response == nil) {
            NSError *failure = error ?: [NSError errorWithDomain:RSErrorDomain
                                                            code:RSErrorCodeInvalidResponse
                                                        userInfo:@{NSLocalizedDescriptionKey: @"Réponse invalide du serveur RetroStore."}];
            if (reset) {
                strongSelf.loading = NO;
                strongSelf.lastError = failure;
                strongSelf.hasLoadedOnce = YES;
                [strongSelf.refreshControl endRefreshing];
                [strongSelf updateStateView];
            } else {
                strongSelf.loadingMore = NO;
                strongSelf.loadMoreFailed = YES;
                [strongSelf refreshLoadMoreButton];
                RSShowAlert(strongSelf, @"Chargement impossible", failure.localizedDescription);
            }
            return;
        }

        if (reset) {
            strongSelf.results = response.results;
        } else {
            strongSelf.results = [strongSelf.results arrayByAddingObjectsFromArray:response.results];
        }
        strongSelf.page = response.page > 0 ? response.page : page;
        strongSelf.total = response.total;
        strongSelf.hasMore = response.hasMore;
        strongSelf.lastResponse = response;
        strongSelf.lastError = nil;
        strongSelf.loading = NO;
        strongSelf.loadingMore = NO;
        strongSelf.loadMoreFailed = NO;
        strongSelf.hasLoadedOnce = YES;
        [strongSelf.refreshControl endRefreshing];
        if (strongSelf.targetIos.length == 0 && response.targetIos.length > 0) {
            strongSelf.targetIos = response.targetIos;
        }
        [strongSelf rebuildTableHeader];
        [strongSelf.tableView reloadData];
        [strongSelf updateTableFooter];
        [strongSelf updateStateView];
    }];
}

- (void)loadMoreTapped {
    if (self.loading || self.loadingMore || !self.hasMore) {
        return;
    }
    self.loadMoreFailed = NO;
    [self performSearchPage:self.page + 1 reset:NO];
}

- (void)updateTableFooter {
    if (!self.hasMore) {
        self.tableView.tableFooterView = nil;
        self.loadMoreButton = nil;
        return;
    }
    UIView *footer = [[UIView alloc] initWithFrame:CGRectMake(0, 0, MAX(self.tableView.bounds.size.width, 320.0), 60.0)];
    footer.backgroundColor = [UIColor clearColor];
    RSButton *button = [RSButton buttonWithTitle:@"Charger la suite" style:RSButtonStyleGhost];
    button.translatesAutoresizingMaskIntoConstraints = YES; // frame based footer, not Auto Layout
    button.frame = CGRectMake(16.0, 8.0, CGRectGetWidth(footer.bounds) - 32.0, 44.0);
    button.autoresizingMask = UIViewAutoresizingFlexibleWidth;
    [button addTarget:self action:@selector(loadMoreTapped) forControlEvents:UIControlEventTouchUpInside];
    [footer addSubview:button];
    self.loadMoreButton = button;
    self.tableView.tableFooterView = footer;
    [self refreshLoadMoreButton];
}

- (void)refreshLoadMoreButton {
    RSButton *button = self.loadMoreButton;
    if (button == nil) {
        return;
    }
    button.enabled = !self.loadingMore;
    NSString *title = @"Charger la suite";
    if (self.loadingMore) {
        title = @"Chargement…";
    } else if (self.loadMoreFailed) {
        title = @"Réessayer le chargement";
    }
    [button setTitle:title forState:UIControlStateNormal];
}

- (void)resetFilters {
    self.query = @"";
    self.searchBar.text = @"";
    self.providerId = @"all";
    self.compatibleOnly = YES;
    self.compatSwitch.on = YES;
    [self layoutChips];
    [self performSearchPage:1 reset:YES];
}

#pragma mark - Table header (summary + notices)

- (void)rebuildTableHeader {
    CGFloat width = self.view.bounds.size.width;
    if (width <= 0) {
        return;
    }
    NSMutableArray<UIView *> *items = [NSMutableArray array];
    RSSearchResponse *response = self.lastResponse;

    if (response != nil && self.results.count > 0) {
        NSString *countText = [NSString stringWithFormat:@"%ld %@", (long)response.total,
                               response.total > 1 ? @"applications trouvées" : @"application trouvée"];
        if (self.query.length > 0) {
            countText = [countText stringByAppendingFormat:@" pour « %@ »", self.query];
        }
        countText = [countText stringByAppendingFormat:@" · page %ld", (long)response.page];
        UILabel *summary = RSLabel(countText, RSFont(12.5, UIFontWeightSemibold), RSMutedColor(), 0);
        summary.preferredMaxLayoutWidth = width - 24.0;
        [items addObject:summary];
    }

    if (response.errors.count > 0) {
        NSMutableArray<NSString *> *lines = [NSMutableArray arrayWithObject:@"Certains fournisseurs n'ont pas répondu :"];
        for (RSSearchError *providerError in response.errors) {
            [lines addObject:[NSString stringWithFormat:@"• %@ : %@", RSProviderLongName(providerError.provider), providerError.message]];
        }
        RSInsetLabel *box = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(9, 11, 9, 11)];
        box.font = RSFont(12.5, UIFontWeightMedium);
        box.textColor = RSColorHex(0x8F2A2A);
        box.backgroundColor = RSErrorTintColor();
        box.layer.cornerRadius = 10.0;
        box.layer.masksToBounds = YES;
        box.text = [lines componentsJoinedByString:@"\n"];
        box.preferredMaxLayoutWidth = width - 24.0 - 22.0;
        [items addObject:box];
    }

    if (response.notes.count > 0) {
        NSMutableArray<NSString *> *lines = [NSMutableArray array];
        for (NSString *note in response.notes) {
            [lines addObject:[@"• " stringByAppendingString:note]];
        }
        RSInsetLabel *box = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(9, 11, 9, 11)];
        box.font = RSFont(12.5, UIFontWeightMedium);
        box.textColor = RSInfoInkColor();
        box.backgroundColor = RSInfoTintColor();
        box.layer.cornerRadius = 10.0;
        box.layer.masksToBounds = YES;
        box.text = [lines componentsJoinedByString:@"\n"];
        box.preferredMaxLayoutWidth = width - 24.0 - 22.0;
        [items addObject:box];
    }

    if (items.count == 0) {
        self.tableView.tableHeaderView = nil;
        return;
    }

    UIView *header = [[UIView alloc] initWithFrame:CGRectMake(0, 0, width, 10.0)];
    header.backgroundColor = [UIColor clearColor];
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:items];
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    stack.axis = UILayoutConstraintAxisVertical;
    stack.alignment = UIStackViewAlignmentFill;
    stack.spacing = 8.0;
    [header addSubview:stack];
    [NSLayoutConstraint activateConstraints:@[
        [stack.topAnchor constraintEqualToAnchor:header.topAnchor constant:8.0],
        [stack.leadingAnchor constraintEqualToAnchor:header.leadingAnchor constant:12.0],
        [stack.trailingAnchor constraintEqualToAnchor:header.trailingAnchor constant:-12.0],
        [stack.bottomAnchor constraintEqualToAnchor:header.bottomAnchor constant:-4.0],
    ]];
    // Lay the header out at its final width first: iOS 9 multiline labels only report
    // their wrapped height after a layout pass (or an explicit preferredMaxLayoutWidth).
    header.frame = CGRectMake(0, 0, width, 10.0);
    [header setNeedsLayout];
    [header layoutIfNeeded];
    CGSize fitting = [header systemLayoutSizeFittingSize:CGSizeMake(width, 0.0)
                               withHorizontalFittingPriority:UILayoutPriorityRequired
                                     verticalFittingPriority:UILayoutPriorityFittingSizeLevel];
    header.frame = CGRectMake(0, 0, width, ceil(fitting.height));
    self.tableView.tableHeaderView = header;
}

#pragma mark - State view

- (void)updateStateView {
    if (self.loading) {
        self.stateView.hidden = NO;
        [self.stateView showLoadingWithMessage:@"Recherche dans les archives et vérification des compatibilités…"];
        return;
    }
    if (self.lastError != nil && self.results.count == 0) {
        self.stateView.hidden = NO;
        NSString *message = [NSString stringWithFormat:@"%@\n\nAdresse configurée : %@",
                             self.lastError.localizedDescription ?: @"Le serveur RetroStore ne répond pas.",
                             [RSSettings sharedSettings].serverURLString];
        __weak typeof(self) weakSelf = self;
        [self.stateView showWithGlyph:@"!"
                                title:@"Serveur injoignable"
                              message:message
                         primaryTitle:@"Réessayer"
                       primaryHandler:^{
            [weakSelf reloadAll];
        }
                       secondaryTitle:@"Réglages du serveur"
                     secondaryHandler:^{
            [weakSelf presentServerSettings];
        }];
        return;
    }
    if (self.results.count == 0 && self.hasLoadedOnce) {
        self.stateView.hidden = NO;
        __weak typeof(self) weakSelf = self;
        [self.stateView showWithGlyph:@"?"
                                title:@"Rien ici… pour l'instant"
                              message:[self emptyHint]
                         primaryTitle:@"Réinitialiser la recherche"
                       primaryHandler:^{
            [weakSelf resetFilters];
        }
                       secondaryTitle:nil
                     secondaryHandler:nil];
        return;
    }
    self.stateView.hidden = YES;
}

- (NSString *)emptyHint {
    if (self.compatibleOnly && [self.providerId isEqualToString:@"internetarchive"]) {
        return @"Internet Archive ne connaît la compatibilité qu'après téléchargement de l'IPA. Choisis « Toutes compatibilités » pour afficher ses résultats.";
    }
    if (self.query.length > 0 && self.compatibleOnly) {
        return [NSString stringWithFormat:@"Aucune application compatible iOS 9 trouvée pour « %@ ». Essaie « Toutes compatibilités » ou un autre fournisseur.", self.query];
    }
    return @"Essaie un autre mot-clé, change de fournisseur ou élargis la compatibilité.";
}

#pragma mark - Server settings

- (void)presentServerSettings {
    RSServerSettingsViewController *settings = [[RSServerSettingsViewController alloc] initWithFirstLaunch:NO];
    UINavigationController *navigation = [[UINavigationController alloc] initWithRootViewController:settings];
    [self presentViewController:navigation animated:YES completion:nil];
}

#pragma mark - UISearchBarDelegate

- (void)searchBarTextDidBeginEditing:(UISearchBar *)searchBar {
    [searchBar setShowsCancelButton:YES animated:YES];
}

- (void)searchBarTextDidEndEditing:(UISearchBar *)searchBar {
    [searchBar setShowsCancelButton:NO animated:YES];
}

- (void)searchBarSearchButtonClicked:(UISearchBar *)searchBar {
    [searchBar resignFirstResponder];
    NSString *text = [searchBar.text stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    self.query = text ?: @"";
    [self performSearchPage:1 reset:YES];
}

- (void)searchBarCancelButtonClicked:(UISearchBar *)searchBar {
    [searchBar resignFirstResponder];
    BOOL changed = (self.query.length > 0);
    searchBar.text = @"";
    if (changed) {
        self.query = @"";
        [self performSearchPage:1 reset:YES];
    }
}

- (void)searchBar:(UISearchBar *)searchBar textDidChange:(NSString *)searchText {
    if (searchText.length == 0 && self.query.length > 0) {
        self.query = @"";
        [self performSearchPage:1 reset:YES];
    }
}

#pragma mark - UITableViewDataSource / Delegate

- (NSInteger)tableView:(UITableView *)tableView numberOfRowsInSection:(NSInteger)section {
    return (NSInteger)self.results.count;
}

- (UITableViewCell *)tableView:(UITableView *)tableView cellForRowAtIndexPath:(NSIndexPath *)indexPath {
    RSAppCell *cell = [tableView dequeueReusableCellWithIdentifier:@"RSAppCell" forIndexPath:indexPath];
    RSAppRecord *record = self.results[(NSUInteger)indexPath.row];
    [cell configureWithRecord:record
                 providerName:RSProviderLongName(record.provider)
                  placeholder:self.placeholderImage];
    return cell;
}

- (CGFloat)tableView:(UITableView *)tableView estimatedHeightForRowAtIndexPath:(NSIndexPath *)indexPath {
    return 108.0;
}

- (void)tableView:(UITableView *)tableView didSelectRowAtIndexPath:(NSIndexPath *)indexPath {
    [tableView deselectRowAtIndexPath:indexPath animated:YES];
    if ((NSUInteger)indexPath.row >= self.results.count) {
        return;
    }
    RSAppRecord *record = self.results[(NSUInteger)indexPath.row];
    RSAppDetailViewController *detail = [[RSAppDetailViewController alloc] initWithRecord:record];
    [self.navigationController pushViewController:detail animated:YES];
}

- (void)scrollViewDidScroll:(UIScrollView *)scrollView {
    if (scrollView != self.tableView) {
        return;
    }
    if (!self.hasMore || self.loading || self.loadingMore || self.loadMoreFailed || self.results.count == 0 || self.lastError != nil) {
        return;
    }
    CGFloat threshold = scrollView.contentSize.height - scrollView.bounds.size.height - 160.0;
    if (scrollView.contentOffset.y > 0 && scrollView.contentOffset.y > threshold) {
        [self performSearchPage:self.page + 1 reset:NO];
    }
}

@end
