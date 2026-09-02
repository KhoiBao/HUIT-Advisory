APP_PORT ?= 8087
SCALER_PORT ?= 8090
AUTOSCALER_URL ?= http://127.0.0.1:$(SCALER_PORT)
TARGET_URL ?= http://127.0.0.1:$(APP_PORT)
NIX_DEVELOP ?= nix develop -c
APP_WORKERS ?= 1
APP_THREADS ?= 8
APP_TIMEOUT ?= 300
REDIS_PORT ?= 6379
REDIS_URL ?= redis://127.0.0.1:$(REDIS_PORT)/0
IMAGE_NAME ?= chatbot-rag-server:latest
SWARM_STACK_FILE ?= docker-stack.yml
LOAD_TOOL ?= k6
CHATBOT_ENDPOINT ?= /api/chat
CHATBOT_LOAD_SCRIPT ?= loadtest/k6_chat.js
PAYLOAD_FILE ?= payloads/chat.json
CHATBOT_MESSAGE ?= Xin chao

SERVICE_NAME ?= chatbot-api
STACK_NAME ?= chatbot
SCALE_STEP ?= 1
MIN_REPLICAS ?= 1
MAX_REPLICAS ?= 8
COOLDOWN_SECONDS ?= 60
SCALE_REASON ?= manual_override
FEEDBACK_SEED_SCRIPT ?= loadtest/k6_feedback_seed.js
FEEDBACK_COUNT ?= 1000
REQUEST_COUNT ?= 100
VUS ?= 50
MAX_DURATION ?= 10m
REQUEST_TIMEOUT ?= 30s

.PHONY: help app-run scale-run stack-deploy stack-rm scale-up scale-down simulate-chat seed-feedback

help:
	@printf '%s\n' \
	  'make app-run      # chay chatbot local qua gunicorn de test tai' \
	  'make scale-run    # chay autoscaler service rieng qua nix develop, co log tren terminal' \
	  'make stack-deploy # build image va deploy chatbot + autoscaler + prometheus + alertmanager len Swarm' \
	  'make stack-rm     # go stack Swarm chatbot xuong' \
	  'make scale-up     # goi autoscaler service de tang replicas thu cong' \
	  'make scale-down   # goi autoscaler service de giam replicas thu cong' \
	  'make simulate-chat # dung k6 tao luong request chat de sinh rate metric' \
	  'make seed-feedback # dung k6 tao du lieu feedback ngau nhien cho admin'

app-run:
	REDIS_PORT=$(REDIS_PORT) docker compose up -d --wait session-redis
	REDIS_URL=$(REDIS_URL) PORT=$(APP_PORT) $(NIX_DEVELOP) gunicorn --worker-class gthread --workers $(APP_WORKERS) --threads $(APP_THREADS) --timeout $(APP_TIMEOUT) --bind 0.0.0.0:$(APP_PORT) app:app

scale-run:
	SCALER_PORT=$(SCALER_PORT) $(NIX_DEVELOP) python autoscaler_app.py

stack-deploy:
	docker build -t "$(IMAGE_NAME)" . && docker stack deploy -c "$(SWARM_STACK_FILE)" "$(STACK_NAME)" && docker service ls

stack-rm:
	docker stack rm "$(STACK_NAME)"

scale-up:
	@curl -sS -X POST "$(AUTOSCALER_URL)/alert" \
		-H "Content-Type: application/json" \
		-d '{"service_name":"$(SERVICE_NAME)","stack_name":"$(STACK_NAME)","direction":"scale_out","step":"$(SCALE_STEP)","cooldown_seconds":"$(COOLDOWN_SECONDS)","min_replicas":"$(MIN_REPLICAS)","max_replicas":"$(MAX_REPLICAS)","reason":"$(SCALE_REASON)"}'

scale-down:
	@curl -sS -X POST "$(AUTOSCALER_URL)/alert" \
		-H "Content-Type: application/json" \
		-d '{"service_name":"$(SERVICE_NAME)","stack_name":"$(STACK_NAME)","direction":"scale_in","step":"$(SCALE_STEP)","cooldown_seconds":"$(COOLDOWN_SECONDS)","min_replicas":"$(MIN_REPLICAS)","max_replicas":"$(MAX_REPLICAS)","reason":"$(SCALE_REASON)"}'

simulate-chat:
	TARGET_URL="$(TARGET_URL)" \
	CHATBOT_ENDPOINT="$(CHATBOT_ENDPOINT)" \
	REQUEST_COUNT="$(REQUEST_COUNT)" \
	VUS="$(VUS)" \
	MAX_DURATION="$(MAX_DURATION)" \
	REQUEST_TIMEOUT="$(REQUEST_TIMEOUT)" \
	PAYLOAD_FILE="$(PAYLOAD_FILE)" \
	CHATBOT_MESSAGE="$(CHATBOT_MESSAGE)" \
	$(NIX_DEVELOP) $(LOAD_TOOL) run "$(CHATBOT_LOAD_SCRIPT)"

seed-feedback:
	TARGET_URL="$(TARGET_URL)" \
	FEEDBACK_COUNT="$(FEEDBACK_COUNT)" \
	VUS="$(VUS)" \
	MAX_DURATION="$(MAX_DURATION)" \
	REQUEST_TIMEOUT="$(REQUEST_TIMEOUT)" \
	$(NIX_DEVELOP) $(LOAD_TOOL) run "$(FEEDBACK_SEED_SCRIPT)"
