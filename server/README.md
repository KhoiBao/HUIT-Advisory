# Server Guide

## Mục tiêu

Tài liệu này hướng dẫn cách:

- chạy chatbot server local
- chạy autoscaler service local
- deploy chatbot + autoscaler + Redis session + alerting lên Docker Swarm
- chạy giả lập chat để sinh `rate` metric cho Prometheus
- seed 1000 feedback session để có dữ liệu trên màn admin

## Yêu cầu

- Nix + `nix develop`
- Docker
- Docker Swarm đã `init`

Nếu chưa init Swarm:

```bash
docker swarm init --advertise-addr <ipv4-cua-may>
```

## Session

Chatbot hiện dùng:

- `Redis` làm session store
- `CHATBOT_SECRET_KEY` cố định để nhiều replica dùng chung session

Điều này giúp khi scale nhiều replica thì:

- 1 user vẫn giữ đúng 1 session
- không bị mất context chat khi request đi sang replica khác

## Admin authentication

Các màn quản trị nằm tại `/admin` và yêu cầu tài khoản admin. Lần khởi động đầu tiên sẽ tạo tài khoản trong SQLite:

- Email: `admin@huit.gmail.com`
- Mật khẩu: `admin123`

Mật khẩu được lưu dưới dạng hash trong bảng `admin_users`. API `/api/admin/*` trả `403` nếu session không có quyền admin.

## Chạy local

### 1. Chạy chatbot app

```bash
make app-run
```

Lệnh này tự khởi động Redis session bằng Docker Compose, chờ Redis healthy, rồi mới chạy chatbot. Có thể đổi cổng Redis local bằng `REDIS_PORT`, ví dụ `make app-run REDIS_PORT=6380`.

Mặc định app chạy tại:

- `http://127.0.0.1:8087`

### 2. Chạy autoscaler service

```bash
make scale-run
```

Mặc định autoscaler chạy tại:

- `http://127.0.0.1:8090`

Log sẽ hiện trực tiếp trên terminal chạy `make scale-run`.

## Deploy Docker Swarm

### 1. Build image và deploy stack

```bash
make stack-deploy
```

Stack hiện deploy các service:

- `chatbot_chatbot-api`
- `chatbot_swarm-autoscaler`
- `chatbot_session-redis`
- `chatbot_prometheus`
- `chatbot_alertmanager`

Alert flow trong stack:

- Prometheus scrape metrics từ `chatbot-api`
- Alertmanager gửi webhook sang `swarm-autoscaler`
- autoscaler scale `chatbot-api` khi alert firing

### 2. Gỡ stack

```bash
make stack-rm
```

## Scale thủ công

Tăng replica chatbot qua autoscaler service:

```bash
make scale-up SERVICE_NAME=chatbot-api STACK_NAME=chatbot SCALE_STEP=1 MAX_REPLICAS=3
```

Giảm replica chatbot:

```bash
make scale-down SERVICE_NAME=chatbot-api STACK_NAME=chatbot SCALE_STEP=1 MIN_REPLICAS=1
```

Lưu ý:

- dùng `127.0.0.1` thay vì `localhost` để tránh vướng IPv6 loopback khi gọi autoscaler

## Chạy giả lập để có `rate` chatbot

Lệnh này dùng `k6` bắn request vào endpoint chat để sinh metric request rate và latency:

```bash
make simulate-chat REQUEST_COUNT=500 VUS=50 MAX_DURATION=5m
```

Biến hay dùng:

- `REQUEST_COUNT`: tổng số request chat
- `VUS`: số virtual users đồng thời
- `MAX_DURATION`: thời gian tối đa chạy test
- `REQUEST_TIMEOUT`: timeout mỗi request
- `CHATBOT_MESSAGE`: message gửi lên chatbot

Ví dụ tải lớn hơn:

```bash
make simulate-chat REQUEST_COUNT=5000 VUS=150 MAX_DURATION=10m CHATBOT_MESSAGE="Cho toi thong tin hoc vu"
```

## Seed feedback giả để có dữ liệu admin

Tạo mặc định `1000` feedback session ngẫu nhiên:

```bash
make seed-feedback
```

Tùy chỉnh số lượng:

```bash
make seed-feedback FEEDBACK_COUNT=1000 VUS=80
```

Script này sẽ:

- tạo `feedback_session_id` ngẫu nhiên
- random số sao 1-5 cho từng tiêu chí
- random comment mẫu
- gửi vào API mock feedback admin

## Dữ liệu admin

Sau khi seed feedback, vào admin để xem:

- tab `Feedback`
- summary rating
- danh sách feedback
- phân trang

## Monitoring local

Nếu muốn chạy Prometheus / Alertmanager / Grafana / Loki local ngoài Swarm:

```bash
docker compose up -d prometheus alertmanager grafana loki promtail
```

Truy cập:

- Prometheus: `http://127.0.0.1:9090`
- Alertmanager: `http://127.0.0.1:9093`
- Grafana: `http://127.0.0.1:3000`

## Flow đề xuất để demo

### Demo local app + autoscaler

Terminal 1:

```bash
make app-run
```

Terminal 2:

```bash
make scale-run
```

Terminal 3:

```bash
make simulate-chat REQUEST_COUNT=1000 VUS=80
```

### Demo dữ liệu feedback trên admin

```bash
make seed-feedback FEEDBACK_COUNT=1000 VUS=80
```

Sau đó mở giao diện admin và vào tab `Feedback`.
