SCRIPT := otp
BINDIR ?= $(HOME)/.local/bin
ZFUNCDIR ?= $(HOME)/.zfunc
OLD_LINKS := otp_mca otp_gst mca_otp gst_otp

.DEFAULT_GOAL := help
.PHONY: help install test

help: ## Show this help
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

install: ## Link otp into ~/.local/bin and its zsh completion into ~/.zfunc (override BINDIR, ZFUNCDIR)
	@mkdir -p "$(BINDIR)" "$(ZFUNCDIR)"
	@chmod +x "$(CURDIR)/$(SCRIPT)"
	@ln -sfn "$(CURDIR)/$(SCRIPT)" "$(BINDIR)/otp" && echo "$(BINDIR)/otp -> $(CURDIR)/$(SCRIPT)"
	@ln -sfn "$(CURDIR)/_otp" "$(ZFUNCDIR)/_otp" && echo "$(ZFUNCDIR)/_otp -> $(CURDIR)/_otp"
	@for link in $(OLD_LINKS); do \
		if [ -L "$(BINDIR)/$$link" ]; then rm -f "$(BINDIR)/$$link"; echo "removed old link $(BINDIR)/$$link"; fi; \
	done
	@rm -f "$(HOME)"/.zcompdump* && echo "cleared zsh completion cache; open a new shell or run: exec zsh"

test: ## Run the unit tests (pytest through uv; nothing is sent)
	@uv run --with pytest pytest "$(CURDIR)/test_otp.py" -q
