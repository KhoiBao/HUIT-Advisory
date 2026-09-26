import http from 'k6/http';
import { check } from 'k6';

const baseUrl = __ENV.TARGET_URL || 'http://localhost:8087';
const endpoint = __ENV.FEEDBACK_SEED_ENDPOINT || '/api/admin/feedback/mock';
const loginEndpoint = __ENV.ADMIN_LOGIN_ENDPOINT || '/api/auth/login';
const adminEmail = __ENV.ADMIN_EMAIL || 'admin@huit.gmail.com';
const adminPassword = __ENV.ADMIN_PASSWORD || 'admin123';

// k6 VUs have independent cookie jars. Authenticate once per VU so the
// protected admin seed endpoint receives the Flask session cookie.
let authenticated = false;

const commentPool = [
    'Trả lời nhanh và dễ hiểu.',
    'Thông tin hữu ích cho sinh viên.',
    'Cần bổ sung thông tin chi tiết học vụ rõ ràng hơn.',
    'Độ chính xác tốt nhưng hơi thiếu ví dụ.',
    'Phản hồi ổn định và đáng tin cậy.',
    'Cần cải thiện tốc độ phản hồi vào giờ cao điểm.',
    'Nội dung đúng với nhu cầu của tui.',
    'Mong có thêm thông tin về lịch học và môn học.',
    'Giải thích khá rõ, dễ theo dõi.',
    'Câu trả lời sát với câu hỏi của mình.',
    'Thông tin ổn nhưng cần cập nhật mới hơn.',
    'Bot hỗ trợ khá tốt cho các câu hỏi học vụ cơ bản.',
    'Phản hồi nhanh nhưng đôi lúc còn chung chung.',
    'Nội dung dễ hiểu, phù hợp cho sinh viên mới.',
    'Cần dẫn nguồn hoặc thông tin tham chiếu rõ hơn.',
    'Bot trả lời thân thiện và khá tự nhiên.',
    'Một số câu trả lời còn thiếu chi tiết thực tế.',
    'Tốc độ tốt, trải nghiệm sử dụng mượt.',
    'Thông tin đúng nhưng trình bày có thể gọn hơn.',
    'Mình hài lòng với chất lượng phản hồi hiện tại.',
    'Cần cải thiện độ chính xác với các câu hỏi chuyên sâu.',
    'Câu trả lời hữu ích và đúng trọng tâm.',
    'Bot hỗ trợ tốt nhưng nên có thêm ví dụ minh họa.',
    'Có ích khi tra cứu nhanh thông tin học vụ.',
    'Nội dung phản hồi khá đầy đủ và dễ hiểu.',
    'Đôi lúc bot trả lời chưa đúng ý mình lắm.',
    'Phản hồi nhanh, đáng tin và tiện cho sinh viên.',
    'Mong bot hỗ trợ thêm về học phí và thời khóa biểu.',
    'Chất lượng trả lời ổn định qua nhiều câu hỏi.',
    'Bot trả lời tốt với các câu hỏi thường gặp.',
];

function randomInt(min, max) {
    return Math.floor(Math.random() * (max - min + 1)) + min;
}

export const options = {
  scenarios: {
    default: {
      executor: 'shared-iterations',
      vus: Number.parseInt(__ENV.VUS || '50', 10),
      iterations: Number.parseInt(__ENV.FEEDBACK_COUNT || '1000', 10),
      maxDuration: __ENV.MAX_DURATION || '10m',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.05'],
  },
};

function ensureAdminSession() {
    if (authenticated) {
        return true;
    }

    const response = http.post(
        `${baseUrl}${loginEndpoint}`,
        JSON.stringify({ email: adminEmail, password: adminPassword }),
        {
            headers: {
                'Content-Type': 'application/json',
            },
            timeout: __ENV.REQUEST_TIMEOUT || '30s',
        }
    );

    const loggedIn = check(response, {
        'admin login accepted': (res) => res.status === 200,
    });
    authenticated = loggedIn;
    return loggedIn;
}

export default function() {
    if (!ensureAdminSession()) {
        return;
    }

    const suffix = `${__VU}-${__ITER}-${Date.now()}-${randomInt(1000, 9999)}`;
    const payload = {
        feedback_session_id: `seed-${suffix}`,
        assistant_response_count: randomInt(5, 12),
        response_time_rating: randomInt(1, 5),
        accuracy_rating: randomInt(1, 5),
        reliability_rating: randomInt(1, 5),
        helpfulness_rating: randomInt(1, 5),
        comment: commentPool[randomInt(0, commentPool.length - 1)],
    };

    const response = http.post(`${baseUrl}${endpoint}`, JSON.stringify(payload), {
        headers: {
            'Content-Type': 'application/json',
        },
        timeout: __ENV.REQUEST_TIMEOUT || '30s',
    });

    check(response, {
        'seed feedback accepted': (res) => res.status === 201,
    });
}
