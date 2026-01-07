.ONESHELL:
.SHELL := /usr/bin/bash
.PHONY: all setup update install_ssh_config pip_install dev_setup pre_commit test
VERSION := $(shell cat VERSION)
NEWVERSION := $(shell cat NEWVERSION)
APP := backend
build:
	@docker build -t dai/dai-backend:local .

all: setup

setup: update pip_install dev_setup test

update:
	if command -v sudo >/dev/null 2>&1; then
		sudo apt update -y && sudo apt install -y curl cmake g++ gcc git librdkafka-dev python3-dev openssh-client coreutils bash libpq-dev;
	else
		apt update -y && apt install -y curl cmake g++ gcc git librdkafka-dev python3-dev openssh-client coreutils bash libpq-dev;
	fi
pip_install:
	pip install invoke uv

dev_setup:
	uv pip install -r pyproject.toml --system

pre_commit:
	uv run --with pre-commit pre-commit run --all-files

test:
	uv run pytest

development:
	cat ./flux/infrastructure/customers/velora-dev/dai-backend.yaml | awk -F"[ ',]+" '/tag:/{print $$3}' | tr -d '"' | uniq > VERSION
	git fetch --tags; echo `git describe --tags --abbrev=0` > NEWVERSION
	sed -i "s/${VERSION}/${NEWVERSION}/g" flux/infrastructure/customers/velora-dev/dai-backend.yaml
	sed -i "s/${VERSION}/${NEWVERSION}/g" dai-charts/${APP}/Chart.yaml

staging:
	cat ./flux/infrastructure/staging/dai-${APP}.yaml | awk -F"[ ',]+" '/tag:/{print $$3}' | tr -d '"' | uniq > VERSION
	git fetch --tags; echo `git describe --tags --abbrev=0` > NEWVERSION
	sed -i "s/${VERSION}/${NEWVERSION}/g" flux/infrastructure/staging/dai-${APP}.yaml
	sed -i "s/${VERSION}/${NEWVERSION}/g" dai-charts/${APP}/Chart.yaml

demo:
	cat ./flux/clusters/dai-demo/demo/backend.yaml | awk -F"[ ',]+" '/tag:/{print $$3}' | tr -d '"' | uniq > VERSION
	git fetch --tags; echo `git describe --tags --abbrev=0` > NEWVERSION
	sed -i "s/${VERSION}/${NEWVERSION}/g" flux/clusters/dai-demo/demo/${APP}.yaml
	sed -i "s/${VERSION}/${NEWVERSION}/g" dai-charts/${APP}/Chart.yaml

live:
	cat ./flux/clusters/dai-live/live/${APP}.yaml | awk -F"[ ',]+" '/tag:/{print $$3}' | tr -d '"' | uniq > VERSION
	git fetch --tags; echo `git describe --tags --abbrev=0` > NEWVERSION
	sed -i "s/${VERSION}/${NEWVERSION}/g" flux/clusters/dai-live/live/${APP}.yaml
	sed -i "s/${VERSION}/${NEWVERSION}/g" dai-charts/${APP}/Chart.yaml

# Development commands
dev-src:
	cd src && uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000

dev:
	uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Docker commands (legacy - uses root docker-compose.yaml)
docker-build:
	docker-compose build

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

docker-logs:
	docker-compose logs -f app

docker-restart:
	docker-compose restart app

# Development environment (recommended for new onboarders)
dev-up:
	docker-compose -f development/docker-compose.yml up -d

dev-down:
	docker-compose -f development/docker-compose.yml down

dev-logs:
	docker-compose -f development/docker-compose.yml logs -f

dev-ps:
	docker-compose -f development/docker-compose.yml ps

dev-reset:
	docker-compose -f development/docker-compose.yml down -v
	docker-compose -f development/docker-compose.yml up -d

# Utility commands
install-deps:
	uv sync

format:
	uv run black src/ test/

lint:
	uv run flake8 src/ test/

clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
