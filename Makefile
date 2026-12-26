PYTHON ?= python3
XGETTEXT ?= xgettext
MSGMERGE ?= msgmerge
MSGFMT ?= msgfmt

DOMAIN = me.guoyunhe.repomaid
LOCALE_DIR = po
LANGUAGES = zh_CN zh_TW
POT = build/locale/$(DOMAIN).pot
SOURCES := $(shell find repomaid -name '*.py' -not -path '*/__pycache__/*')
PO_FILES := $(foreach lang,$(LANGUAGES),$(LOCALE_DIR)/$(lang)/LC_MESSAGES/$(DOMAIN).po)
MO_FILES := $(PO_FILES:.po=.mo)

.PHONY: all po mo appimage macos clean

all: po mo

po: $(POT)
	@for lang in $(LANGUAGES); do \
		echo "Updating $$lang..."; \
		$(MSGMERGE) --update --backup=none --quiet \
			$(LOCALE_DIR)/$$lang/LC_MESSAGES/$(DOMAIN).po $(POT); \
	done

$(POT): $(SOURCES)
	@mkdir -p $(dir $@)
	$(XGETTEXT) --language=Python --from-code=UTF-8 --force-po \
		--keyword=_ --keyword=ngettext:1,2 \
		--add-location=file \
		--package-name="Repo Maid" \
		--msgid-bugs-address="https://github.com/guoyunhe/repomaid/issues" \
		-o $@ $(SOURCES)

mo: $(MO_FILES)

$(MO_FILES): %.mo: %.po
	$(MSGFMT) --check --output-file=$@ $<

appimage:
	scripts/build-appimage.sh

macos:
	$(PYTHON) scripts/build-macos.py

clean:
	rm -f $(MO_FILES) $(POT)
	rm -rf build/appimage build/macos
