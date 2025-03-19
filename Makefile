.ONESHELL:
.SHELL := /usr/bin/bash
.PHONY: all setup update install_ssh_config pip_install dev_setup pre_commit test
VERSION := $(shell cat VERSION)
NEWVERSION := $(shell cat NEWVERSION)
APP := backend
build:
	@docker build -t dai/dai-backend:local .

all: setup

setup: update pip_install dev_setup pre_commit test

update:
	apt update -y && apt install -y curl cmake g++ gcc git librdkafka-dev python3-dev openssh-client coreutils bash libpq-dev

pip_install:
	pip install invoke uv

dev_setup:
	inv install-dev

pre_commit:
	uv run pre-commit run --all-files

test:
	uv run inv tests-coverage

demo:
	cat ./flux/clusters/foundation-demo/dai/backend.yaml | awk -F"[ ',]+" '/tag:/{print $$3}' | tr -d '"' | uniq > VERSION
	git fetch --tags; echo `git describe --tags --abbrev=0` > NEWVERSION
	sed -i "s/${VERSION}/${NEWVERSION}/g" flux/clusters/foundation-demo/dai/${APP}.yaml
	sed -i "s/${VERSION}/${NEWVERSION}/g" dai-charts/${APP}/Chart.yaml
