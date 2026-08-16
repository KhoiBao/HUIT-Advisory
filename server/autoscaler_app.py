import os

from flask import Flask, jsonify, request

from logging_utils import attach_rotating_file_handler
from services.metrics_service import render_metrics_response
from services.swarm_autoscaler_service import SwarmAutoscalerService


app = Flask(__name__)
attach_rotating_file_handler(app.logger, 'autoscaler-service.log')
autoscaler_service = SwarmAutoscalerService()


@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy',
        'service': 'swarm-autoscaler',
    }), 200


@app.route('/snapshot', methods=['GET'])
def snapshot():
    service_name = request.args.get('service_name', '').strip()
    stack_name = request.args.get('stack_name', '').strip() or None

    if not service_name:
        return jsonify({'error': 'service_name is required'}), 400

    try:
        return jsonify(autoscaler_service.get_snapshot(service_name, stack_name)), 200
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        app.logger.exception('Snapshot failed')
        return jsonify({'error': str(exc)}), 500


@app.route('/alert', methods=['POST'])
def process_alert():
    payload = request.get_json(silent=True) or {}

    try:
        result = autoscaler_service.process_alert(payload)
        return jsonify(result), 200
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        app.logger.exception('Alert processing failed')
        return jsonify({'error': str(exc)}), 500


@app.route('/alertmanager/webhook', methods=['POST'])
def process_alertmanager_webhook():
    payload = request.get_json(silent=True) or {}

    try:
        result = autoscaler_service.process_alertmanager_webhook(payload)
        return jsonify(result), 200
    except Exception as exc:
        app.logger.exception('Alertmanager webhook processing failed')
        return jsonify({'error': str(exc)}), 500


@app.route('/metrics', methods=['GET'])
def metrics():
    return render_metrics_response()


if __name__ == '__main__':
    port = int(os.getenv('SCALER_PORT', 8090))
    app.logger.info('Starting autoscaler service on 0.0.0.0:%s', port)
    app.run(host='0.0.0.0', port=port)
