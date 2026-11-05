#!/usr/bin/env python3
"""Read human text from local transcripts without changing history."""
import argparse
from contextlib import contextmanager
from datetime import date
import importlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys


BLOCKS = re.compile(
    r'<(command-name|command-message|command-args|local-command-stdout|'
    r'local-command-caveat|system-reminder|environment_context|user_instructions|'
    r'skill|skills_instructions|INSTRUCTIONS|imo-context)\b[^>]*>.*?</\1>',
    re.I | re.S,
)
INJECTED = re.compile(
    r'^\s*(?:#\s*AGENTS\.md instructions[^\n]*|'
    r'Base directory for this skill:[^\n]*)(?:\n|$)', re.I
)


def clean(content):
    if isinstance(content, list):
        content = '\n'.join(
            item.get('text', '') for item in content
            if isinstance(item, dict) and item.get('type') in ('text', 'input_text')
            and isinstance(item.get('text', ''), str)
        )
    if not isinstance(content, str):
        return ''
    # A skill expansion is supplied by the host, not authored by the person.
    if content.lstrip().startswith('Base directory for this skill:'):
        return ''
    if content.lstrip().startswith((
        '<task-notification>',
        'This session is being continued from a previous conversation',
    )):
        return ''
    pasted = []

    def preserve_paste(match):
        pasted.append('[pasted]\n' + match.group(1) + '\n[/pasted]')
        return f'\x00paste-{len(pasted) - 1}\x00'

    text = re.sub(r'<pasted_content\b[^>]*>(.*?)</pasted_content>',
                  preserve_paste, content, flags=re.I | re.S)
    text = BLOCKS.sub('', text)
    # Host-generated interruption and image-coordinate annotations are not requests.
    text = re.sub(
        r'^\s*\[(?:Request interrupted by user(?: for tool use)?|'
        r'Image: original [^\]\n]*)\]\s*$', '', text, flags=re.M,
    )
    if INJECTED.match(text):
        return ''
    # Conservatively reject unfinished injected blocks.
    if re.search(r'<(?:environment_context|user_instructions|skill|system-reminder|INSTRUCTIONS)\b', text, re.I):
        return ''
    for index, block in enumerate(pasted):
        text = text.replace(f'\x00paste-{index}\x00', block)
    return text.strip()


def user_text(record, source):
    if source == 'claude':
        if record.get('isMeta') or record.get('isSidechain'):
            return ''
        if record.get('type') == 'queue-operation' and record.get('operation') == 'enqueue':
            return clean(record.get('content'))
        if record.get('type') != 'user':
            return ''
        texts = [clean(record.get('message', {}).get('content'))]
        result = record.get('toolUseResult')
        if (isinstance(result, dict) and isinstance(result.get('questions'), list)
                and isinstance(result.get('answers'), dict)):
            # AskUserQuestion records the person's answers separately from tool output.
            for question in result['questions']:
                if isinstance(question, dict):
                    answer = result['answers'].get(question.get('question'))
                    if isinstance(answer, str):
                        texts.append(clean(answer))
        return '\n'.join(text for text in texts if text)
    payload = record.get('payload', {})
    if record.get('type') == 'response_item' and payload.get('role') == 'user':
        return clean(payload.get('content'))
    if record.get('type') == 'event_msg' and payload.get('type') == 'user_message':
        return clean(payload.get('message'))
    return ''


def assistant_text(record, source):
    if source == 'claude':
        if record.get('type') != 'assistant' or record.get('isMeta') or record.get('isSidechain'):
            return ''
        content = record.get('message', {}).get('content', [])
        part_type = 'text'
    else:
        payload = record.get('payload', {})
        if record.get('type') == 'event_msg' and payload.get('type') == 'agent_message':
            text = payload.get('message', '')
            return text if isinstance(text, str) else ''
        if record.get('type') != 'response_item' or payload.get('role') != 'assistant':
            return ''
        content = payload.get('content', [])
        part_type = 'output_text'
    if not isinstance(content, list):
        return ''
    return '\n'.join(part['text'] for part in content
                     if isinstance(part, dict) and part.get('type') == part_type
                     and isinstance(part.get('text'), str))


def zstd_backend():
    for name in ('compression.zstd', 'zstandard'):
        try:
            return name, importlib.import_module(name)
        except (ImportError, OSError):
            pass
    executable = shutil.which('zstd')
    return ('zstd', executable) if executable else None


@contextmanager
def history_stream(path):
    if path.suffix != '.zst':
        with path.open(encoding='utf-8') as stream:
            yield stream
        return
    backend = zstd_backend()
    if backend is None:
        raise OSError('No zstd decompressor available')
    name, decoder = backend
    if name == 'zstd':
        process = subprocess.Popen([decoder, '-dc', '--', str(path)],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            with io.TextIOWrapper(process.stdout, encoding='utf-8') as stream:
                yield stream
            if process.wait() != 0:
                raise OSError('zstd decompression failed')
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait()
    else:
        try:
            if name == 'compression.zstd':
                with decoder.open(path, 'rt', encoding='utf-8') as stream:
                    yield stream
            else:
                with path.open('rb') as raw:
                    with decoder.ZstdDecompressor().stream_reader(raw, read_across_frames=True) as reader:
                        with io.TextIOWrapper(reader, encoding='utf-8') as stream:
                            yield stream
        except decoder.ZstdError as exc:
            raise OSError('zstd decompression failed') from exc


def source_stats():
    return dict(files_read=0, zst_files_read=0, duplicate_sessions_skipped=0,
                automated_sessions_skipped=0, delegated_sessions_skipped=0,
                zst_files_skipped=0)


def records(path, warnings, stats=None, status=None):
    try:
        with history_stream(path) as stream:
            if stats is not None:
                stats['files_read'] += 1
                stats['zst_files_read'] += int(path.suffix == '.zst')
            # Preserve physical line ordinals even when a JSON record is invalid.
            for index, line in enumerate(stream):
                try:
                    row = json.loads(line)
                    if isinstance(row, dict):
                        yield index, row
                    else:
                        warnings[0] += 1
                except (ValueError, UnicodeError):
                    warnings[0] += 1
    except (OSError, EOFError, UnicodeError):
        warnings[0] += 1
        if status is not None:
            status['failed'] = True
        if stats is not None and path.suffix == '.zst':
            stats['zst_files_skipped'] += 1


def automated(meta, include_exec=False):
    if not include_exec and (meta.get("originator") == "codex_exec" or meta.get("source") == "exec"):
        return True
    # These fields describe the creator; do not search instruction text.
    value = json.dumps({k: meta.get(k) for k in
                       ('source', 'thread_source', 'originator')}).lower()
    return any(marker in value for marker in ('subagent', 'sub_agent', 'exec_worker', 'smoke', 'automation'))


def session_name(path):
    return path.name.removesuffix('.zst').removesuffix('.jsonl')


def codex_sessions(paths, warnings, stats, include_exec=False):
    # Index only metadata and record counts; do not retain transcript text in RAM.
    sessions = {}
    for path in paths:
        info = dict(path=path, session=session_name(path), project='', count=0,
                    automated=False, delegated=False)
        first_human = True
        found_meta = False
        status = {}
        for _, row in records(path, warnings, stats, status):
            info['count'] += 1
            if row.get('type') == 'session_meta' and not found_meta:
                meta = row.get('payload', {})
                info.update(session=meta.get('id') or meta.get('session_id') or info['session'],
                            project=meta.get('cwd', ''), automated=automated(meta, include_exec))
                found_meta = True
            if first_human:
                text = user_text(row, 'codex')
                if text:
                    info['delegated'] = text.startswith('[delegated]')
                    first_human = False
        if status.get('failed'):
            continue
        previous = sessions.get(info['session'])
        if previous is not None:
            stats['duplicate_sessions_skipped'] += 1
        if previous is None or info['count'] > previous['count']:
            sessions[info['session']] = info
    for info in sessions.values():
        if info['automated'] or info['delegated']:
            stats['automated_sessions_skipped'] += int(info['automated'])
            stats['delegated_sessions_skipped'] += int(info['delegated'])
        else:
            yield info


def messages(path, source, since, project_filter, warnings, include_exec=False,
             until=None, with_reply=False, max_chars=400, info=None, stats=None):
    project = info['project'] if info else ''
    session = info['session'] if info else session_name(path)
    previous = None
    first_human = True
    reply = ''
    queued = []
    delivered = None
    for index, row in records(path, warnings, stats):
        if source == 'codex' and row.get('type') == 'session_meta':
            meta = row.get('payload', {})
            if automated(meta, include_exec):
                if stats is not None:
                    stats['automated_sessions_skipped'] += 1
                return
            project = meta.get('cwd', '')
            session = meta.get('id') or meta.get('session_id') or session
        if source == 'claude':
            project = row.get('cwd') or project
            session = row.get('sessionId') or session
            if row.get('type') == 'queue-operation':
                operation = row.get('operation')
                if operation == 'enqueue':
                    queued.append(user_text(row, source))
                elif operation == 'dequeue':
                    delivered = queued.pop(0) if queued else None
                elif operation == 'remove':
                    removed = clean(row.get('content'))
                    if removed in queued:
                        queued.remove(removed)
                elif operation == 'popAll':
                    queued.clear()
        if with_reply:
            assistant = assistant_text(row, source)
            if assistant:
                reply = assistant[:max_chars]
        text = user_text(row, source)
        if not text:
            continue
        if source == 'claude' and row.get('type') == 'user':
            # Dequeue can replay an already emitted enqueue as a normal user turn.
            duplicate = text == delivered
            delivered = None
            if duplicate:
                continue
        if first_human:
            if text.startswith('[delegated]'):
                if stats is not None:
                    stats['delegated_sessions_skipped'] += 1
                return
            first_human = False
        stamp = row.get('timestamp') or row.get('payload', {}).get('timestamp', '')
        try:
            day = date.fromisoformat(stamp[:10])
        except (ValueError, TypeError):
            warnings[0] += 1
            continue
        # Codex may store the same turn as both an event and a response item.
        current = (text, row.get('type'))
        duplicate = (source == 'codex' and previous is not None
                     and previous[0] == text and previous[1] != current[1])
        previous = None if duplicate else current
        if duplicate or (since and day < since) or (until and day > until):
            continue
        if project_filter and project_filter not in project:
            continue
        result = {'source': source, 'date': stamp, 'project': project,
                  'session': session, 'text': text[:max_chars]}
        if with_reply:
            result.update(reply=reply, file=str(path), index=index)
        yield result


def self_test():
    samples = {
        'claude': [
            ('{"type":"user","message":{"content":[{"type":"text","text":"No, keep my edits.<system-reminder>hidden</system-reminder>"},{"type":"tool_result","content":"tool output"}]}}', 'No, keep my edits.'),
            ('{"type":"user","message":{"content":"<command-name>/help</command-name><local-command-stdout>output</local-command-stdout>"}}', ''),
        ],
        'codex': [
            ('{"type":"response_item","payload":{"role":"user","content":[{"type":"input_text","text":"<environment_context>injected</environment_context>Use pnpm."}]}}', 'Use pnpm.'),
            ('{"type":"event_msg","payload":{"type":"user_message","message":"<user_instructions>injected</user_instructions><skill>injected</skill>"}}', ''),
        ],
    }
    claude_cases = [
        ({'message': {'content': '<pasted_content>First</pasted_content> and <pasted_content><skill>My words</skill></pasted_content>'}}, '[pasted]\nFirst\n[/pasted] and [pasted]\n<skill>My words</skill>\n[/pasted]'),

        ({'message': {'content': '<task-notification><status>completed</status></task-notification>Read the output file.'}}, ''),
        ({'isMeta': True, 'message': {'content': '## Context Usage'}}, ''),
        ({'message': {'content': 'This session is being continued from a previous conversation that ran out of context. Summary follows.'}}, ''),
        ({'message': {'content': '<pasted_content source="clipboard">Quoted instructions</pasted_content>'}}, '[pasted]\nQuoted instructions\n[/pasted]'),
        ({'message': {'content': 'Please review <pasted_content source="clipboard">Quoted instructions</pasted_content> for errors.'}}, 'Please review [pasted]\nQuoted instructions\n[/pasted] for errors.'),
        ({'message': {'content': '[Request interrupted by user for tool use]'}}, ''),
        ({'message': {'content': '[Image: original 1280x2092, displayed at 1224x2000. Multiply coordinates by 1.05 to map to original image.]'}}, ''),
        ({'message': {'content': '[Image: original 1280x2092, displayed at 1224x2000.]\nFix this layout.'}}, 'Fix this layout.'),
        ({'message': {'content': [{'type': 'tool_result', 'content': 'Background output'}]}}, ''),
        ({'message': {'content': '<local-command-caveat>Host command notice</local-command-caveat>'}}, ''),
    ]
    samples['claude'].extend(
        (json.dumps(dict(record, type='user')), expected)
        for record, expected in claude_cases
    )
    for source, cases in samples.items():
        for raw, expected in cases:
            if user_text(json.loads(raw), source) != expected:
                print('self-test failed: ' + source, file=sys.stderr)
                return 1
    # Exercise whole-session filtering before the date window, without history I/O.
    from unittest.mock import patch
    session_cases = 0
    for source in ('claude', 'codex'):
        def human(text, stamp='2026-10-11'):
            if source == 'claude':
                return {'type': 'user', 'timestamp': stamp, 'message': {'content': text}}
            return {'type': 'event_msg', 'timestamp': stamp,
                    'payload': {'type': 'user_message', 'message': text}}

        def extracted(rows, include_exec=False):
            with patch.dict(messages.__globals__, records=lambda *args: enumerate(rows)):
                return list(messages(Path('sample.jsonl'), source, date(2026, 10, 10),
                                     None, [0], include_exec))

        for include_exec in (False, True):
            rows = [human('<system-reminder>injected</system-reminder>'),
                    human('[delegated] Do the work.', '2026-10-01'), human('Follow up.')]
            if extracted(rows, include_exec):
                print('self-test failed: delegated ' + source, file=sys.stderr)
                return 1
            session_cases += 1
        if len(extracted([human('My request.'), human('[delegated] quoted later')])) != 2:
            print('self-test failed: first human only ' + source, file=sys.stderr)
            return 1
        session_cases += 1
        if source == 'codex':
            for meta in ({'originator': 'codex_exec'}, {'source': 'exec'}):
                rows = [{'type': 'session_meta', 'payload': meta}, human('Worker request.')]
                if extracted(rows) or len(extracted(rows, True)) != 1:
                    print('self-test failed: exec opt-in', file=sys.stderr)
                    return 1
                session_cases += 1
            for meta in ({'source': {'subagent': 'worker'}}, {'originator': 'automation'}):
                rows = [{'type': 'session_meta', 'payload': meta}, human('Worker request.')]
                if extracted(rows) or extracted(rows, True):
                    print('self-test failed: automated session exclusion', file=sys.stderr)
                    return 1
                session_cases += 1
    integration_cases = integration_self_test()
    print(f'self-test passed: {sum(map(len, samples.values()))} sample lines, '
          f'{session_cases} session cases, {integration_cases} integration cases', file=sys.stderr)
    return 0


def integration_self_test():
    from contextlib import redirect_stderr, redirect_stdout
    from tempfile import TemporaryDirectory
    from unittest.mock import patch

    def human(text, stamp='2026-10-11'):
        return {'type': 'event_msg', 'timestamp': stamp,
                'payload': {'type': 'user_message', 'message': text}}

    def meta(session):
        return {'type': 'session_meta', 'payload': {'id': session, 'cwd': '/sample'}}

    def encoded(rows):
        return ''.join(json.dumps(row) + '\n' for row in rows).encode('utf-8')

    with TemporaryDirectory(prefix='history-extractor-test-') as directory:
        home = Path(directory)
        roots = history_roots(home)
        live, archive = roots['codex']
        claude = roots['claude'][0] / 'project'
        for root in (live, archive, claude):
            root.mkdir(parents=True)
        rows = [meta('duplicate'), human('Start', '2026-10-01'),
                {'type': 'response_item', 'payload': {'role': 'assistant', 'content': [
                    {'type': 'reasoning', 'text': 'hidden'},
                    {'type': 'output_text', 'text': 'Previous answer'}]}},
                human('Correction', '2026-10-10T23:59:59Z'),
                {'type': 'response_item', 'timestamp': '2026-10-10T23:59:59Z',
                 'payload': {'role': 'user', 'content': [
                     {'type': 'input_text', 'text': 'Correction'}]}},
                {'type': 'event_msg', 'payload': {'type': 'agent_message', 'message': 'Latest answer'}},
                human('Follow up'), human('Too late', '2026-10-12')]
        (live / 'short.jsonl').write_bytes(encoded(rows[:2]))
        winner = archive / 'long.jsonl'
        winner.write_bytes(encoded(rows))
        (live / 'delegated.jsonl').write_bytes(encoded([
            meta('delegated'), human('[delegated] task', '2026-10-01'), human('Follow up')]))
        (live / 'exec.jsonl').write_bytes(encoded([
            {'type': 'session_meta', 'payload': {'id': 'exec', 'source': 'exec'}}, human('Worker')]))
        claude_rows = [
            {'type': 'user', 'timestamp': '2026-10-01', 'sessionId': 'claude',
             'cwd': '/sample', 'message': {'content': 'Start'}},
            {'type': 'assistant', 'message': {'content': [
                {'type': 'thinking', 'thinking': 'hidden'},
                {'type': 'tool_use', 'name': 'tool'},
                {'type': 'text', 'text': 'Claude answer'}]}},
            {'type': 'assistant', 'isSidechain': True,
             'message': {'content': [{'type': 'text', 'text': 'Sidechain'}]}},
            {'type': 'assistant', 'isMeta': True,
             'message': {'content': [{'type': 'text', 'text': 'Meta'}]}},
            {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'tool'}]}},
            {'type': 'user', 'isMeta': True, 'message': {'content': 'Meta'}},
            {'type': 'user', 'isSidechain': True, 'message': {'content': 'Sidechain'}},
            {'type': 'user', 'timestamp': '2026-10-11', 'message': {'content': 'Correction'}},
        ]
        claude_file = claude / 'chat.jsonl'
        # Invalid lines still occupy an ordinal for later sed-based inspection.
        claude_file.write_bytes(encoded(claude_rows[:-1]) + b'not-json\n' + encoded(claude_rows[-1:]))
        subagents = claude / 'subagents'
        subagents.mkdir()
        (subagents / 'worker.jsonl').write_bytes(encoded(claude_rows))
        (claude / 'delegated.jsonl').write_bytes(encoded([
            {'type': 'user', 'timestamp': '2026-10-01', 'message': {'content': '[delegated] task'}}]))

        def run(*args):
            output, errors = io.StringIO(), io.StringIO()
            with patch.object(Path, 'home', return_value=home), redirect_stdout(output), redirect_stderr(errors):
                code = main(list(args))
            assert code == 0, errors.getvalue()
            return [json.loads(line) for line in output.getvalue().splitlines()], errors.getvalue()

        result, summary = run('--since', '2026-10-10', '--until', '2026-10-11',
                              '--with-reply', '--max-chars', '8')
        assert len(result) == 3, result
        codex = [row for row in result if row['source'] == 'codex']
        assert [(row['text'], row['reply'], row['index']) for row in codex] == [
            ('Correcti', 'Previous', 3), ('Follow u', 'Latest a', 6)]
        assert all(row['file'] == str(winner) and row['session'] == 'duplicate' for row in codex)
        claude_result = next(row for row in result if row['source'] == 'claude')
        assert (claude_result['reply'], claude_result['file'], claude_result['index']) == (
            'Claude a', str(claude_file), 8)
        assert 'duplicate_sessions_skipped=1' in summary and 'automated_sessions_skipped=1' in summary
        assert summary.count('delegated_sessions_skipped=1') == 2
        default, _ = run('--source', 'codex', '--until', '2026-10-10')
        assert len(default) == 2 and all(set(row) == {'source', 'date', 'project', 'session', 'text'}
                                         for row in default)
        empty_reply, _ = run('--source', 'codex', '--until', '2026-10-01', '--with-reply')
        assert len(empty_reply) == 1 and empty_reply[0]['reply'] == ''
        opted_in, _ = run('--source', 'codex', '--include-exec')
        assert {row['session'] for row in opted_in} == {'duplicate', 'exec'}
        filtered, _ = run('--project', '/other')
        assert filtered == []
        cases = 6

        input_rows = [
            {'type': 'assistant', 'cwd': '/input', 'sessionId': 'inputs',
             'message': {'content': [{'type': 'text', 'text': 'Before input'}]}},
            {'type': 'queue-operation', 'operation': 'enqueue', 'content': 'Queued request'},
            {'type': 'queue-operation', 'operation': 'dequeue'},
            {'type': 'user', 'message': {'content': 'Queued request'}},
            {'type': 'user', 'message': {'content': 'Queued request'}},
            {'type': 'queue-operation', 'operation': 'enqueue', 'content': 'Delivered via tools'},
            {'type': 'queue-operation', 'operation': 'remove', 'content': 'Delivered via tools'},
            {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'content': 'Tool output'}]}},
            {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'AskUserQuestion'}]}},
            {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'content': 'Answer wrapper'}]},
             'toolUseResult': {'questions': [{'question': 'Scope?'}, {'question': 'How?'}],
                               'answers': {'Scope?': 'Keep it scoped.', 'How?': 'Run the CLI.'}}},
            {'type': 'queue-operation', 'operation': 'enqueue', 'content': '<task-notification>Done</task-notification>'},
            {'type': 'queue-operation', 'operation': 'dequeue'},
            {'type': 'queue-operation', 'operation': 'popAll', 'content': 'Delivered via tools'},
        ]
        (claude / 'inputs.jsonl').write_bytes(encoded([
            dict(row, timestamp='2026-10-11') for row in input_rows]))
        (claude / 'queued-delegated.jsonl').write_bytes(encoded([
            {'type': 'queue-operation', 'operation': 'enqueue', 'content': '[delegated] task',
             'timestamp': '2026-10-11', 'cwd': '/input'}]))
        result, _ = run('--source', 'claude', '--project', '/input', '--with-reply')
        assert [(row['index'], row['text']) for row in result] == [
            (1, 'Queued request'), (4, 'Queued request'), (5, 'Delivered via tools'),
            (9, 'Keep it scoped.\nRun the CLI.')]
        assert all(row['reply'] == 'Before input' and row['session'] == 'inputs' for row in result)
        for flag in ('isMeta', 'isSidechain'):
            assert user_text(dict(input_rows[9], **{flag: True}), 'claude') == ''
            assert user_text(dict(input_rows[1], **{flag: True}), 'claude') == ''
        cases += 1

        compressed = archive / 'compressed.jsonl.zst'
        backend = zstd_backend()
        if backend:
            name, decoder = backend

            def compress(data):
                if name == 'zstd':
                    return subprocess.run([decoder, '-c'], input=data, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, check=True).stdout
                if name == 'compression.zstd':
                    return decoder.compress(data)
                return decoder.ZstdCompressor().compress(data)

            # Concatenated frames occur when compressed history is appended.
            compressed.write_bytes(compress(encoded([meta('compressed')])) +
                                   compress(encoded([human('Compressed')])))
            result, summary = run('--source', 'codex', '--since', '2026-10-11', '--with-reply')
            row = next(row for row in result if row['session'] == 'compressed')
            assert (row['text'], row['index'], row['file']) == ('Compressed', 1, str(compressed))
            assert 'zst_files_read=1' in summary
            cases += 1
        else:
            print('self-test skipped: .zst round trip (no decompressor available)', file=sys.stderr)
        compressed.write_bytes(b'not a zstd stream')
        with patch.dict(records.__globals__, zstd_backend=lambda: None):
            result, summary = run('--source', 'codex')
        assert len(result) == 4 and 'zst_files_skipped=1' in summary and 'zst_files_read=0' in summary
        cases += 1
        if backend:
            result, summary = run('--source', 'codex')
            assert len(result) == 4 and 'zst_files_skipped=1' in summary
            cases += 1
        for root in (live, archive, claude):
            output, errors = io.StringIO(), io.StringIO()
            with patch.object(Path, 'home', return_value=home), redirect_stdout(output), redirect_stderr(errors):
                try:
                    main(['--out', str(root / 'must-not-write.jsonl')])
                except SystemExit as exc:
                    assert exc.code == 2
                else:
                    raise AssertionError('Output inside history was accepted')
            assert not (root / 'must-not-write.jsonl').exists()
        return cases + 1


def history_roots(home):
    return {'claude': [home / '.claude/projects'],
            'codex': [home / '.codex/sessions', home / '.codex/archived_sessions']}


def history_paths(roots, source):
    patterns = ('*/*.jsonl',) if source == 'claude' else ('**/*.jsonl', '**/*.jsonl.zst')
    return sorted({path for root in roots for pattern in patterns for path in root.glob(pattern)
                   if 'subagents' not in path.parts})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', choices=('claude', 'codex', 'both'), default='both')
    parser.add_argument('--since', type=date.fromisoformat, metavar='YYYY-MM-DD')
    parser.add_argument('--until', type=date.fromisoformat, metavar='YYYY-MM-DD',
                        help='Inclusive end date')
    parser.add_argument('--project', help='Substring of the session working directory')
    parser.add_argument('--max-chars', type=int, default=400)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--with-reply', action='store_true',
                        help='Include the preceding assistant text and source file/record index')
    parser.add_argument('--include-exec', action='store_true',
                        help='Include Codex exec runs; delegated sessions remain excluded')
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.max_chars < 1:
        parser.error('--max-chars must be positive')
    if args.since and args.until and args.since > args.until:
        parser.error('--since must not be after --until')
    roots = history_roots(Path.home())
    if args.out:
        target = args.out.expanduser().resolve()
        if any(target.is_relative_to(root.resolve()) for source_roots in roots.values() for root in source_roots):
            parser.error('--out must not be inside a history directory')
        if args.out.expanduser().exists():
            parser.error('--out already exists; choose a new file')
    counts = {'claude': 0, 'codex': 0}
    stats = {source: source_stats() for source in roots}
    warnings = [0]
    output = None
    try:
        output = args.out.expanduser().open('x', encoding='utf-8') if args.out else sys.stdout
        for source, source_roots in roots.items():
            if args.source not in ('both', source):
                continue
            paths = history_paths(source_roots, source)
            sessions = (codex_sessions(paths, warnings, stats[source], args.include_exec)
                        if source == 'codex' else ({'path': path} for path in paths))
            for info in sessions:
                for row in messages(info['path'], source, args.since, args.project, warnings,
                                    args.include_exec, args.until, args.with_reply, args.max_chars,
                                    info=info if source == 'codex' else None,
                                    stats=stats[source] if source == 'claude' else None):
                    output.write(json.dumps(row, ensure_ascii=False) + '\n')
                    counts[source] += 1
    except (OSError, ValueError, TypeError) as exc:
        print('Extraction failed: ' + str(exc), file=sys.stderr)
        return 1
    finally:
        if output is not None and output is not sys.stdout:
            output.close()
    print(f"Extracted {sum(counts.values())} messages (claude={counts['claude']}, "
          f"codex={counts['codex']}); skipped unreadable/invalid records={warnings[0]}", file=sys.stderr)
    for source, values in stats.items():
        if args.source in ('both', source):
            print(source + ': ' + ', '.join(f'{key}={value}' for key, value in values.items()), file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
