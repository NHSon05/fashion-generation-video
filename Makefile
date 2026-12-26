PYTHON ?= python3
VENV ?= .venv
PY ?= $(VENV)/bin/python
PORT ?= 8000
MODEL ?= 1.3B
.DEFAULT_GOAL := help
.PHONY: help setup install-api install-ui build test check run gpu preflight check-inputs require-dist

help:
	@echo 'make dev-api  API CPU cổng 8000 cho Next.js'
	@echo 'make dev-ui   Next.js cổng 3000, dùng cùng make dev-api'
	@echo 'make setup    Cài Python và Node, build Studio'
	@echo 'make check    Build, chạy test CPU, kiểm tra workflow'
	@echo 'make run      Mở Studio tại 127.0.0.1 ở chế độ kiểm tra'
	@echo 'make check-inputs VIDEO=… MASK=… PRODUCT=…  Kiểm tra clip trên Mac trước khi thuê'
	@echo 'make gpu COMFY_ROOT=/workspace/ComfyUI MODEL=1.3B'
	@echo 'make gpu-up | gpu-tunnel | gpu-down GPU=root@IP SSH_PORT=…  Chạy trên GPU thuê'

install-api:
	$(PYTHON) -m venv "$(VENV)"
	"$(PY)" -m pip install -r requirements.txt

install-ui:
	npm --prefix studio ci --no-audit --no-fund

setup: install-api install-ui
	$(MAKE) build

build:
	npm --prefix studio run build

test:
	env -u COMFY_ROOT -u STUDIO_MODEL "$(PY)" -m unittest discover -s tests -v

check: build test
	"$(PY)" -m gpu.doctor

require-dist:
	@test -f studio/dist/index.html || (echo 'Chưa có UI. Chạy make setup hoặc make build.' && exit 1)

run: require-dist
	env -u COMFY_ROOT -u STUDIO_NEXT_DEV "$(PY)" -m uvicorn gpu.app:app --host 127.0.0.1 --port "$(PORT)" --workers 1

preflight:
	@test -n "$(COMFY_ROOT)" || (echo 'Cần COMFY_ROOT trỏ đến thư mục ComfyUI trên máy GPU.' && exit 1)
	"$(PY)" -m gpu.doctor --comfy-root "$(COMFY_ROOT)" --model "$(MODEL)"

check-inputs:
	@test -n "$(VIDEO)" -a -n "$(MASK)" -a -n "$(PRODUCT)" || (echo 'Cần VIDEO=, MASK= và PRODUCT= trỏ tới clip, mask và ảnh trang phục.' && exit 1)
	"$(PY)" -m gpu.doctor --video "$(VIDEO)" --mask "$(MASK)" --product "$(PRODUCT)" --frames "$(or $(FRAMES),9)"

gpu: require-dist preflight
	STUDIO_MODEL="$(MODEL)" COMFY_ROOT="$(COMFY_ROOT)" "$(PY)" -m uvicorn gpu.app:app --host 127.0.0.1 --port "$(PORT)" --workers 1

.PHONY: install-ui-test test-ui
install-ui-test:
	"$(PY)" -m pip install -r qa/requirements.txt
	"$(PY)" -m playwright install chromium

test-ui: build
	"$(PY)" qa/test_studio.py -v

.PHONY: dev-api dev-ui
dev-api:
	env -u COMFY_ROOT STUDIO_NEXT_DEV=1 "$(PY)" -m uvicorn gpu.app:app --host 127.0.0.1 --port 8000 --workers 1

dev-ui:
	npm --prefix studio run dev

# Rented GPU over SSH, e.g. Vast.ai: make gpu-up GPU=root@1.2.3.4 SSH_PORT=12345 MODE=all
.PHONY: gpu-up gpu-tunnel gpu-down
gpu-up: build
gpu-up gpu-tunnel gpu-down:
	@test -n "$(GPU)" || (echo 'Cần GPU=root@IP và SSH_PORT= của máy thuê.' && exit 1)
	@GPU="$(GPU)" SSH_PORT="$(or $(SSH_PORT),22)" MODE="$(or $(MODE),all)" bash gpu/remote.sh $(@:gpu-%=%)
