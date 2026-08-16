import json
import logging
import os
import subprocess
import time
import uuid
from datetime import datetime, timezone
from logging_utils import build_file_logger


class ScalerService:
    def __init__(self, default_artifact_dir=None):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.default_artifact_dir = default_artifact_dir or os.path.join(base_dir, 'artifacts', 'scaler')
        self.logger = build_file_logger('scaler-service', 'scaler-service.log', level=logging.INFO)
        self.logger.info('ScalerService initialized artifact_dir=%s', self.default_artifact_dir)

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _normalize_service_name(service_name: str, stack_name: str | None = None) -> str:
        service_name = (service_name or '').strip()
        stack_name = (stack_name or '').strip()

        if not service_name:
            raise ValueError('service_name is required')
        if stack_name and not service_name.startswith(f'{stack_name}_'):
            return f'{stack_name}_{service_name}'
        return service_name

    @staticmethod
    def _run_command(command: list[str]) -> str:
        logger = logging.getLogger('scaler-service')
        logger.info('Running command: %s', ' '.join(command))
        try:
            result = subprocess.run(command, capture_output=True, text=True, check=False)
        except FileNotFoundError as exc:
            logger.exception('Command failed because executable was not found')
            raise RuntimeError('docker CLI is not installed or not available in PATH') from exc

        if result.returncode != 0:
            error_message = result.stderr.strip() or result.stdout.strip() or 'unknown docker error'
            logger.error('Command failed rc=%s stderr=%s stdout=%s', result.returncode, result.stderr.strip(), result.stdout.strip())
            raise RuntimeError(error_message)

        logger.info('Command succeeded rc=%s', result.returncode)
        return result.stdout.strip()

    def _ensure_run_dir(self, run_id: str | None = None, artifact_dir: str | None = None):
        resolved_run_id = (run_id or uuid.uuid4().hex[:12]).strip()
        root_dir = os.path.abspath(artifact_dir or self.default_artifact_dir)
        run_dir = os.path.join(root_dir, resolved_run_id)
        os.makedirs(run_dir, exist_ok=True)
        return resolved_run_id, root_dir, run_dir

    @staticmethod
    def _read_json(file_path: str):
        with open(file_path, encoding='utf-8') as file:
            return json.load(file)

    @staticmethod
    def _write_json(file_path: str, payload: dict):
        with open(file_path, 'w', encoding='utf-8') as file:
            json.dump(payload, file, ensure_ascii=True, indent=2)

    @staticmethod
    def _append_jsonl(file_path: str, payload: dict):
        with open(file_path, 'a', encoding='utf-8') as file:
            file.write(json.dumps(payload, ensure_ascii=True) + '\n')

    def _inspect_service(self, swarm_service_name: str) -> dict:
        output = self._run_command(['docker', 'service', 'inspect', swarm_service_name])
        inspected = json.loads(output)
        if not inspected:
            raise RuntimeError(f'Unable to inspect service: {swarm_service_name}')
        return inspected[0]

    def _list_service_tasks(self, swarm_service_name: str) -> list[dict]:
        output = self._run_command([
            'docker', 'service', 'ps', swarm_service_name,
            '--no-trunc',
            '--format', '{{json .}}',
        ])
        if not output:
            return []

        tasks = []
        for line in output.splitlines():
            line = line.strip()
            if not line:
                continue
            tasks.append(json.loads(line))
        return tasks

    @staticmethod
    def _desired_replicas(inspected_service: dict, tasks: list[dict]) -> int:
        mode = (inspected_service.get('Spec') or {}).get('Mode') or {}
        replicated = mode.get('Replicated') or {}
        replicas = replicated.get('Replicas')
        if replicas is not None:
            return int(replicas)
        return sum(1 for task in tasks if (task.get('DesiredState') or '').lower() == 'running')

    @staticmethod
    def _summarize_tasks(tasks: list[dict]) -> dict:
        running_tasks = 0
        pending_tasks = 0
        failed_tasks = 0

        for task in tasks:
            desired_state = (task.get('DesiredState') or '').lower()
            current_state = (task.get('CurrentState') or '').lower()

            if desired_state == 'running' and current_state.startswith('running'):
                running_tasks += 1
            elif desired_state == 'running':
                pending_tasks += 1

            if any(keyword in current_state for keyword in ('failed', 'rejected', 'shutdown', 'complete')) and not current_state.startswith('running'):
                failed_tasks += 1

        return {
            'running_replicas': running_tasks,
            'pending_replicas': pending_tasks,
            'failed_tasks': failed_tasks,
        }

    def get_replica_snapshot(self, service_name: str, stack_name: str | None = None) -> dict:
        swarm_service_name = self._normalize_service_name(service_name, stack_name)
        inspected_service = self._inspect_service(swarm_service_name)
        tasks = self._list_service_tasks(swarm_service_name)
        task_summary = self._summarize_tasks(tasks)
        desired_replicas = self._desired_replicas(inspected_service, tasks)

        snapshot = {
            'timestamp': self._timestamp(),
            'service_name': service_name,
            'stack_name': stack_name or '',
            'swarm_service_name': swarm_service_name,
            'desired_replicas': desired_replicas,
            'running_replicas': task_summary['running_replicas'],
            'pending_replicas': task_summary['pending_replicas'],
            'failed_tasks': task_summary['failed_tasks'],
            'task_count': len(tasks),
        }
        self.logger.info(
            'Replica snapshot service=%s desired=%s running=%s pending=%s failed_tasks=%s task_count=%s',
            snapshot['swarm_service_name'],
            snapshot['desired_replicas'],
            snapshot['running_replicas'],
            snapshot['pending_replicas'],
            snapshot['failed_tasks'],
            snapshot['task_count'],
        )
        return snapshot

    def capture_baseline(
        self,
        service_name: str,
        stack_name: str | None = None,
        run_id: str | None = None,
        artifact_dir: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        resolved_run_id, artifact_root, run_dir = self._ensure_run_dir(run_id, artifact_dir)
        self.logger.info(
            'Capturing baseline run_id=%s service=%s stack=%s artifact_dir=%s',
            resolved_run_id,
            service_name,
            stack_name or '',
            artifact_root,
        )
        snapshot = self.get_replica_snapshot(service_name, stack_name)
        baseline_payload = {
            'run_id': resolved_run_id,
            'artifact_dir': artifact_root,
            'captured_at': snapshot['timestamp'],
            'baseline_replicas': snapshot['running_replicas'],
            'baseline_desired_replicas': snapshot['desired_replicas'],
            'snapshot': snapshot,
            'metadata': metadata or {},
        }
        self._write_json(os.path.join(run_dir, 'baseline.json'), baseline_payload)
        self._write_json(os.path.join(run_dir, 'metadata.json'), {
            'run_id': resolved_run_id,
            'service_name': service_name,
            'stack_name': stack_name or '',
            'artifact_dir': artifact_root,
            'metadata': metadata or {},
            'updated_at': self._timestamp(),
        })
        self.logger.info(
            'Baseline captured run_id=%s baseline_running=%s baseline_desired=%s run_dir=%s',
            resolved_run_id,
            baseline_payload['baseline_replicas'],
            baseline_payload['baseline_desired_replicas'],
            run_dir,
        )
        return baseline_payload

    def _load_baseline(self, run_dir: str) -> dict:
        baseline_path = os.path.join(run_dir, 'baseline.json')
        if not os.path.exists(baseline_path):
            raise RuntimeError(f'Baseline file not found: {baseline_path}')
        return self._read_json(baseline_path)

    def _resolve_baseline_replicas(self, run_dir: str, baseline_replicas: int | None = None) -> int:
        if baseline_replicas is not None:
            return int(baseline_replicas)
        baseline = self._load_baseline(run_dir)
        return int(baseline.get('baseline_replicas', 0))

    @staticmethod
    def _build_verdict_payload(
        verdict: str,
        run_id: str,
        artifact_root: str,
        baseline_replicas: int,
        expected_replicas: int,
        timeout_seconds: float,
        poll_interval_seconds: float,
        latest_snapshot: dict,
        matched_condition: str,
    ) -> dict:
        return {
            'verdict': verdict,
            'run_id': run_id,
            'artifact_dir': artifact_root,
            'baseline_replicas': baseline_replicas,
            'expected_replicas': expected_replicas,
            'timeout_seconds': timeout_seconds,
            'poll_interval_seconds': poll_interval_seconds,
            'matched_condition': matched_condition,
            'checked_at': latest_snapshot['timestamp'],
            'latest_snapshot': latest_snapshot,
        }

    def verify_scale_out(
        self,
        service_name: str,
        stack_name: str | None = None,
        run_id: str | None = None,
        artifact_dir: str | None = None,
        baseline_replicas: int | None = None,
        expected_scale_out_replicas: int | None = None,
        wait_timeout: float = 180.0,
        poll_interval: float = 5.0,
    ) -> dict:
        resolved_run_id, artifact_root, run_dir = self._ensure_run_dir(run_id, artifact_dir)
        baseline_count = self._resolve_baseline_replicas(run_dir, baseline_replicas)
        expected_replicas = int(expected_scale_out_replicas) if expected_scale_out_replicas is not None else baseline_count + 1
        history_path = os.path.join(run_dir, 'replica-history.jsonl')
        deadline = time.time() + max(float(wait_timeout), 0.0)
        latest_snapshot = None
        matched_condition = 'timeout'
        self.logger.info(
            'Scale-out verification started run_id=%s service=%s baseline=%s expected=%s timeout=%s poll_interval=%s',
            resolved_run_id,
            service_name,
            baseline_count,
            expected_replicas,
            float(wait_timeout),
            float(poll_interval),
        )

        while True:
            latest_snapshot = self.get_replica_snapshot(service_name, stack_name)
            self._append_jsonl(history_path, {
                'phase': 'scale_out',
                'snapshot': latest_snapshot,
            })

            observed_replicas = max(latest_snapshot['desired_replicas'], latest_snapshot['running_replicas'])
            if observed_replicas >= expected_replicas:
                matched_condition = 'desired_or_running_replicas_reached'
                verdict_payload = self._build_verdict_payload(
                    'PASS', resolved_run_id, artifact_root, baseline_count, expected_replicas,
                    float(wait_timeout), float(poll_interval), latest_snapshot, matched_condition,
                )
                self._write_json(os.path.join(run_dir, 'scale-out-verdict.json'), verdict_payload)
                self.logger.info(
                    'Scale-out verification passed run_id=%s observed=%s expected=%s',
                    resolved_run_id,
                    observed_replicas,
                    expected_replicas,
                )
                return verdict_payload

            if time.time() >= deadline:
                verdict_payload = self._build_verdict_payload(
                    'FAIL', resolved_run_id, artifact_root, baseline_count, expected_replicas,
                    float(wait_timeout), float(poll_interval), latest_snapshot, matched_condition,
                )
                self._write_json(os.path.join(run_dir, 'scale-out-verdict.json'), verdict_payload)
                self.logger.warning(
                    'Scale-out verification failed run_id=%s observed=%s expected=%s',
                    resolved_run_id,
                    observed_replicas,
                    expected_replicas,
                )
                return verdict_payload

            time.sleep(max(float(poll_interval), 0.1))

    def verify_scale_in(
        self,
        service_name: str,
        stack_name: str | None = None,
        run_id: str | None = None,
        artifact_dir: str | None = None,
        baseline_replicas: int | None = None,
        expected_scale_in_replicas: int | None = None,
        wait_timeout: float = 300.0,
        poll_interval: float = 5.0,
    ) -> dict:
        resolved_run_id, artifact_root, run_dir = self._ensure_run_dir(run_id, artifact_dir)
        baseline_count = self._resolve_baseline_replicas(run_dir, baseline_replicas)
        expected_replicas = int(expected_scale_in_replicas) if expected_scale_in_replicas is not None else baseline_count
        history_path = os.path.join(run_dir, 'replica-history.jsonl')
        deadline = time.time() + max(float(wait_timeout), 0.0)
        latest_snapshot = None
        matched_condition = 'timeout'
        self.logger.info(
            'Scale-in verification started run_id=%s service=%s baseline=%s expected=%s timeout=%s poll_interval=%s',
            resolved_run_id,
            service_name,
            baseline_count,
            expected_replicas,
            float(wait_timeout),
            float(poll_interval),
        )

        while True:
            latest_snapshot = self.get_replica_snapshot(service_name, stack_name)
            self._append_jsonl(history_path, {
                'phase': 'scale_in',
                'snapshot': latest_snapshot,
            })

            observed_replicas = max(latest_snapshot['desired_replicas'], latest_snapshot['running_replicas'])
            if observed_replicas <= expected_replicas:
                matched_condition = 'desired_and_running_replicas_reduced'
                verdict_payload = self._build_verdict_payload(
                    'PASS', resolved_run_id, artifact_root, baseline_count, expected_replicas,
                    float(wait_timeout), float(poll_interval), latest_snapshot, matched_condition,
                )
                self._write_json(os.path.join(run_dir, 'scale-in-verdict.json'), verdict_payload)
                self.logger.info(
                    'Scale-in verification passed run_id=%s observed=%s expected=%s',
                    resolved_run_id,
                    observed_replicas,
                    expected_replicas,
                )
                return verdict_payload

            if time.time() >= deadline:
                verdict_payload = self._build_verdict_payload(
                    'FAIL', resolved_run_id, artifact_root, baseline_count, expected_replicas,
                    float(wait_timeout), float(poll_interval), latest_snapshot, matched_condition,
                )
                self._write_json(os.path.join(run_dir, 'scale-in-verdict.json'), verdict_payload)
                self.logger.warning(
                    'Scale-in verification failed run_id=%s observed=%s expected=%s',
                    resolved_run_id,
                    observed_replicas,
                    expected_replicas,
                )
                return verdict_payload

            time.sleep(max(float(poll_interval), 0.1))
