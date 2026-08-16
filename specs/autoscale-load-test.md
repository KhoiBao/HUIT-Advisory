# Spec: Load testing chatbot server để verify autoscaling Docker Swarm

## 1. Summary

Thiết kế một quy trình load testing cho **chatbot server** để xác minh service trong Docker Swarm sẽ:

- **scale-out** khi tải vượt ngưỡng,
- **scale-in** khi tải giảm hoặc dừng,
- lưu đầy đủ bằng chứng test để đối chiếu sau run.

Quy trình cần hỗ trợ tối thiểu 3 mức test theo tổng số request gửi vào chatbot endpoint:

- `100` requests
- `1000` requests
- `100000` requests

Quy trình vận hành phải được expose qua Makefile với các target chính:

- `make app-run`
- `make scale-out`
- `make scale-in`

Tool tạo tải mặc định: `k6`.

---

## 2. Background / Problem

Hệ thống đang chạy trên Docker Swarm và đã có cơ chế autoscaling bên ngoài hoặc custom. Cần một quy trình chuẩn để test tải vào **chatbot server endpoint** nhằm:

- tạo tải có kiểm soát cho request chatbot,
- quan sát số replica của service,
- xác minh service scale đúng khi vượt threshold,
- lưu lại bằng chứng để đối chiếu hoặc debug sau test.

Không có quy trình chuẩn sẽ dẫn đến:

- khó lặp lại cùng một bài test,
- khó kết luận autoscaler có hoạt động đúng hay không,
- thiếu artifact để audit sau mỗi lần test.

---

## 3. Goal

- Verify service **scale-out** khi request vào chatbot server làm metric vượt ngưỡng cấu hình.
- Hỗ trợ verify **scale-in** khi tải giảm hoặc khi dừng load test.
- Ghi nhận **baseline replica** trước khi test.
- So sánh **replica trước / trong / sau** test.
- Chuẩn hóa thao tác qua Makefile.
- Lưu artifact cho từng lần chạy test.
- Hỗ trợ chạy 3 profile tải chuẩn: `100`, `1000`, `100000` requests.

---

## 4. Non-goals

- Không xây mới autoscaler.
- Không thay đổi logic scale policy production nếu không cần thiết.
- Không tối ưu hiệu năng ứng dụng ngoài mục tiêu verify autoscaling.
- Không yêu cầu dashboard/UI mới.
- Không benchmark toàn bộ hạ tầng ngoài flow chatbot request.

---

## 5. Scope

### In scope

- Chạy app/service phục vụ test.
- Chạy load test vào chatbot server để kích hoạt scale-out.
- Theo dõi replica history.
- Verify scale-out.
- Verify scale-in.
- Lưu artifact và kết quả run.
- Định nghĩa interface Makefile.
- Định nghĩa test matrix cho 3 mức request.

### Out of scope

- Viết chi tiết implementation script trong spec này.
- Thiết kế monitoring stack mới.
- Test hiệu năng chuyên sâu nhiều lớp ngoài autoscaling.

---

## 6. Confirmed requirements

- Hệ thống dùng Docker Swarm.
- Endpoint cần test là chatbot server endpoint.
- Cần test tải ở các mức `100`, `1000`, `100000` requests.
- Khi tải tăng và vượt threshold, service phải auto-scale.
- Muốn điều khiển quy trình bằng Makefile.
- Cần ít nhất các lệnh:
  - `make app-run`
  - `make scale-out`
  - `make scale-in`
- Cần lưu bằng chứng test để kiểm tra lại.

---

## 7. Assumptions

- "k3" là nhầm tên của **k6**.
- Service autoscaling đã tồn tại và có thể đọc trạng thái scale từ Docker Swarm hoặc từ autoscaler.
- Có một service mục tiêu cụ thể để test, ví dụ `SERVICE_NAME`.
- `100`, `1000`, `100000` đang được hiểu là **tổng số request của từng run**, không phải số concurrent users.
- Threshold được xác định bởi một metric có thể cấu hình, ví dụ CPU / memory / request rate / latency.
- Có thể chạy load test mà không ảnh hưởng môi trường production ngoài ý muốn.
- Chatbot server có thể phụ thuộc downstream services như model API, vector DB, cache hoặc DB nền.

---

## 8. User flows / use cases

### Use case 1: Chạy app trước khi test

1. Engineer chạy `make app-run`.
2. Hệ thống khởi động hoặc xác minh app/service target đang chạy.
3. Nếu app chưa sẵn sàng, target phải fail với thông báo rõ ràng.

### Use case 2: Verify scale-out

1. Engineer chạy `make scale-out`.
2. Hệ thống precheck dependency và trạng thái service.
3. Hệ thống lưu baseline replica.
4. Công cụ load test tăng tải theo profile cấu hình.
5. Hệ thống theo dõi replica theo thời gian.
6. Test PASS nếu replica tăng trong khoảng timeout cấu hình.

### Use case 3: Chạy test theo mức request cố định

1. Engineer chọn một mức request: `100`, `1000`, hoặc `100000`.
2. Hệ thống chạy đúng kịch bản tương ứng lên chatbot endpoint.
3. Hệ thống lưu kết quả riêng cho từng mức tải.
4. Engineer có thể so sánh replica, latency, success rate giữa các mức.

### Use case 4: Verify scale-in

1. Engineer chạy `make scale-in`.
2. Hệ thống giảm/dừng tải hoặc chạy profile tải thấp.
3. Hệ thống tiếp tục quan sát replica trong thời gian chờ scale-in.
4. Test PASS nếu replica giảm về baseline hoặc mức kỳ vọng.

---

## 9. Functional requirements

### 9.1 Precheck

Trước khi chạy `scale-out` hoặc `scale-in`, hệ thống phải kiểm tra:

- service tồn tại trong Swarm,
- service đang ở trạng thái chạy được,
- tool load test khả dụng,
- endpoint đích reachable,
- thư mục artifact có thể ghi,
- có quyền đọc replica count.

Nếu bất kỳ bước nào fail thì phải dừng ngay và ghi error log.

### 9.2 Baseline capture

Trước khi tăng tải, hệ thống phải lưu:

- `RUN_ID`,
- timestamp bắt đầu,
- service name,
- baseline replica count,
- cấu hình load test,
- threshold kỳ vọng.

### 9.3 Load profile cho scale-out

Flow `make scale-out` phải:

- tạo tải đủ lớn để vượt threshold,
- hỗ trợ ramp-up thay vì spike mặc định,
- có cấu hình duration và cường độ tải,
- lưu load summary sau khi chạy.

### 9.3.1 Test matrix theo request count

Hệ thống phải hỗ trợ tối thiểu 3 kịch bản chuẩn:

- `REQUEST_COUNT=100`
- `REQUEST_COUNT=1000`
- `REQUEST_COUNT=100000`

Mỗi kịch bản phải cho phép cấu hình thêm:

- concurrency / VUs,
- request rate nếu cần,
- timeout mỗi request,
- payload chatbot,
- thời gian ramp-up.

Nếu `100000` requests quá lớn cho môi trường hiện tại, flow phải fail rõ ràng hoặc yêu cầu cấu hình explicit ở tầng implementation.

### 9.3.2 Request contract cho chatbot server

Kịch bản tải phải nhắm vào endpoint chatbot thực tế và hỗ trợ cấu hình tối thiểu:

- HTTP method,
- URL endpoint,
- headers/auth nếu có,
- request body/payload mẫu,
- số lượng request cần gửi,
- timeout,
- điều kiện xác định response thành công.

Response hợp lệ mặc định nên được tính theo HTTP `2xx`, trừ khi chatbot API có rule riêng.

### 9.4 Replica observation

Trong lúc test, hệ thống phải:

- poll replica count theo `REPLICA_POLL_INTERVAL`,
- ghi timestamp cho từng sample,
- ghi lại lỗi polling nếu có,
- nếu có thể, ghi cả metric trigger value,
- ghi số request thành công / thất bại,
- ghi latency cơ bản của chatbot endpoint.

### 9.5 Scale-out verification

Flow `make scale-out` được xem là PASS khi:

- load test chạy thành công,
- có bằng chứng tải đã tăng theo cấu hình,
- replica tăng ít nhất 1 so với baseline hoặc đạt `EXPECTED_SCALE_OUT_REPLICAS`,
- việc tăng replica xảy ra trong `SCALE_OUT_WAIT_TIMEOUT`.

Flow bị FAIL khi:

- không chạy được load test,
- không đủ evidence về threshold/load,
- replica không tăng đúng hạn,
- service lỗi/crash trước khi scale-out và không có kết quả hợp lệ.

### 9.6 Scale-in verification

Flow `make scale-in` phải:

- giảm hoặc dừng tải từ bài test trước, hoặc chạy profile low-load,
- tiếp tục quan sát replica trong `SCALE_IN_WAIT_TIMEOUT`,
- PASS nếu replica giảm về baseline hoặc `EXPECTED_SCALE_IN_REPLICAS`.

Nếu scale-in không đạt nhưng scale-out đã đạt, kết quả `scale-in` phải tách biệt để tránh che mất kết quả `scale-out`.

### 9.7 Artifact persistence

Mỗi run phải lưu tối thiểu:

- metadata của run,
- baseline replica,
- load summary,
- success count / failure count,
- latency summary,
- replica history,
- timestamp quan trọng,
- error log,
- verdict cuối cùng.

Artifact phải lưu trong thư mục riêng theo `RUN_ID`.

---

## 10. Makefile command interface

## Required targets

- `app-run`
- `scale-out`
- `scale-in`
- `clean-artifacts` (optional but recommended)
- `help` (recommended)

## Target behavior

### `make app-run`

Mục đích:

- khởi động app/service cần test hoặc xác minh nó đang sẵn sàng,
- chuẩn bị môi trường trước khi chạy load test.

Kết quả mong đợi:

- service target reachable,
- có thể dùng cho bước `scale-out`.

### `make scale-out`

Mục đích:

- chạy load test để kích hoạt autoscaler scale-out,
- gửi request vào chatbot server theo mức tải được chọn,
- capture baseline,
- observe replica,
- kết luận PASS/FAIL cho scale-out.

Kết quả mong đợi:

- service tăng replica khi vượt ngưỡng,
- có kết quả riêng cho mức `100`, `1000`, hoặc `100000` requests,
- artifact được lưu đầy đủ.

### `make scale-in`

Mục đích:

- giảm tải hoặc dừng tải,
- quan sát service scale-in,
- kết luận PASS/FAIL cho scale-in.

Kết quả mong đợi:

- service giảm replica về mức phù hợp,
- artifact scale-in được lưu tiếp vào cùng `RUN_ID` hoặc run liên kết.

## Required variables

- `SERVICE_NAME`
- `STACK_NAME`
- `TARGET_URL`
- `CHATBOT_ENDPOINT`
- `RUN_ID`
- `ARTIFACT_DIR`
- `LOAD_TOOL`
- `LOAD_SCRIPT`
- `LOAD_PROFILE`
- `REQUEST_COUNT`
- `VUS` hoặc `RPS`
- `REQUEST_TIMEOUT`
- `PAYLOAD_FILE` hoặc `PAYLOAD_TEMPLATE`
- `RAMP_UP_DURATION`
- `STEADY_DURATION`
- `RAMP_DOWN_DURATION`
- `REPLICA_POLL_INTERVAL`
- `SCALE_OUT_WAIT_TIMEOUT`
- `SCALE_IN_WAIT_TIMEOUT`
- `THRESHOLD_METRIC_NAME`
- `THRESHOLD_EXPECTED_VALUE`
- `EXPECTED_SCALE_OUT_REPLICAS` (optional)
- `EXPECTED_SCALE_IN_REPLICAS` (optional)

---

## 11. Observability / evidence to collect

Phải thu thập:

- thời điểm bắt đầu và kết thúc run,
- baseline replica,
- replica history theo thời gian,
- thời điểm scale event đầu tiên,
- load test summary,
- tổng số request đã gửi,
- số request thành công / thất bại,
- p50 / p95 / p99 latency nếu tool hỗ trợ,
- error log,
- final replica count,
- verdict `PASS` / `FAIL` / `WARN`.

Nên thu thập nếu có thể:

- metric history làm trigger autoscaler,
- autoscaler logs/events,
- thời gian từ lúc vượt threshold đến lúc replica tăng.

---

## 12. Non-functional requirements

- Có thể chạy lặp lại nhiều lần mà không ghi đè artifact cũ.
- Kết quả phải dễ audit lại.
- Các ngưỡng và thời gian chờ phải configurable.
- Flow phải fail fast ở bước precheck.
- Không yêu cầu can thiệp tay trong quá trình test.

---

## 13. Constraints / dependencies

- Phụ thuộc autoscaler hiện có đang hoạt động.
- Phụ thuộc quyền truy cập Docker Swarm.
- Phụ thuộc tool load test được cài sẵn.
- Phụ thuộc service target có thể chịu tải test.
- Phụ thuộc chatbot downstream services như model API, vector DB, cache hoặc DB nền nếu request chatbot cần gọi qua các lớp này.
- Docker Swarm không có native HPA như Kubernetes; autoscaling đang là external/custom.

---

## 14. Edge cases / failure modes

- Tool thực tế không phải k6.
- Tải chưa đủ để vượt ngưỡng.
- `100000` requests làm nghẽn dependency downstream trước khi autoscaler kịp scale.
- Service đã ở max replicas nên không scale thêm.
- Có tải nền làm sai lệch baseline.
- Poll interval quá thưa nên bỏ lỡ scale event.
- Autoscaler có cooldown nên scale trễ hơn dự kiến.
- Service bị crash do quá tải trước khi scale-out.
- Chatbot API trả `429`, `5xx`, timeout, hoặc lỗi từ provider ngoài.
- Không ghi được artifact.
- Nhiều run đồng thời trên cùng service gây nhiễu kết quả.

---

## 15. Acceptance criteria

### AC1

Có file spec trong `specs/` mô tả rõ flow `app-run`, `scale-out`, `scale-in`.

### AC2

`make scale-out` phải yêu cầu lưu baseline replica trước khi chạy load.

### AC3

`make scale-out` phải xác minh được service tăng replica khi tải vượt ngưỡng cấu hình.

### AC3a

`make scale-out` phải hỗ trợ ít nhất 3 mức: `REQUEST_COUNT=100`, `REQUEST_COUNT=1000`, `REQUEST_COUNT=100000`.

### AC4

`make scale-in` phải xác minh được service giảm replica sau khi tải giảm hoặc dừng.

### AC5

Mỗi run phải có artifact gồm ít nhất:

- load summary,
- total request count,
- success/failure count,
- latency summary,
- timestamps,
- replica history,
- errors,
- verdict.

### AC6

Kết quả PASS/FAIL/WARN phải được xác định bằng rule rõ ràng, không phụ thuộc diễn giải thủ công.

---

## 16. Open questions

- Xác nhận lại tool là `k6` hay tool khác?
- Target service cụ thể là gì?
- Endpoint chatbot cụ thể là route nào?
- Payload chatbot mẫu là gì?
- `100`, `1000`, `100000` là total requests hay concurrent requests? (spec hiện đang assume là total requests)
- Metric nào đang dùng để scale?
- Threshold cụ thể là bao nhiêu?
- Min/max replicas hiện tại?
- Autoscaler poll interval và cooldown bao lâu?
- `make app-run` là chạy local app, stack deploy, hay chỉ health-check service đã có sẵn?

---

## 17. Suggested next steps

1. Xác nhận endpoint chatbot, payload mẫu, và tool load test.
2. Chốt `REQUEST_COUNT` profiles: `100`, `1000`, `100000` và mức concurrency tương ứng.
3. Chốt tên service + min/max replica + metric trigger.
4. Chốt semantics của `make app-run`.
5. Viết Makefile skeleton theo đúng 3 target chính.
6. Viết load script + script observe replica + lưu artifact.
7. Chạy dry-run với `100` requests trước.
8. Tăng dần lên `1000` rồi `100000` requests.
