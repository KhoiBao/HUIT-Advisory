from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest


HTTP_REQUESTS_TOTAL = Counter(
    'chatbot_http_requests_total',
    'Total HTTP requests handled by the chatbot server',
    ['method', 'endpoint', 'status'],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    'chatbot_http_request_duration_seconds',
    'HTTP request duration in seconds for the chatbot server',
    ['method', 'endpoint'],
    buckets=(0.1, 0.3, 0.5, 1, 2, 3, 5, 8, 13, 21, 34),
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    'chatbot_http_requests_in_progress',
    'HTTP requests currently in progress for the chatbot server',
    ['method', 'endpoint'],
)

CHAT_FEEDBACK_SUBMISSIONS_TOTAL = Counter(
    'chatbot_feedback_submissions_total',
    'Number of chat feedback submissions',
)

AUTOSCALER_ALERTS_TOTAL = Counter(
    'autoscaler_alerts_total',
    'Number of autoscaler alerts processed',
    ['source', 'direction', 'result'],
)

AUTOSCALER_SCALE_ACTIONS_TOTAL = Counter(
    'autoscaler_scale_actions_total',
    'Number of scale actions executed by the autoscaler',
    ['direction', 'result'],
)


def render_metrics_response():
    return generate_latest(), 200, {'Content-Type': CONTENT_TYPE_LATEST}


def resolve_endpoint_label(request) -> str:
    if getattr(request, 'url_rule', None) and getattr(request.url_rule, 'rule', None):
        return request.url_rule.rule
    return request.path or 'unknown'
