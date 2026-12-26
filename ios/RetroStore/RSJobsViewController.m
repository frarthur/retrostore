#import "RSJobsViewController.h"
#import "RSAPIClient.h"
#import "RSFormatter.h"
#import "RSJobCell.h"
#import "RSJobMonitor.h"
#import "RSServerSettingsViewController.h"
#import "RSSettings.h"
#import "RSTheme.h"
#import "RSViews.h"

@interface RSJobsViewController () <UITableViewDataSource, UITableViewDelegate>
@property (nonatomic, strong) UITableView *tableView;
@property (nonatomic, strong) UIRefreshControl *refreshControl;
@property (nonatomic, strong) RSEmptyStateView *stateView;
@property (nonatomic, copy) NSArray<RSJob *> *jobs;
@property (nonatomic, strong, nullable) NSError *lastError;
@property (nonatomic, assign) BOOL loaded;
@property (nonatomic, assign) CGFloat lastHeaderWidth;
@property (nonatomic, strong) UIImage *placeholderImage;
@property (nonatomic, copy, nullable) NSString *lastSignature;
@property (nonatomic, assign) BOOL refreshPending;
@end

@implementation RSJobsViewController

- (instancetype)initWithNibName:(NSString *)nibNameOrNil bundle:(NSBundle *)nibBundleOrNil {
    self = [super initWithNibName:nibNameOrNil bundle:nibBundleOrNil];
    if (self) {
        _jobs = @[];
    }
    return self;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = RSPaperColor();
    self.edgesForExtendedLayout = UIRectEdgeNone;
    self.title = @"File d'installation";
    self.navigationItem.rightBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"Serveur"
                                                                              style:UIBarButtonItemStylePlain
                                                                             target:self
                                                                             action:@selector(presentServerSettings)];
    self.placeholderImage = [UIImage imageNamed:@"placeholder"];

    self.tableView = [[UITableView alloc] initWithFrame:self.view.bounds style:UITableViewStylePlain];
    self.tableView.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    self.tableView.backgroundColor = RSPaperColor();
    self.tableView.separatorStyle = UITableViewCellSeparatorStyleNone;
    self.tableView.dataSource = self;
    self.tableView.delegate = self;
    self.tableView.rowHeight = UITableViewAutomaticDimension;
    self.tableView.estimatedRowHeight = 190.0;
    self.tableView.contentInset = UIEdgeInsetsMake(2, 0, 12, 0);
    [self.tableView registerClass:[RSJobCell class] forCellReuseIdentifier:@"RSJobCell"];
    [self.view addSubview:self.tableView];

    self.refreshControl = [[UIRefreshControl alloc] init];
    self.refreshControl.tintColor = RSOrangeColor();
    [self.refreshControl addTarget:self action:@selector(refreshPulled) forControlEvents:UIControlEventValueChanged];
    [self.tableView addSubview:self.refreshControl];

    self.stateView = [[RSEmptyStateView alloc] initWithFrame:CGRectZero];
    self.stateView.translatesAutoresizingMaskIntoConstraints = YES;
    self.stateView.backgroundColor = RSPaperColor();
    self.stateView.hidden = YES;
    [self.view addSubview:self.stateView];

    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(monitorDidChange:)
                                                 name:RSJobsDidChangeNotification
                                               object:nil];
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
}

- (void)viewWillAppear:(BOOL)animated {
    [super viewWillAppear:animated];
    [[RSJobMonitor sharedMonitor] start];
    [self reloadFromMonitor];
    [[RSJobMonitor sharedMonitor] refreshNow];
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    self.stateView.frame = self.view.bounds;
    CGFloat width = self.view.bounds.size.width;
    if (fabs(width - self.lastHeaderWidth) > 0.5) {
        self.lastHeaderWidth = width;
        [self rebuildTableHeader];
    }
}

- (void)monitorDidChange:(NSNotification *)notification {
    (void)notification;
    if (!self.isViewLoaded) {
        return;
    }
    [self reloadFromMonitor];
}

- (void)refreshPulled {
    self.refreshPending = YES;
    [[RSJobMonitor sharedMonitor] refreshNow];
    // The monitor posts RSJobsDidChangeNotification when its request finishes; the spinner
    // is ended in reloadFromMonitor. Safety net in case the monitor is stopped meanwhile.
    __weak typeof(self) weakSelf = self;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(8.0 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        RSJobsViewController *strongSelf = weakSelf;
        if (strongSelf != nil && strongSelf.refreshPending) {
            strongSelf.refreshPending = NO;
            [strongSelf.refreshControl endRefreshing];
        }
    });
}

- (NSString *)signatureForJobs:(NSArray<RSJob *> *)jobs error:(NSError *)error loaded:(BOOL)loaded {
    NSMutableString *signature = [NSMutableString stringWithFormat:@"L%ld|E%ld|%@|", (long)loaded, (long)error.code, error.localizedDescription ?: @""];
    for (RSJob *job in jobs) {
        [signature appendFormat:@"[%@|%@|%ld|%@|%@|%@|%@|%d|%@|%@|%@|%d|%d|%@]",
         job.jobId, job.status, (long)job.progress, job.message, job.error, job.errorCode, job.updatedAt,
         (int)job.cancelRequested, job.result.status, job.result.remotePath, job.inspection.summaryText,
         (int)job.canCancel, (int)job.canRetry, job.appTitle];
    }
    return signature;
}

- (void)reloadFromMonitor {
    RSJobMonitor *monitor = [RSJobMonitor sharedMonitor];
    self.jobs = monitor.jobs;
    self.lastError = monitor.lastError;
    self.loaded = monitor.loaded;
    if (self.refreshPending && (self.loaded || self.lastError != nil)) {
        self.refreshPending = NO;
        [self.refreshControl endRefreshing];
    }
    // Polls fire every ~1.1 s while a job is active: only reload the table when something
    // visible actually changed, to avoid flicker and scroll jumps.
    NSString *signature = [self signatureForJobs:self.jobs error:self.lastError loaded:self.loaded];
    if ([signature isEqualToString:(self.lastSignature ?: @"")]) {
        return;
    }
    self.lastSignature = signature;
    [self rebuildTableHeader];
    [self.tableView reloadData];
    [self updateStateView];
}

#pragma mark - Header / state

- (void)rebuildTableHeader {
    CGFloat width = self.view.bounds.size.width;
    if (width <= 0) {
        return;
    }
    NSMutableArray<UIView *> *items = [NSMutableArray array];
    if (self.jobs.count > 0) {
        UILabel *intro = RSLabel(@"Suivi en direct du téléchargement, de l'analyse de l'IPA et du transfert vers l'appareil. Les tâches s'exécutent l'une après l'autre.",
                                 RSFont(12.5, UIFontWeightRegular), RSMutedColor(), 0);
        intro.preferredMaxLayoutWidth = width - 28.0;
        [items addObject:intro];
    }
    if (self.lastError != nil && self.jobs.count > 0) {
        RSInsetLabel *box = [RSInsetLabel insetLabelWithInsets:UIEdgeInsetsMake(9, 11, 9, 11)];
        box.font = RSFont(12.5, UIFontWeightMedium);
        box.textColor = RSColorHex(0x8F2A2A);
        box.backgroundColor = RSErrorTintColor();
        box.layer.cornerRadius = 10.0;
        box.layer.masksToBounds = YES;
        box.text = [NSString stringWithFormat:@"File momentanément indisponible. %@", self.lastError.localizedDescription ?: @""];
        box.preferredMaxLayoutWidth = width - 28.0 - 22.0;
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
        [stack.leadingAnchor constraintEqualToAnchor:header.leadingAnchor constant:14.0],
        [stack.trailingAnchor constraintEqualToAnchor:header.trailingAnchor constant:-14.0],
        [stack.bottomAnchor constraintEqualToAnchor:header.bottomAnchor constant:-4.0],
    ]];
    header.frame = CGRectMake(0, 0, width, 10.0);
    [header setNeedsLayout];
    [header layoutIfNeeded];
    CGSize fitting = [header systemLayoutSizeFittingSize:CGSizeMake(width, 0.0)
                               withHorizontalFittingPriority:UILayoutPriorityRequired
                                     verticalFittingPriority:UILayoutPriorityFittingSizeLevel];
    header.frame = CGRectMake(0, 0, width, ceil(fitting.height));
    self.tableView.tableHeaderView = header;
}

- (void)updateStateView {
    if (self.jobs.count > 0) {
        self.stateView.hidden = YES;
        return;
    }
    self.stateView.hidden = NO;
    if (!self.loaded && self.lastError == nil) {
        [self.stateView showLoadingWithMessage:@"Chargement de la file d'installation…"];
        return;
    }
    __weak typeof(self) weakSelf = self;
    if (self.lastError != nil && self.jobs.count == 0) {
        NSString *message = [NSString stringWithFormat:@"%@\n\nAdresse configurée : %@",
                             self.lastError.localizedDescription ?: @"Le serveur RetroStore ne répond pas.",
                             [RSSettings sharedSettings].serverURLString];
        [self.stateView showWithGlyph:@"!"
                                title:@"File momentanément indisponible"
                              message:message
                         primaryTitle:@"Réessayer"
                       primaryHandler:^{
            [[RSJobMonitor sharedMonitor] refreshNow];
        }
                       secondaryTitle:@"Réglages du serveur"
                     secondaryHandler:^{
            [weakSelf presentServerSettings];
        }];
        return;
    }
    [self.stateView showWithGlyph:@"↓"
                            title:@"Aucune installation"
                          message:@"Choisis une application dans la boutique puis appuie sur « Installer sur l'appareil ». Elle apparaîtra ici avec sa progression."
                     primaryTitle:@"Parcourir la boutique"
                   primaryHandler:^{
        weakSelf.tabBarController.selectedIndex = 0;
    }
                   secondaryTitle:nil
                 secondaryHandler:nil];
}

#pragma mark - Actions

- (void)presentServerSettings {
    RSServerSettingsViewController *settings = [[RSServerSettingsViewController alloc] initWithFirstLaunch:NO];
    UINavigationController *navigation = [[UINavigationController alloc] initWithRootViewController:settings];
    [self presentViewController:navigation animated:YES completion:nil];
}

- (void)cancelJob:(RSJob *)job {
    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] cancelJobWithId:job.jobId completion:^(RSJob * _Nullable updated, NSError * _Nullable error) {
        (void)updated;
        if (error != nil) {
            RSShowAlert(weakSelf, @"Annulation impossible", error.localizedDescription);
        }
        [[RSJobMonitor sharedMonitor] refreshNow];
    }];
}

- (void)retryJob:(RSJob *)job {
    __weak typeof(self) weakSelf = self;
    [[RSAPIClient sharedClient] installProvider:job.provider appId:job.appId completion:^(RSInstallResponse * _Nullable response, NSError * _Nullable error) {
        (void)response;
        if (error != nil) {
            RSShowAlert(weakSelf, @"Relance impossible", error.localizedDescription);
        }
        [[RSJobMonitor sharedMonitor] refreshNow];
    }];
}

#pragma mark - UITableViewDataSource / Delegate

- (NSInteger)tableView:(UITableView *)tableView numberOfRowsInSection:(NSInteger)section {
    return (NSInteger)self.jobs.count;
}

- (UITableViewCell *)tableView:(UITableView *)tableView cellForRowAtIndexPath:(NSIndexPath *)indexPath {
    RSJobCell *cell = [tableView dequeueReusableCellWithIdentifier:@"RSJobCell" forIndexPath:indexPath];
    RSJob *job = self.jobs[(NSUInteger)indexPath.row];
    [cell configureWithJob:job providerName:RSProviderLongName(job.provider) placeholder:self.placeholderImage];
    __weak typeof(self) weakSelf = self;
    cell.onCancel = ^{
        [weakSelf cancelJob:job];
    };
    cell.onRetry = ^{
        [weakSelf retryJob:job];
    };
    return cell;
}

@end
