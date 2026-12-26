# RetroStore — native iOS app (armv7, iOS 9.0) cross-build for Linux/WSL, no Xcode.
#
#   make -C ios ipa        build build/Payload/RetroStore.app and ../dist/RetroStore-<version>.ipa
#   make -C ios verify     build + validate the IPA (scripts/verify_ios_ipa.py)
#   make -C ios clean      remove ios/build
#
# Overridable variables:
#   IOS_SDK_PATH   iPhoneOS9.3.sdk   (default: $(HOME)/theos/sdks/iPhoneOS9.3.sdk)
#   TOOLCHAIN_DIR  cctools-port + libtapi prefix (default: /opt/ios-toolchain)
#   CLANG, LD64, LDID, PYTHON

APP_NAME       := RetroStore
BUNDLE_ID      := com.frarthur.retrostore
MIN_IOS        := 9.0
SDK_VERSION    := 9.3.5
TARGET         := armv7-apple-ios$(MIN_IOS)
ARCH           := armv7

IOS_SDK_PATH   ?= $(HOME)/theos/sdks/iPhoneOS9.3.sdk
TOOLCHAIN_DIR  ?= /opt/ios-toolchain
CLANG          ?= clang
LD64           ?= $(TOOLCHAIN_DIR)/bin/arm-apple-darwin11-ld
LDID           ?= $(shell command -v ldid 2>/dev/null || echo /usr/local/bin/ldid)
PYTHON         ?= python3

SRC_DIR        := RetroStore
BUILD_DIR      := build
OBJ_DIR        := $(BUILD_DIR)/obj
PAYLOAD_DIR    := $(BUILD_DIR)/Payload
APP_DIR        := $(PAYLOAD_DIR)/$(APP_NAME).app
DIST_DIR       := ../dist

VERSION        := $(shell $(PYTHON) -c "import plistlib; print(plistlib.load(open('$(SRC_DIR)/Info.plist','rb'))['CFBundleShortVersionString'])")
IPA            := $(DIST_DIR)/$(APP_NAME)-$(VERSION).ipa

SOURCES        := $(sort $(wildcard $(SRC_DIR)/*.m))
HEADERS        := $(sort $(wildcard $(SRC_DIR)/*.h))
RESOURCES      := $(sort $(wildcard $(SRC_DIR)/Resources/*.png))
OBJECTS        := $(patsubst $(SRC_DIR)/%.m,$(OBJ_DIR)/%.o,$(SOURCES))

OBJCFLAGS      := -target $(TARGET) -isysroot $(IOS_SDK_PATH) -fobjc-arc -fblocks -O2 \
                  -Wall -Wextra -Wno-unused-parameter -fno-common -I$(SRC_DIR) -MMD -MP
LDFLAGS        := -arch $(ARCH) -platform_version ios $(MIN_IOS) $(SDK_VERSION) \
                  -syslibroot $(IOS_SDK_PATH) $(OBJECTS) \
                  -framework UIKit -framework Foundation -framework CoreGraphics -lobjc -lSystem

# cctools-port ld64 dlopens libtapi + libdispatch from the toolchain prefix.
export LD_LIBRARY_PATH := $(TOOLCHAIN_DIR)/lib:$(TOOLCHAIN_DIR)/dispatch/lib:$(LD_LIBRARY_PATH)

.PHONY: all ipa verify clean check-tools

all: ipa

ipa: $(IPA)

check-tools:
	@test -d "$(IOS_SDK_PATH)" || { echo "SDK introuvable : $(IOS_SDK_PATH) (lance scripts/setup_ios_toolchain.sh ou définis IOS_SDK_PATH)"; exit 1; }
	@command -v "$(CLANG)" >/dev/null 2>&1 || { echo "Compilateur introuvable : $(CLANG)"; exit 1; }
	@test -x "$(LD64)" || { echo "Éditeur de liens introuvable : $(LD64) (lance scripts/setup_ios_toolchain.sh)"; exit 1; }
	@test -x "$(LDID)" || { echo "ldid introuvable : $(LDID) (lance scripts/setup_ios_toolchain.sh)"; exit 1; }

$(OBJ_DIR)/%.o: $(SRC_DIR)/%.m $(HEADERS) | check-tools
	@mkdir -p $(OBJ_DIR)
	$(CLANG) $(OBJCFLAGS) -c $< -o $@

$(BUILD_DIR)/$(APP_NAME): $(OBJECTS) | check-tools
	@$(LD64) $(LDFLAGS) -o $@ > $(BUILD_DIR)/link.log 2>&1 || { grep -v "built for iOS Simulator" $(BUILD_DIR)/link.log; exit 1; }
	@if grep -v "built for iOS Simulator" $(BUILD_DIR)/link.log | grep -q .; then grep -v "built for iOS Simulator" $(BUILD_DIR)/link.log; fi

# Assemble Payload/RetroStore.app, pseudo-sign the binary with ldid and validate the bundle.
$(APP_DIR)/$(APP_NAME): $(BUILD_DIR)/$(APP_NAME) $(SRC_DIR)/Info.plist $(RESOURCES)
	rm -rf $(PAYLOAD_DIR)
	mkdir -p $(APP_DIR)
	cp $(BUILD_DIR)/$(APP_NAME) $(APP_DIR)/$(APP_NAME)
	cp $(SRC_DIR)/Info.plist $(APP_DIR)/Info.plist
	cp $(SRC_DIR)/Resources/*.png $(APP_DIR)/
	chmod 755 $(APP_DIR)/$(APP_NAME)
	$(LDID) -S $(APP_DIR)/$(APP_NAME)
	$(PYTHON) ../scripts/verify_ios_ipa.py --bundle $(APP_DIR) --quiet

$(IPA): $(APP_DIR)/$(APP_NAME)
	mkdir -p $(DIST_DIR)
	rm -f $@
	cd $(BUILD_DIR) && zip -qry -X $(abspath $@) Payload
	$(PYTHON) ../scripts/verify_ios_ipa.py --ipa $@ --quiet
	@echo "IPA prêt : $(abspath $@) ($$(wc -c < $@) octets)"

verify: $(IPA)
	$(PYTHON) ../scripts/verify_ios_ipa.py --ipa $(IPA)

clean:
	rm -rf $(BUILD_DIR)

-include $(OBJECTS:.o=.d)
