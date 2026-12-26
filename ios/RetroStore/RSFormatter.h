#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// "512 o", "12 Ko", "1,4 Mo", "2,50 Go" — mirrors the web UI's French formatting.
FOUNDATION_EXPORT NSString *RSFormatBytes(id _Nullable value);
/// "26 déc. 2026 à 18h05" in local time; empty string for nil/invalid input.
FOUNDATION_EXPORT NSString *RSFormatDateISO(NSString * _Nullable iso);
/// "Oui" / "Non" / "Inconnu".
FOUNDATION_EXPORT NSString *RSYesNo(NSNumber * _Nullable value);
/// "En attente", "Téléchargement", …, "Annulé".
FOUNDATION_EXPORT NSString *RSJobStatusLabel(NSString * _Nullable status);
/// Human readable provider name for a provider id ("demo" → "Démo (hors ligne)").
FOUNDATION_EXPORT NSString *RSProviderLongName(NSString * _Nullable providerId);
/// Short provider name for filter chips ("demo" → "Démo").
FOUNDATION_EXPORT NSString *RSProviderShortName(NSString * _Nullable providerId);
/// Collapses whitespace and truncates to `limit` characters with an ellipsis.
FOUNDATION_EXPORT NSString *RSShortText(NSString * _Nullable text, NSUInteger limit);

NS_ASSUME_NONNULL_END
