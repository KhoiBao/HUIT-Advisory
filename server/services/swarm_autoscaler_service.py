import logging
import os
import sys
import threading
import time
from datetime import datetime, timezone

import docker
from logging_utils import build_file_logger
from services.metrics_service import AUTOSCALER_ALERTS_TOTAL, AUTOSCALER_SCALE_ACTIONS_TOTAL


class SwarmAutoscalerService:
    def __init__(self):
        self.logger = build_file_logger('autoscaler-service', 'autoscaler-service.log', level=logging.INFO, include_stream=True)
        self._last_scaled_at: dict[str, float] = {}
        self._lock = threading.Lock()
        self.__docker_client = None
        self.logger.info('SwarmAutoscalerService initialized')

    @property
    def _docker_client(self):
        if self.__docker_client is None:
            if sys.platform == 'win32':
                default_url = 'npipe:////./pipe/docker_engine'
            else:
                default_url = 'unix:///var/run/docker.sock'
            self.__docker_client = docker.DockerClient(base_url=os.getenv('DOCKER_HOST', default_url))
        return self.__docker_client

    @staticmethod
    def _normalize_service_name(service_name: str, stack_name: str | None = None) -> str:
        service_name = (service_name or '').strip()
        stack_name = (stack_name or '').strip()

        if not service_name:
            raise ValueError('service_name is required')
        if stack_name and not service_name.startswith(f'{stack_name}_'):
            return f'{stack_name}_{service_name}'
        return service_name

    def _get_service(self, swarm_service_name: str):
        try:
            return self._docker_client.services.get(swarm_service_name)
        except docker.errors.NotFound as exc:
            raise RuntimeError(
                f"Docker Swarm service '{swarm_service_name}' does not exist. "
                "Deploy the chatbot as a Swarm service first, or pass the correct SERVICE_NAME/STACK_NAME."
            ) from exc
        except docker.errors.DockerException as exc:
            self.logger.exception('Docker SDK failed to get service %s', swarm_service_name)
            raise RuntimeError(str(exc)) from exc

    def _resolve_service(self, service_name: str, stack_name: str | None = None):
        swarm_service_name = self._normalize_service_name(service_name, stack_name)
        try:
            return swarm_service_name, self._get_service(swarm_service_name)
        except RuntimeError:
            if stack_name or '_' in service_name:
                raise

        suffix = f'_{service_name}'
        try:
            candidates = [service for service in self._docker_client.services.list() if service.name.endswith(suffix)]
        except docker.errors.DockerException as exc:
            self.logger.exception('Docker SDK failed to list services while resolving %s', service_name)
            raise RuntimeError(str(exc)) from exc

        if len(candidates) == 1:
            resolved_service = candidates[0]
            self.logger.info('Resolved bare service name %s to swarm service %s', service_name, resolved_service.name)
            return resolved_service.name, resolved_service

        if len(candidates) > 1:
            candidate_names = ', '.join(sorted(service.name for service in candidates))
            raise RuntimeError(
                f"Multiple Docker Swarm services match '{service_name}': {candidate_names}. "
                'Pass stack_name explicitly to disambiguate.'
            )

        raise RuntimeError(
            f"Docker Swarm service '{swarm_service_name}' does not exist. "
            "Deploy the chatbot as a Swarm service first, or pass the correct SERVICE_NAME/STACK_NAME."
        )

    @staticmethod
    def _desired_replicas(inspected_service: dict) -> int:
        mode = (inspected_service.get('Spec') or {}).get('Mode') or {}
        replicated = mode.get('Replicated') or {}
        replicas = replicated.get('Replicas')
        if replicas is None:
            raise RuntimeError('Service is not running in replicated mode')
        return int(replicas)

    @staticmethod
    def _parse_int(value, field_name: str, default: int | None = None) -> int | None:
        if value in (None, ''):
            return default
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'{field_name} must be an integer') from exc

    @staticmethod
    def _parse_direction(direction: str) -> str:
        normalized = (direction or '').strip().lower()
        if normalized in {'scale_out', 'out', 'up'}:
            return 'scale_out'
        if normalized in {'scale_in', 'in', 'down'}:
            return 'scale_in'
        raise ValueError('direction must be scale_out or scale_in')

    @staticmethod
    def _coalesce(source: dict | None, *keys: str) -> str | None:
        mapping = source or {}
        for key in keys:
            value = mapping.get(key)
            if value not in (None, ''):
                return value
        return None

    def get_snapshot(self, service_name: str, stack_name: str | None = None) -> dict:
        swarm_service_name, service = self._resolve_service(service_name, stack_name)
        service.reload()
        inspected = service.attrs
        replicas = self._desired_replicas(inspected)
        snapshot = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'service_name': service_name,
            'stack_name': stack_name or '',
            'swarm_service_name': swarm_service_name,
            'desired_replicas': replicas,
        }
        self.logger.info('Autoscaler snapshot service=%s replicas=%s', swarm_service_name, replicas)
        return snapshot

    def _can_scale(self, swarm_service_name: str, cooldown_seconds: int) -> tuple[bool, int]:
        with self._lock:
            now = time.time()
            last_scaled_at = self._last_scaled_at.get(swarm_service_name, 0)
            elapsed = now - last_scaled_at
            if cooldown_seconds > 0 and elapsed < cooldown_seconds:
                wait_seconds = max(1, int(cooldown_seconds - elapsed))
                return False, wait_seconds
            self._last_scaled_at[swarm_service_name] = now
            return True, 0

    def process_alert(self, payload: dict) -> dict:
        service_name = (payload.get('service_name') or '').strip()
        stack_name = (payload.get('stack_name') or '').strip() or None
        direction = self._parse_direction(payload.get('direction'))
        step = self._parse_int(payload.get('step'), 'step', 1) or 1
        cooldown_seconds = self._parse_int(payload.get('cooldown_seconds'), 'cooldown_seconds', 60) or 0
        min_replicas = self._parse_int(payload.get('min_replicas'), 'min_replicas')
        max_replicas = self._parse_int(payload.get('max_replicas'), 'max_replicas')
        reason = (payload.get('reason') or '').strip()

        if step < 1:
            raise ValueError('step must be >= 1')

        before = self.get_snapshot(service_name, stack_name)
        swarm_service_name = before['swarm_service_name']
        current_replicas = before['desired_replicas']

        if direction == 'scale_out':
            target_replicas = current_replicas + step
            if max_replicas is not None:
                target_replicas = min(target_replicas, max_replicas)
        else:
            target_replicas = current_replicas - step
            if min_replicas is not None:
                target_replicas = max(target_replicas, min_replicas)
            else:
                target_replicas = max(target_replicas, 1)

        if target_replicas == current_replicas:
            AUTOSCALER_SCALE_ACTIONS_TOTAL.labels(direction=direction, result='skipped_bound').inc()
            self.logger.info(
                'Autoscaler skipped service=%s direction=%s current=%s target=%s reason=%s',
                swarm_service_name,
                direction,
                current_replicas,
                target_replicas,
                reason or 'bound reached',
            )
            return {
                'action': 'skipped',
                'reason': 'replica_bound_reached',
                'before': before,
                'after': before,
                'direction': direction,
                'step': step,
                'min_replicas': min_replicas,
                'max_replicas': max_replicas,
            }

        can_scale, wait_seconds = self._can_scale(swarm_service_name, cooldown_seconds)
        if not can_scale:
            AUTOSCALER_SCALE_ACTIONS_TOTAL.labels(direction=direction, result='skipped_cooldown').inc()
            self.logger.info(
                'Autoscaler cooldown active service=%s wait_seconds=%s direction=%s reason=%s',
                swarm_service_name,
                wait_seconds,
                direction,
                reason or 'cooldown',
            )
            return {
                'action': 'skipped',
                'reason': 'cooldown_active',
                'wait_seconds': wait_seconds,
                'before': before,
                'after': before,
                'direction': direction,
                'step': step,
                'min_replicas': min_replicas,
                'max_replicas': max_replicas,
            }

        service = self._get_service(swarm_service_name)
        self.logger.info('Scaling service via Docker SDK service=%s target=%s', swarm_service_name, target_replicas)
        service.scale(target_replicas)
        after = self.get_snapshot(service_name, stack_name)
        AUTOSCALER_SCALE_ACTIONS_TOTAL.labels(direction=direction, result='scaled').inc()
        self.logger.info(
            'Autoscaler scaled service=%s direction=%s from=%s to=%s reason=%s',
            swarm_service_name,
            direction,
            current_replicas,
            after['desired_replicas'],
            reason or 'alert_received',
        )
        return {
            'action': 'scaled',
            'reason': reason or 'alert_received',
            'before': before,
            'after': after,
            'direction': direction,
            'step': step,
            'min_replicas': min_replicas,
            'max_replicas': max_replicas,
        }

    def process_alertmanager_webhook(self, payload: dict) -> dict:
        alerts = payload.get('alerts') or []
        common_labels = payload.get('commonLabels') or {}
        common_annotations = payload.get('commonAnnotations') or {}
        results = []

        self.logger.info(
            'Received Alertmanager webhook receiver=%s status=%s alerts=%s',
            payload.get('receiver', ''),
            payload.get('status', ''),
            len(alerts),
        )

        for alert in alerts:
            labels = {**common_labels, **(alert.get('labels') or {})}
            annotations = {**common_annotations, **(alert.get('annotations') or {})}
            alert_status = (alert.get('status') or '').lower()
            alert_name = self._coalesce(labels, 'alertname') or 'unknown_alert'

            if alert_status != 'firing':
                AUTOSCALER_ALERTS_TOTAL.labels(source='alertmanager', direction='ignored', result='non_firing').inc()
                results.append({
                    'alertname': alert_name,
                    'status': alert_status,
                    'action': 'ignored',
                    'reason': 'alert_not_firing',
                })
                continue

            autoscale_enabled = str(self._coalesce(labels, 'autoscale_enabled') or 'true').strip().lower()
            if autoscale_enabled not in {'1', 'true', 'yes', 'on'}:
                AUTOSCALER_ALERTS_TOTAL.labels(source='alertmanager', direction='ignored', result='disabled').inc()
                results.append({
                    'alertname': alert_name,
                    'status': alert_status,
                    'action': 'ignored',
                    'reason': 'autoscale_disabled',
                })
                continue

            alert_payload = {
                'service_name': self._coalesce(labels, 'autoscale_service_name', 'service_name'),
                'stack_name': self._coalesce(labels, 'autoscale_stack_name', 'stack_name'),
                'direction': self._coalesce(labels, 'autoscale_direction', 'direction'),
                'step': self._coalesce(labels, 'autoscale_step', 'step'),
                'cooldown_seconds': self._coalesce(labels, 'autoscale_cooldown_seconds', 'cooldown_seconds'),
                'min_replicas': self._coalesce(labels, 'autoscale_min_replicas', 'min_replicas'),
                'max_replicas': self._coalesce(labels, 'autoscale_max_replicas', 'max_replicas'),
                'reason': self._coalesce(annotations, 'summary', 'description') or alert_name,
            }

            try:
                direction = self._parse_direction(alert_payload['direction'])
                result = self.process_alert(alert_payload)
                AUTOSCALER_ALERTS_TOTAL.labels(source='alertmanager', direction=direction, result=result['action']).inc()
                results.append({
                    'alertname': alert_name,
                    'status': alert_status,
                    'result': result,
                })
            except Exception as exc:
                parsed_direction = str(alert_payload.get('direction') or 'unknown')
                AUTOSCALER_ALERTS_TOTAL.labels(source='alertmanager', direction=parsed_direction, result='error').inc()
                self.logger.exception('Failed to process alertmanager alert alertname=%s', alert_name)
                results.append({
                    'alertname': alert_name,
                    'status': alert_status,
                    'action': 'error',
                    'error': str(exc),
                })

        return {
            'receiver': payload.get('receiver', ''),
            'group_key': payload.get('groupKey', ''),
            'status': payload.get('status', ''),
            'processed_alerts': len(results),
            'results': results,
        }
