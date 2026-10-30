NAME := mca_otp
BINDIR ?= $(HOME)/.local/bin

.DEFAULT_GOAL := help
.PHONY: help install

help: ## Show this help
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

install: ## Symlink mca_otp into ~/.local/bin (override with BINDIR=...)
	@mkdir -p "$(BINDIR)"
	@chmod +x "$(CURDIR)/$(NAME)"
	@ln -sfn "$(CURDIR)/$(NAME)" "$(BINDIR)/$(NAME)"
	@echo "$(BINDIR)/$(NAME) -> $(CURDIR)/$(NAME)"
