from hashlib import sha256
import json

from tools.verify_archive_drift import artifact_status


def test_verify_distinguishes_authorized_integrity_from_archive_drift(tmp_path):
    run = tmp_path / 'run-test'
    run.mkdir()
    backup = tmp_path / 'backup'
    backup.mkdir()
    payload = {'baseline': {'metrics': {'total_return': 0.15}}}
    original = json.dumps(payload).encode()
    item = {'path': 'result.json', 'bytes': len(original), 'sha256': sha256(original).hexdigest()}
    path = run / item['path']
    path.write_bytes(original)
    (backup / 'run-test.result.json').write_bytes(original)
    assert artifact_status(run, item, backup) == 'match'

    payload['baseline']['integrity'] = {'status': 'BLOCKED'}
    path.write_text(json.dumps(payload), encoding='utf-8')
    assert artifact_status(run, item) == 'drift'
    assert artifact_status(run, item, backup) == 'integrity_only'

    payload['baseline']['metrics']['total_return'] = 0.16
    path.write_text(json.dumps(payload), encoding='utf-8')
    assert artifact_status(run, item, backup) == 'drift'
    assert artifact_status(run, {'path': '../outside.json'}) == 'invalid_path'
