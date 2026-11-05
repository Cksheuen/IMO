"""Exercise usage through the real CLI with a completely isolated history home."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .runner import ROOT


def _run_usage_report_smoke():
    print('[imo verify] read-only history usage report')
    with tempfile.TemporaryDirectory(prefix='imo-usage-') as temporary:
        home = Path(temporary)
        project = home / 'private-project'
        project.mkdir()
        (home / '.claude/skills/local-skill').mkdir(parents=True)
        claude = home / '.claude/projects/sample'
        codex = home / '.codex/sessions/2026/10/20'
        rules = json.loads((ROOT / '.imo/product/rules/rules.json').read_text())['rules']
        listed = [rule for rule in rules if rule['status'] == 'active'][:2]
        block = '<imo-context>\nActive IMO rules:\n' + ''.join(
            '- ' + rule['name'] + ': guidance\n' for rule in listed) + '</imo-context>'
        stamp = '2026-10-20T12:00:00Z'

        def write(path, rows):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(''.join(json.dumps(row) + '\n' for row in rows))

        def human(text, cwd=None):
            return dict(type='user', timestamp=stamp, cwd=str(cwd or project / 'app'),
                        message={'content': text})

        def assistant(parts, output=40):
            return dict(type='assistant', timestamp=stamp, message=dict(
                id='repeated-message', content=parts, usage=dict(input_tokens=10,
                cache_creation_input_tokens=20, cache_read_input_tokens=30, output_tokens=output)))

        def tool(name, value, identifier):
            return dict(type='tool_use', name=name, input=value, id=identifier)

        def response(kind, **payload):
            return dict(type='response_item', timestamp=stamp, payload=dict(type=kind, **payload))

        def meta(source='cli', cwd=None, timestamp=stamp, session=None):
            return dict(type='session_meta', timestamp=timestamp, payload=dict(
                source=source, cwd=str(cwd or project / 'app'), timestamp=timestamp, id=session))

        def token_count(total):
            return dict(type='event_msg', timestamp=stamp, payload=dict(type='token_count',
                        info={'total_token_usage': total}))

        skill_call = tool('Skill', {'skill': 'brainstorm'}, 'skill-one')
        write(claude / 'main.jsonl', [
            {'type': 'assistant', 'message': 'PRIVATE-ODD-RECORD'},
            {'type': 'assistant', 'message': {'content': None}},
            {'type': 'user', 'message': None},
            {'type': 'assistant', 'message': {'content': [
                tool('Bash', None, 'odd-input'), tool('Read', 'text', 'odd-read-input'),
                tool('Read', {'file_path': None}, 'odd-path')]}},
            {'type': 'attachment', 'attachment': {'type': 'hook_success',
                'hookEvent': 'SessionStart', 'stdout': json.dumps({
                    'hookSpecificOutput': {'additionalContext': block}})}},
            {'type': 'attachment', 'attachment': {'type': 'hook_additional_context',
                'hookEvent': 'SessionStart', 'content': [block]}, 'rendered': [{'content': block}]},
            human('PRIVATE-PROMPT'),
            assistant([skill_call], output=4),
            assistant([skill_call, tool('Read', {'file_path': '/repo/skills/eat/SKILL.md'}, 'read')]),
            assistant([tool('Bash', {'command': 'herdr agent start worker --kind codex'}, 'start')]),
            assistant([tool('Bash', {'command': 'herdr agent prompt worker "[delegated] PRIVATE-PROMPT"'}, 'prompt')]),
            assistant([tool('Read', {'file_path': '/repo/' + listed[0]['owner_surface']}, 'rule')]),
            assistant([tool('Agent', {'prompt': 'PRIVATE-PROMPT'}, 'agent'),
                       tool('Task', {'prompt': 'PRIVATE-PROMPT'}, 'task')]),
            human('<command-name>/eat</command-name>'),
            human('<command-name>/local-skill</command-name>'),
            human('<command-name>/unknown-command</command-name>'),
            human([{'type': 'tool_result', 'content': '<imo-context>\nActive IMO rules:\n'
                    '- Evidence First: not an injection\n</imo-context>'}]),
        ])
        # Reader warnings remain counts; malformed contents must never be printed.
        with (claude / 'main.jsonl').open('a') as stream:
            stream.write('PRIVATE-INVALID-RECORD\n')
        developer = block + '\n' + '\n'.join('/repo/skills/' + name + '/SKILL.md'
                    for name in ('delegate', 'architecture-health', 'eat'))
        patch = ('*** Begin Patch\n*** Update File: .imo/product/skills/architecture-health/SKILL.md\n'
                 '@@\n-old\n+new\n*** Update File: ~/.codex/skills/delegate/SKILL.md\n'
                 '@@\n-old\n+new\n*** Update File: ' + listed[0]['owner_surface'] +
                 '\n@@\n-old\n+new\n*** End Patch')
        nested_patch = ('*** Begin Patch\n*** Add File: fixture.py\n+patch = ' + json.dumps(patch)
                        + '\n+path = "~/.codex/skills/delegate/SKILL.md"\n*** End Patch')
        variable_patch = patch.replace('*** End Patch',
            '*** Update File: skills/eat/SKILL.md\n@@\n-old\n+new\n'
            '*** Update File: skills/patch-only/SKILL.md\n@@\n-old\n+new\n*** End Patch')
        worker_rows = [
            {'type': 'response_item', 'payload': 'PRIVATE-ODD-RECORD'},
            meta(session='fixture-worker'),
            {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': 'text'}},
            response('local_shell_call', call_id='odd-action', action=None),
            response('message', role='developer', content=None),
            response('message', role='developer', content=[{'type': 'input_text', 'text': developer}]),
            response('message', role='user', content=[{'type': 'input_text', 'text': '# AGENTS.md instructions\nInjected'}]),
            response('message', role='user', content=[{'type': 'input_text', 'text': '[delegated] PRIVATE-PROMPT'}]),
            response('custom_tool_call', call_id='custom', name='exec', input='cat skills/eat/SKILL.md'),
            dict(response('function_call', call_id='function', name='shell', arguments=json.dumps({
                'command': 'cat .imo/product/skills/brainstorm/SKILL.md ' + listed[0]['owner_surface']})),
                timestamp='2026-10-21T12:00:00Z'),
            response('custom_tool_call', call_id='dev-only', name='exec',
                     input='cat .imo/product/skills/architecture-health/SKILL.md'),
            response('function_call', call_id='function-patch', name='apply_patch',
                     arguments=json.dumps({'patch': patch})),
            response('custom_tool_call', call_id='custom-patch', name='apply_patch', input=patch),
            response('custom_tool_call', call_id='exec-patch', name='exec', input=patch),
            response('custom_tool_call', call_id='variable-patch', name='exec',
                     input='const patch = ' + json.dumps(variable_patch) + '; await tools.apply_patch(patch);'),
            response('custom_tool_call', call_id='wrapped-patch', name='exec',
                     input='text(await tools.apply_patch(' + json.dumps(nested_patch) + '));\n'
                           'text(await tools.exec_command({cmd:"cat ~/.codex/skills/brainstorm/SKILL.md"}));'),
            response('local_shell_call', call_id='local', action={
                'command': ['bash', '-lc', 'cat skills/learn-from-history/SKILL.md']}),
            response('custom_tool_call_output', output='skills/delegate/SKILL.md'),
            {'type': 'turn_context', 'payload': {'text': 'skills/delegate/SKILL.md'}},
            {'type': 'world_state', 'payload': {'text': 'skills/delegate/SKILL.md'}},
            token_count({'input_tokens': 999, 'total_tokens': 999}),
            token_count({'input_tokens': 110, 'cached_input_tokens': 15,
                         'output_tokens': 22, 'reasoning_output_tokens': 2, 'total_tokens': 132}),
        ]
        write(codex / 'worker.jsonl', worker_rows)
        # Same ID, longer archived copy: use the shared reader's chosen winner.
        write(home / '.codex/archived_sessions/worker-copy.jsonl', worker_rows + [
            token_count({'input_tokens': 111, 'cached_input_tokens': 15,
                         'output_tokens': 22, 'reasoning_output_tokens': 2, 'total_tokens': 133})])
        write(codex / 'exec.jsonl', [meta('exec'),
            response('message', role='user', content=[{'type': 'input_text', 'text': '[delegated] PRIVATE-PROMPT'}]),
            response('function_call', call_id='helper', name='exec_command', arguments=json.dumps({
                'cmd': 'python .imo/product/skills/delegate/scripts/start_worker.py fixture-worker --model fixture-model'})),
            token_count({'input_tokens': 4, 'output_tokens': 6, 'total_tokens': 10})])
        write(claude / 'worker.jsonl', [human('<system-reminder>injected</system-reminder>'),
                                      human('[delegated] PRIVATE-PROMPT')])
        write(claude / 'outside.jsonl', [human('PRIVATE-PROMPT', home / 'private-project-other')])
        write(claude / 'old-session.jsonl', [dict(human('PRIVATE-PROMPT'), timestamp='2020-01-01')])
        write(claude / 'old-mtime.jsonl', [human('PRIVATE-PROMPT')])
        os.utime(claude / 'old-mtime.jsonl', (0, 0))
        write(home / '.codex/sessions/2020/01/01/old.jsonl.zst', [{'invalid': 'compressed'}])
        write(home / '.codex/sessions/2027/01/01/future.jsonl', [meta(timestamp='2027-01-01')])
        # An --until filter must use the session start, not a recently updated mtime.
        write(home / '.codex/archived_sessions/old.jsonl', [meta(timestamp='2020-01-01')])
        env = dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE='1',
                   IMO_PROJECT_RUNTIME_ROOT=str(home / 'must-not-create-runtime'))
        base = ['./imo', 'usage', '--home', str(home), '--since', '2026-10-20', '--until', '2026-10-20']

        def snapshot():
            return {str(path.relative_to(home)): (path.stat().st_mtime_ns,
                    hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None)
                    for path in home.rglob('*')}

        before = snapshot()

        def run(*options):
            result = subprocess.run(base + list(options), cwd=ROOT, env=env,
                                    capture_output=True, text=True, check=False)
            assert result.returncode == 0, 'usage CLI failed'
            assert not result.stderr, 'usage CLI printed unexpected diagnostics'
            for private in ('PRIVATE-PROMPT', 'PRIVATE-INVALID-RECORD', 'PRIVATE-ODD-RECORD', str(home), 'herdr agent'):
                assert private not in result.stdout, 'usage report leaked transcript details'
            return json.loads(result.stdout) if '--json' in options else result.stdout

        try:
            report = run('--json', '--project', str(project))
            skills = {skill['name']: skill for skill in report['skills']}
            assert report['sessions'] == 4
            assert report['files_scanned'] == 8 and report['files_skipped'] == 7
            assert report['duplicate_sessions_skipped'] == 1
            assert report['files_skipped_before_scan'] == 3
            assert report['warnings'] == 1
            assert report['tokens']['claude']['main']['sessions'] == report['tokens']['codex']['worker']['sessions'] == 1, 'odd containers interrupted valid records'
            assert skills['brainstorm']['uses'] == skills['brainstorm']['sessions'] == 2
            assert skills['brainstorm']['dev_reads'] == 1
            assert skills['brainstorm']['by_host_role']['codex']['worker'] == {
                'uses': 1, 'dev_reads': 1, 'sessions': 1}
            assert skills['brainstorm']['last_used'] == '2026-10-20'
            assert skills['eat']['uses'] == 3 and skills['eat']['sessions'] == 2
            assert skills['learn-from-history']['uses'] == 1
            assert skills['eat']['by_host_role']['claude']['main']['uses'] == 2
            assert skills['local-skill']['uses'] == 1
            assert 'unknown-command' not in skills
            assert 'patch-only' not in skills, 'variable patch body counted as a skill read'
            assert skills['delegate']['unused'] and skills['architecture-health']['unused']
            assert skills['delegate']['uses'] == skills['delegate']['dev_reads'] == 0
            assert skills['architecture-health']['dev_reads'] == 1
            assert skills['architecture-health']['sessions'] == 0
            assert skills['architecture-health']['last_used'] is None
            assert skills['eat']['by_host_role']['codex']['worker']['uses'] == 1
            assert skills['eat']['last_used'] == '2026-10-20'
            for rule in listed:
                assert report['rules'][rule['id']]['injected_sessions'] == 2
            assert report['rules']['evidence-first']['injected_sessions'] == 0
            assert report['rules'][listed[0]['id']]['detail_reads'] == 2
            delegated = report['rules']['delegated-coding']
            assert delegated['worker_starts'] == 2 and delegated['delegated_prompts'] == 1
            assert delegated['worker_sessions'] == 2 and delegated['subagent_spawns'] == 2
            assert report['tokens']['claude']['main']['total_tokens'] == 100
            assert report['tokens']['codex']['worker']['total_tokens'] == 133
            assert report['tokens']['codex']['worker']['cached_input_tokens'] == 15
            assert report['tokens']['codex']['exec']['total_tokens'] == 10
            assert report['context']['sessions'] == report['context']['blocks'] == 2
            assert report['context']['total_chars'] == 2 * len(block)
            assert report['context']['approx_tokens'] == len(block) / 2
            reach = report['context']['by_host_role']
            assert reach['claude']['main'] == {'sessions': 1, 'sessions_with_context': 1}
            assert reach['claude']['worker'] == {'sessions': 1, 'sessions_with_context': 0}
            assert reach['codex']['worker'] == {'sessions': 1, 'sessions_with_context': 1}
            assert reach['codex']['exec'] == {'sessions': 1, 'sessions_with_context': 0}
            assert sum(group['sessions'] for roles in reach.values() for group in roles.values()) == report['sessions']
            assert sum(group['sessions_with_context'] for roles in reach.values()
                       for group in roles.values()) == report['context']['sessions']
            text_report = run('--project', str(project))
            assert len(text_report.splitlines()) <= 60
            assert 'architecture-health: 0/0 dev=1' in text_report
            assert 'duplicate sessions skipped: 1' in text_report
            assert 'Context reach: claude/main 1/1 claude/worker 0/1 codex/worker 1/1 codex/exec 0/1' in text_report
            assert 'mean_total_tokens=133.0' in text_report
            claude_report = run('--json', '--host', 'claude')
            assert claude_report['sessions'] == 3
            assert claude_report['tokens']['claude']['main']['mean_total_tokens'] == 50
            assert run('--json', '--host', 'codex')['sessions'] == 2
            assert run('--json', '--home', str(home / 'absent'))['files_scanned'] == 0
            assert snapshot() == before, 'usage changed history or runtime state'

            # Exercise compressed history through the same optional reader backend.
            spec = importlib.util.spec_from_file_location('imo_usage_smoke',
                        ROOT / '.imo/product/scripts/usage_report.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            backend = module.load_extractor().zstd_backend()
            if backend:
                name, decoder = backend
                raw = (json.dumps(meta()) + '\n').encode()
                if name == 'zstd':
                    data = subprocess.run([decoder, '-c'], input=raw, capture_output=True, check=True).stdout
                elif name == 'compression.zstd':
                    data = decoder.compress(raw)
                else:
                    data = decoder.ZstdCompressor().compress(raw)
                (codex / 'compressed.jsonl.zst').write_bytes(data)
                before = snapshot()
                compressed = run('--json', '--host', 'codex')
                assert compressed['sessions'] == 3 and compressed['warnings'] == 0
                assert snapshot() == before

            # The checkout cwd changes only bare relative paths; projected host
            # paths remain uses even when their symlinks target the source tree.
            host_skills = home / '.codex/skills'
            host_skills.mkdir(parents=True)
            (host_skills / 'eat').symlink_to(ROOT / '.imo/product/skills/eat', target_is_directory=True)
            source_rows = [meta(cwd=ROOT / '.imo')]
            for index, path in enumerate((
                    'skills/eat/SKILL.md', './skills/eat/SKILL.md',
                    str(ROOT / 'skills/eat/SKILL.md'),
                    str(ROOT / '.imo/product/skills/eat/SKILL.md'),
                    '~/.codex/skills/eat/SKILL.md', str(host_skills / 'eat/SKILL.md'),
                    '~/.claude/skills/eat/SKILL.md', '~/.agents/skills/eat/SKILL.md',
                    '~/.claude/plugins/cache/example/skills/eat/SKILL.md')):
                source_rows.append(response('custom_tool_call', call_id='source-' + str(index),
                                            name='exec', input='cat ' + path))
            write(codex / 'source.jsonl', source_rows)
            write(claude / 'source.jsonl', [human('PRIVATE-PROMPT', ROOT / '.imo'),
                assistant([tool('Read', {'file_path': str(ROOT / '.imo/product/skills/delegate/SKILL.md')}, 'source-read'),
                           tool('Read', {'file_path': 'skills/delegate/SKILL.md'}, 'relative-read'),
                           tool('Read', {'file_path': str(ROOT / 'skills/delegate/SKILL.md')}, 'projection-read'),
                           tool('Read', {'file_path': '~/.claude/skills/delegate/SKILL.md'}, 'host-read'),
                           tool('Skill', {'skill': 'delegate'}, 'source-skill')]),
                human('<command-name>/delegate</command-name>', ROOT / '.imo')])
            before = snapshot()
            source_report = run('--json', '--project', str(ROOT))
            source_skills = {skill['name']: skill for skill in source_report['skills']}
            assert source_report['sessions'] == 2
            assert source_skills['eat']['dev_reads'] == 4 and source_skills['eat']['uses'] == 5
            assert source_skills['delegate']['dev_reads'] == 3 and source_skills['delegate']['uses'] == 3
            assert source_skills['eat']['sessions'] == source_skills['delegate']['sessions'] == 1
            assert source_report['context']['by_host_role']['codex']['main'] == {
                'sessions': 1, 'sessions_with_context': 0}
            assert snapshot() == before

            # Warn only for sufficiently large main groups below 50% reach.
            for case, sessions, reached in (('low', 5, 2), ('half', 6, 3), ('small', 4, 0)):
                cwd = home / ('reach-' + case)
                for index in range(sessions):
                    rows = [meta(cwd=cwd)]
                    if index < reached:
                        rows.append(response('message', role='developer',
                                             content=[{'type': 'input_text', 'text': block}]))
                    write(codex / f'reach-{case}-{index}.jsonl', rows)
            for role in ('worker', 'exec', 'subagent'):
                for index in range(5):
                    source = {'subagent': {'thread_spawn': {}}} if role == 'subagent' else 'exec' if role == 'exec' else 'cli'
                    write(codex / f'reach-{role}-{index}.jsonl', [
                        meta(source, cwd=home / 'reach-low'),
                        response('message', role='user', content=[{
                            'type': 'input_text', 'text': '[delegated] PRIVATE-PROMPT'}]),
                        token_count({'input_tokens': 2, 'output_tokens': 3, 'total_tokens': 5})])
            before = snapshot()
            low = run('--json', '--project', str(home / 'reach-low'))
            assert low['context']['warnings'] == [{'host': 'codex', 'role': 'main',
                'sessions': 5, 'sessions_with_context': 2}]
            assert low['context']['by_host_role']['codex']['subagent'] == {
                'sessions': 5, 'sessions_with_context': 0}
            assert low['tokens']['codex']['subagent']['total_tokens'] == 25
            low_lines = run('--project', str(home / 'reach-low')).splitlines()
            warning_line = ('Warning: codex/main context reach 2/5 (40%); '
                            'check ./imo global doctor and Codex /hooks trust.')
            reach_index = next(index for index, line in enumerate(low_lines)
                               if line.startswith('Context reach:'))
            assert low_lines[reach_index + 1] == warning_line
            assert [line for line in low_lines if line.startswith('Warning:')] == [warning_line]
            for case in ('half', 'small'):
                assert run('--json', '--project', str(home / ('reach-' + case)))['context']['warnings'] == []
            assert snapshot() == before

            helper = '.imo/product/skills/delegate/scripts/start_worker.py'
            negative = home / 'helper-negative'
            non_launches = ['cat ' + helper, 'python3 ' + helper + ' --self-test',
                            'python3 ' + helper + ' worker --self-test',
                            'python3 ' + helper, 'echo "python3 ' + helper + ' worker"']
            write(claude / 'helper-negative.jsonl', [human('PRIVATE-PROMPT', negative),
                assistant([tool('Read', {'file_path': helper}, 'read-helper'),
                           tool('Agent', {'prompt': 'python3 ' + helper + ' worker'}, 'prompt-helper')]
                          + [tool('Bash', {'command': command}, 'negative-' + str(index))
                             for index, command in enumerate(non_launches)])])
            write(codex / 'helper-negative.jsonl', [meta(cwd=negative),
                response('function_call', name='spawn_agent', arguments=json.dumps({
                    'message': 'python3 ' + helper + ' worker'})),
                response('local_shell_call', action={'command': ['bash', '-lc', 'cat ' + helper]}),
                response('custom_tool_call', name='exec', input='await tools.spawn_agent({message:'
                         + json.dumps('python3 ' + helper + ' worker') + '});')]
                + [response('custom_tool_call', name='exec', input='await tools.exec_command({cmd:'
                            + json.dumps(command) + '});') for command in non_launches])
            positive = home / 'helper-positive'
            launch = 'python3 -B ' + helper + ' fixture-worker --model fixture-model'
            write(claude / 'helper-positive.jsonl', [human('PRIVATE-PROMPT', positive),
                assistant([tool('Bash', {'command': launch}, 'launch-helper')])])
            write(codex / 'helper-positive.jsonl', [meta(cwd=positive),
                response('function_call', name='exec_command', arguments=json.dumps({'cmd': launch})),
                response('local_shell_call', action={'command': ['bash', '-lc', launch]}),
                response('custom_tool_call', name='exec', input='await tools.exec_command({cmd:'
                         + json.dumps(launch) + '});')])
            before = snapshot()
            assert run('--json', '--project', str(negative))['rules']['delegated-coding']['worker_starts'] == 0
            assert run('--json', '--project', str(positive))['rules']['delegated-coding']['worker_starts'] == 4
            assert snapshot() == before

            commands_project = home / 'command-fixtures'
            invocation = (
                'imo usage && ./imo global doctor || /repo/imo budget audit; '
                'scripts/imo.sh codex context | /repo/.imo/product/scripts/imo.sh learning profile status; '
                '(node /repo/bin/imo.js metrics summary --json)\n'
                'IMO_TRACE_ID=fixture ./imo usage\nimo PRIVATE-PROMPT\n'
                'imo learning retired-subcommand\n')
            mentions = (
                'echo "imo usage; ./imo usage && imo usage"\n'
                "printf '%s' 'imo usage | imo usage'\n"
                "cat <<'EOF'\nimo usage\n./imo usage; imo usage\nEOF\n"
                'cat <<-ONE <<"TWO"\n\timo usage\n\tONE\nimo usage\nTWO\n'
                '# imo usage\ncat /repo/imo usage\n'
                'echo ";" imo usage\ncommand -v imo\n')
            write(claude / 'commands-main.jsonl', [human('PRIVATE-PROMPT', commands_project),
                dict(human('<bash-input>imo metrics summary --json</bash-input>', commands_project), isMeta=True),
                human('Mention <bash-input>imo usage</bash-input>', commands_project),
                human([{'type': 'tool_result', 'content': '<bash-input>imo usage</bash-input>'}], commands_project),
                assistant([tool('Bash', {'command': invocation + mentions}, 'cli-commands')])])
            write(claude / 'commands-worker.jsonl', [human('[delegated] PRIVATE-PROMPT', commands_project),
                assistant([tool('Bash', {'command': './imo usage'}, 'worker-usage')])])
            usage_call = response('function_call', name='exec_command', call_id='cli-usage',
                                  arguments=json.dumps({'cmd': './imo usage'}))
            write(codex / 'commands-main.jsonl', [meta(cwd=commands_project), usage_call, usage_call,
                response('custom_tool_call', name='exec', input='text(await tools.exec_command({cmd:'
                         + json.dumps('node /repo/bin/imo.js metrics summary') + '}));'),
                response('function_call', name='exec_command', arguments=json.dumps({'cmd': mentions}))])
            for role in ('worker', 'exec', 'subagent'):
                source = {'subagent': {}} if role == 'subagent' else 'exec' if role == 'exec' else 'cli'
                write(codex / f'commands-{role}.jsonl', [meta(source, cwd=commands_project),
                    response('message', role='user', content=[{'type': 'input_text', 'text': '[delegated] PRIVATE-PROMPT'}]),
                    response('local_shell_call', action={'command': ['bash', '-lc', './imo usage']})])
            before = snapshot()
            commands = run('--json', '--project', str(commands_project))['commands']
            assert commands['usage'] == {'uses': 7, 'sessions': 6, 'by_host_role': {
                'claude': {'main': 2, 'worker': 1}, 'codex': {'main': 1, 'worker': 1, 'exec': 1, 'subagent': 1}}}, commands
            assert commands['metrics summary'] == {'uses': 3, 'sessions': 2,
                'by_host_role': {'claude': {'main': 2}, 'codex': {'main': 1}}}
            for key in ('global doctor', 'budget audit', 'codex context', 'learning profile',
                        'learning retired-subcommand', 'other'):
                assert commands[key] == {'uses': 1, 'sessions': 1, 'by_host_role': {'claude': {'main': 1}}}
            assert len(commands) == 8, commands
            command_lines = run('--project', str(commands_project)).split('IMO commands:', 1)[1].split('Rules:', 1)[0].splitlines()
            assert command_lines[1].startswith('  usage: 7/6 ')
            assert command_lines[2].startswith('  metrics summary: 3/2 ')
            assert snapshot() == before
            print('[imo verify] ok: read-only history usage report')
            return True
        except (AssertionError, OSError, ValueError, subprocess.SubprocessError) as exc:
            print('[imo verify] failed: history usage report: ' + str(exc), file=sys.stderr)
            return False
