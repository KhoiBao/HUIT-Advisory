APP_PORT ?= 8087
SCALER_PORT ?= 8090
AUTOSCALER_URL ?= http://127.0.0.1:$(SCALER_PORT)
TARGET_URL ?= http://127.0.0.1:$(APP_PORT)
NIX_DEVELOP ?= nix develop -c
IMAGE_NAME ?= chatbot-rag-server:latest
SWARM_STACK_FILE ?= docker-stack.yml

SERVICE_NAME ?= chatbot-api
STACK_NAME ?= chatbot
SCALE_STEP ?= 1
MIN_REPLICAS ?= 1
MAX_REPLICAS ?= 5
COOLDOWN_SECONDS ?= 60
SCALE_REASON ?= manual_override
LOAD_TOOL ?= k6
FEEDBACK_SEED_SCRIPT ?= loadtest/k6_feedback_seed.js
FEEDBACK_COUNT ?= 1000
VUS ?= 50
MAX_DURATION ?= 10m
REQUEST_TIMEOUT ?= 30s

.PHONY: help app-run scale-run stack-deploy stack-rm scale-up scale-down seed-feedback

help:
	@printf '%s\n' \
	  'make app-run      # chay Flask app local qua nix develop' \
	  'make scale-run    # chay autoscaler service rieng qua nix develop, co log tren terminal' \
	  'make stack-deploy # build image va deploy chatbot + autoscaler len Swarm' \
	  'make stack-rm     # go stack Swarm chatbot xuong' \
	  'make scale-up     # goi autoscaler service de tang replicas thu cong' \
	  'make scale-down   # goi autoscaler service de giam replicas thu cong' \
	  'make seed-feedback # dung k6 tao du lieu feedback ngau nhien cho admin'

app-run:
	PORT=$(APP_PORT) $(NIX_DEVELOP) python app.py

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

seed-feedback:
	TARGET_URL="$(TARGET_URL)" \
	FEEDBACK_COUNT="$(FEEDBACK_COUNT)" \
	VUS="$(VUS)" \
	MAX_DURATION="$(MAX_DURATION)" \
	REQUEST_TIMEOUT="$(REQUEST_TIMEOUT)" \
	$(NIX_DEVELOP) $(LOAD_TOOL) run "$(FEEDBACK_SEED_SCRIPT)"
