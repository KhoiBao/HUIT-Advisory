import http from 'k6/http';
import { check } from 'k6';

const baseUrl = __ENV.TARGET_URL || 'http://localhost:8087';
const endpoint = __ENV.CHATBOT_ENDPOINT || '/api/chat';
const vus = Number.parseInt(__ENV.VUS || '10', 10);
const iterations = Number.parseInt(__ENV.REQUEST_COUNT || '100', 10);
const maxDuration = __ENV.MAX_DURATION || '30m';
const timeout = __ENV.REQUEST_TIMEOUT || '30s';

let payloadTemplate = {};
if (__ENV.PAYLOAD_FILE) {
  payloadTemplate = JSON.parse(open(__ENV.PAYLOAD_FILE));
}

const message = __ENV.CHATBOT_MESSAGE || payloadTemplate.message || 'Xin chao';

export const options = {
  scenarios: {
    default: {
      executor: 'shared-iterations',
      vus,
      iterations,
      maxDuration,
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.20'],
  },
};

export default function () {
  const response = http.post(
    `${baseUrl}${endpoint}`,
    JSON.stringify({
      ...payloadTemplate,
      message,
    }),
    {
      headers: {
        'Content-Type': 'application/json',
      },
      timeout,
    }
  );

  check(response, {
    'status is 2xx': (res) => res.status >= 200 && res.status < 300,
  });
}
