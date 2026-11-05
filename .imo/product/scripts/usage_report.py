#!/usr/bin/env python3
"""Read-only, session-windowed skill, rule, context and token usage report."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import re
import shlex
import sys
import time


# Importing the shared reader must not create a cache beside history tooling.
sys.dont_write_bytecode = True
PRODUCT = Path(__file__).resolve().parents[1]
HOSTS = ('claude', 'codex')
ROLES = ('main', 'worker', 'exec', 'subagent')
SKILL_PATH = re.compile(
    r'(?<![\w.-])(?P<path>(?:[^\s\"\'`\\<>=|;(){}\[\],]+/)?'
    r'skills/(?P<name>[\w.:-]+)/SKILL\.md)\b')
SKILL_NAME = re.compile(r'[\w.:-]+\Z')
CONTEXT = re.compile(r'<imo-context>.*?</imo-context>', re.S)
SLASH = re.compile(r'<command-name>/([^<\s]+)</command-name>')
BASH_INPUT = re.compile(r'^<bash-input>(.*?)</bash-input>$', re.S)
WORKER_PROMPT = re.compile(r'\bherdr\s+agent\s+prompt\b')
QUOTED_TEXT = r'''(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)'''
CLAUDE_TOKENS = ('input_tokens', 'cache_creation_input_tokens',
                 'cache_read_input_tokens', 'output_tokens')
CODEX_TOKENS = ('input_tokens', 'cached_input_tokens', 'cache_write_input_tokens',
                'output_tokens', 'reasoning_output_tokens', 'total_tokens')
SHELL_TOKEN = re.compile(
    r'(?P<space>[ \t\r]+)|(?P<comment>\#[^\n]*)|'
    r'(?P<operator>\n|&&|\|\||<<-?|>>|[;&|()<>])|'
    r'(?P<word>(?:' + QUOTED_TEXT + r'|\\[\s\S]|[^\s\"\'`\\;&|()<>])+)')


def command_catalog():
    """Read command ownership and subcommand spellings from the CLI dispatcher."""
    source = (PRODUCT / 'scripts/imo.sh').read_text()
    dispatch = source.partition('case "${1}" in')[2]
    commands = {name: set() for label in re.findall(r'^  ([\w|\-]+)\)', dispatch, re.M)
                for name in label.split('|')}
    # The dispatcher documents Python-owned subcommands in its usage text.
    for command, subcommand in re.findall(r'^  \./imo ([\w-]+) ([\w-]+)\b', source, re.M):
        if command in commands:
            commands[command].add(subcommand)
    owner = None
    for line in dispatch.splitlines():
        label = re.fullmatch(r'  ([\w-]+)\)', line)
        if label:
            owner = label[1]
        sub = re.fullmatch(r'      ([\w|\-]+)\)', line)
        if sub and owner in commands:
            commands[owner].update(sub[1].split('|'))
    return commands


def shell_tokens(command):
    """Keep quoted words atomic and skip heredoc bodies without executing shell."""
    position, heredocs, delimiter = 0, [], None
    while position < len(command):
        match = SHELL_TOKEN.match(command, position)
        if not match:
            return  # Incomplete quoted shell: do not guess at its contents.
        position = match.end()
        kind, token = match.lastgroup, match.group()
        if kind in ('space', 'comment'):
            continue
        if delimiter is not None and kind == 'word':
            try:
                heredocs.append((shlex.split(token)[0], delimiter == '<<-'))
            except (ValueError, IndexError):
                return
            delimiter = None
        elif token in ('<<', '<<-') and kind == 'operator':
            delimiter = token
        yield token, kind == 'operator'
        if token == '\n' and kind == 'operator':
            for end, strip_tabs in heredocs:
                while position < len(command):
                    newline = command.find('\n', position)
                    newline = len(command) if newline < 0 else newline + 1
                    line = command[position:newline].rstrip('\r\n')
                    position = newline
                    if (line.lstrip('\t') if strip_tabs else line) == end:
                        break
            heredocs.clear()


def imo_commands(command, catalog, depth=0):
    if 'imo' not in command:
        return
    statements, words, redirect = [], [], False
    for token, operator in shell_tokens(command):
        if operator and token in ('\n', ';', '&', '&&', '||', '|', '(', ')'):
            statements.append(words)
            words, redirect = [], False
        elif operator:
            redirect = True
        elif redirect:
            redirect = False
        else:
            try:
                words.append(''.join(shlex.split(token)))
            except ValueError:
                words.append(token)
    statements.append(words)
    for args in statements:
        while args and (args[0] in ('env', 'exec', 'command', 'nohup')
                        or re.match(r'^[A-Za-z_]\w*=', args[0])):
            args = args[1:]
        if not args:
            continue
        program = args[0]
        if (Path(program).name in ('bash', 'sh', 'zsh') and len(args) >= 3
                and args[1] in ('-c', '-lc') and depth < 3):
            yield from imo_commands(args[2], catalog, depth + 1)
            continue
        if (Path(program).name == 'node' and len(args) > 1
                and (args[1] == 'bin/imo.js' or args[1].endswith('/bin/imo.js'))):
            args = args[2:]
        elif (Path(program).name == 'imo' or program in ('scripts/imo.sh', './scripts/imo.sh')
              or program.endswith('/.imo/product/scripts/imo.sh')
              or program == '.imo/product/scripts/imo.sh'):
            args = args[1:]
        else:
            continue
        name = args[0] if args else 'help'
        if name not in catalog:
            yield 'other'
        elif catalog[name] and len(args) > 1 and re.fullmatch(r'[a-z][a-z0-9_-]*', args[1]):
            # Preserve historical subcommands even when today's usage omits them.
            yield name + ' ' + args[1]
        else:
            yield name


def load_extractor():
    path = PRODUCT / 'skills/learn-from-history/scripts/extract_user_messages.py'
    spec = importlib.util.spec_from_file_location('imo_usage_history', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    reader = module.records

    def records(*args, **kwargs):
        for index, row in reader(*args, **kwargs):
            # JSON syntax alone does not guarantee transcript container shapes.
            for key in ('payload', 'message', 'attachment'):
                row[key] = as_dict(row.get(key))
            for container in (row, row['payload']):
                for key in ('cwd', 'id', 'session_id'):
                    if key in container and not isinstance(container[key], str):
                        container.pop(key)
            yield index, row

    module.records = records
    return module


def as_dict(value):
    return value if isinstance(value, dict) else {}


def codex_session_paths(paths, extractor, warnings):
    """Reuse the extractor's longest-copy index without its human-only filter."""
    reader = extractor.records

    def metadata_records(*args, **kwargs):
        for index, row in reader(*args, **kwargs):
            meta = row['payload']
            if row.get('type') == 'session_meta' and meta:
                yield index, {'type': 'session_meta', 'payload': {
                    key: meta[key] for key in ('id', 'session_id', 'cwd') if key in meta}}
            else:
                yield index, {}

    stats = extractor.source_stats()
    try:
        # The private reader indexes IDs/counts; actual roles are read below.
        extractor.records = metadata_records
        sessions = list(extractor.codex_sessions(paths, warnings, stats, include_exec=True))
    finally:
        extractor.records = reader
    return [session['path'] for session in sessions], stats['duplicate_sessions_skipped']


def text_parts(value):
    """Text content only; never traverse tool results in a message."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for part in value:
            if isinstance(part, str):
                yield part
            elif isinstance(part, dict) and part.get('type') in (
                    'text', 'input_text', 'output_text'):
                yield from text_parts(part.get('text'))


def command_text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return '\n'.join(command_text(part) for part in value.values())
    if isinstance(value, list):
        return ' '.join(command_text(part) for part in value)
    return ''


def read_command_text(name, text):
    if name.rsplit('.', 1)[-1] == 'apply_patch':
        return ''
    # Exec can wrap a patch call alongside actual read commands.
    if re.search(r'\bapply_patch\s*\(', text):
        text = re.sub(r'\bapply_patch\s*\(\s*' + QUOTED_TEXT, '', text, flags=re.S)
    return re.sub(r'\*\*\* Begin Patch.*?\*\*\* End Patch', '', text, flags=re.S)


def shell_commands(name, value, host):
    tool = name.rsplit('.', 1)[-1]
    if host == 'claude':
        return [read_command_text(name, value['command'])] if tool == 'Bash' and isinstance(value.get('command'), str) else []
    if tool not in ('exec', 'exec_command', 'shell', 'shell_command', 'local_shell_call'):
        return []
    if isinstance(value, dict):
        value = value.get('cmd', value.get('command', value.get('code', value.get('input', ''))))
    if isinstance(value, list):
        return [shlex.join(value)] if all(isinstance(part, str) for part in value) else []
    if not isinstance(value, str):
        return []
    text = read_command_text(name, value)
    if tool != 'exec':
        return [text]
    commands = []
    # Orchestrated exec calls contain shell command literals in cmd/command fields.
    pattern = r'''(?:\b(?:cmd|command)|["'](?:cmd|command)["'])\s*:\s*(''' + QUOTED_TEXT + ')'
    for match in re.finditer(pattern, text, re.S):
        literal = match.group(1)
        try:
            command = json.loads(literal)
        except ValueError:
            escapes = {'n': '\n', 'r': '\r', 't': '\t'}
            command = re.sub(r'''\\([\\'"`nrt])''',
                             lambda escaped: escapes.get(escaped[1], escaped[1]), literal[1:-1])
        commands.append(command)
    return commands or [text]


def starts_worker(command):
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=';&|\n')
        lexer.whitespace = ' \t\r'
        lexer.whitespace_split = True
        statements, statement = [], []
        for token in lexer:
            if token and all(char in ';&|\n' for char in token):
                statements.append(statement)
                statement = []
            else:
                statement.append(token)
        statements.append(statement)
    except ValueError:
        return False
    for args in statements:
        while args and (args[0] in ('env', 'exec', 'command', 'nohup', 'then', 'do')
                        or re.match(r'^[A-Za-z_]\w*=', args[0])):
            args = args[1:]
        if not args:
            continue
        program = Path(args[0]).name
        if program in ('bash', 'sh', 'zsh') and len(args) >= 3 and args[-2] in ('-c', '-lc'):
            if starts_worker(args[-1]):
                return True
        if program == 'herdr' and args[1:3] == ['agent', 'start']:
            if '--kind=codex' in args or any(args[index:index + 2] == ['--kind', 'codex']
                                           for index in range(3, len(args))):
                return True
        if re.fullmatch(r'python(?:\d+(?:\.\d+)*)?', program):
            args = args[1:]
            while args and args[0] in ('-B', '-u', '-I', '-E', '-s', '-S'):
                args = args[1:]
        if (len(args) >= 2 and Path(args[0]).name == 'start_worker.py'
                and args[1] and not args[1].startswith('-') and '--self-test' not in args[1:]):
            return True
    return False


def skill_reads(text, project):
    reads = set()
    for match in SKILL_PATH.finditer(text):
        path = match.group('path')
        # Classify the spelled path, never its symlink target in the source tree.
        dev = path.startswith('.imo/product/skills/') or '/.imo/product/skills/' in path
        dev = dev or path.startswith(str(PRODUCT.parents[1] / 'skills') + '/')
        if path.startswith(('skills/', './skills/')) and project:
            dev = Path(project).resolve().is_relative_to(PRODUCT.parents[1])
        reads.add((match.group('name'), dev))
    return reads


def tool_calls(row, host):
    if host == 'claude' and row.get('type') == 'assistant':
        content = row['message'].get('content')
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and part.get('type') == 'tool_use':
                yield part.get('id'), part.get('name'), as_dict(part.get('input'))
    elif host == 'codex' and row.get('type') == 'response_item':
        payload = row.get('payload', {})
        kind = payload.get('type')
        if kind == 'function_call':
            value = payload.get('arguments', '')
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except ValueError:
                    pass
        elif kind == 'custom_tool_call':
            value = payload.get('input', '')
        elif kind == 'local_shell_call':
            value = as_dict(payload.get('action')).get('command', [])
        else:
            return
        name = 'local_shell_call' if kind == 'local_shell_call' else payload.get('name')
        yield payload.get('call_id') or payload.get('id'), name, value


def context_texts(row, host):
    if host == 'codex':
        payload = row.get('payload', {})
        if (row.get('type') == 'response_item' and payload.get('type') == 'message'
                and payload.get('role') in ('developer', 'system', 'user')):
            yield from text_parts(payload.get('content'))
    else:
        if row.get('type') in ('user', 'system'):
            yield from text_parts(row.get('message', {}).get('content'))
            yield from text_parts(row.get('content'))
        attachment = row.get('attachment', {})
        if row.get('type') == 'attachment' and attachment.get('type') in (
                'hook_success', 'hook_additional_context'):
            # Claude persists both JSON stdout and its decoded additional context.
            stdout = attachment.get('stdout', '')
            try:
                output = json.loads(stdout)
            except (ValueError, TypeError):
                output = None
            if isinstance(output, dict):
                yield from text_parts(as_dict(output.get('hookSpecificOutput')).get('additionalContext'))
            else:
                yield from text_parts(stdout)
            yield from text_parts(attachment.get('content'))


def day_of(value):
    try:
        return date.fromisoformat(value[:10])
    except (ValueError, TypeError):
        return None


def injected_rules(block, rules):
    active = False
    names = {rule['name']: rule['id'] for rule in rules}
    for line in block.splitlines():
        if line.strip() == 'Active IMO rules:':
            active = True
        elif active:
            if line.startswith('- '):
                name = line[2:].split(':', 1)[0].strip()
                if name in names:
                    yield names[name]
            elif line and not line[0].isspace():
                break


def token_values(usage, keys):
    return {key: value for key in keys
            for value in (usage.get(key, 0),)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0}


def read_session(path, host, extractor, known, rules, warnings, catalog):
    info = dict(day=None, project='', role='main', skills={}, injected=set(),
                detail_reads=Counter(), extras=Counter(), blocks={}, tokens=Counter(), commands=Counter())
    first_human, found_meta = True, False
    seen_calls, message_usage, status = set(), {}, {}
    rule_paths = {rule['id']: re.compile(
        r'(?<![\w.-])\.imo/product/rules/' + re.escape(Path(rule['owner_surface']).name)
        + r'(?![\w.-])') for rule in rules}
    for index, row in extractor.records(path, warnings, status=status):
        payload = row.get('payload') or {}
        stamp = day_of(row.get('timestamp')) or day_of(payload.get('timestamp'))
        if info['day'] is None:
            info['day'] = stamp
        if host == 'codex' and row.get('type') == 'session_meta' and payload and not found_meta:
            info['project'] = payload.get('cwd', '')
            info['day'] = day_of(payload.get('timestamp')) or stamp or info['day']
            # Reuse the reader's distinction between exec and other automation.
            source = payload.get('source')
            if ((isinstance(source, dict) and any(key in source for key in ('subagent', 'sub_agent')))
                    or source in ('subagent', 'sub_agent')):
                info['role'] = 'subagent'
            elif extractor.automated(payload) and not extractor.automated(payload, include_exec=True):
                info['role'] = 'exec'
            found_meta = True
        elif host == 'claude' and not info['project']:
            info['project'] = row.get('cwd', '')

        slash_commands = []
        if host == 'claude' and row.get('type') == 'user':
            for text in text_parts(row['message'].get('content')):
                bash = BASH_INPUT.fullmatch(text.strip())
                if bash:
                    info['commands'].update(imo_commands(bash[1], catalog))
        if host == 'claude' and row.get('type') == 'user' and not row.get('isMeta'):
            slash_commands = [name for text in text_parts(row.get('message', {}).get('content'))
                              for name in SLASH.findall(text)]
        if first_human:
            human = extractor.user_text(row, host)
            if human or slash_commands:
                if human.startswith('[delegated]') and info['role'] == 'main':
                    info['role'] = 'worker'
                first_human = False

        def skill_use(name, dev=False):
            if not isinstance(name, str) or not SKILL_NAME.fullmatch(name):
                return
            skill = info['skills'].setdefault(name, {'uses': 0, 'dev_reads': 0, 'last_used': None})
            skill['dev_reads' if dev else 'uses'] += 1
            if dev:
                return
            used = stamp or info['day']
            if used and (skill['last_used'] is None or used > skill['last_used']):
                skill['last_used'] = used

        for name in slash_commands:
            if name in known:
                skill_use(name)
        for call_id, name, value in tool_calls(row, host):
            name = name if isinstance(name, str) else ''
            if isinstance(call_id, str) and call_id:
                if call_id in seen_calls:
                    continue
                seen_calls.add(call_id)
            text = command_text(value)
            reads = read_command_text(name, text)
            if host == 'claude':
                if name == 'Skill' and isinstance(value, dict):
                    skill_use(value.get('skill'))
                elif name == 'Read' and isinstance(value, dict):
                    file_path = value.get('file_path', '')
                    if isinstance(file_path, str) and file_path.endswith('/SKILL.md'):
                        for skill, dev in skill_reads(file_path, info['project']):
                            skill_use(skill, dev)
                info['extras']['subagent_spawns'] += int(name in ('Agent', 'Task'))
                # Agent prompts and patch bodies are not shell/file reads.
                text = command_text({key: value[key] for key in
                                    ('command', 'cmd', 'file_path', 'path') if key in value})
                reads = read_command_text(name, text)
            else:
                for skill, dev in skill_reads(reads, info['project']):
                    skill_use(skill, dev)
            for rule_id, pattern in rule_paths.items():
                if pattern.search(reads):
                    info['detail_reads'][rule_id] += 1
            commands = shell_commands(name, value, host)
            for command in commands:
                info['commands'].update(imo_commands(command, catalog))
            info['extras']['worker_starts'] += int(any(starts_worker(command) for command in commands))
            info['extras']['delegated_prompts'] += int(any(
                WORKER_PROMPT.search(command) and '[delegated]' in command for command in commands))

        for text in context_texts(row, host):
            for block in CONTEXT.findall(text):
                # Count a block once per session, not every serialized host copy.
                info['blocks'][block] = len(block)
                info['injected'].update(injected_rules(block, rules))
        if host == 'claude' and row.get('type') == 'assistant':
            message = row.get('message', {})
            usage = message.get('usage')
            if isinstance(usage, dict):
                message_id = message.get('id')
                key = message_id if isinstance(message_id, str) and message_id else ('record', index)
                message_usage[key] = token_values(usage, CLAUDE_TOKENS)
        elif host == 'codex' and row.get('type') == 'event_msg' and payload.get('type') == 'token_count':
            usage = as_dict(payload.get('info')).get('total_token_usage')
            if isinstance(usage, dict):
                info['tokens'] = Counter(token_values(usage, CODEX_TOKENS))
    if status.get('failed'):
        return None
    if host == 'claude':
        for usage in message_usage.values():
            info['tokens'].update(usage)
        info['tokens']['total_tokens'] = sum(info['tokens'].values())
    return info


def empty_skill(name, owned):
    return dict(name=name, imo_owned=owned, uses=0, dev_reads=0, sessions=0, by_host={},
                by_role={}, by_host_role={}, last_used=None, unused=True)


def add_counts(mapping, key, use):
    counts = mapping.setdefault(key, {'uses': 0, 'dev_reads': 0, 'sessions': 0})
    counts['uses'] += use['uses']
    counts['dev_reads'] += use['dev_reads']
    counts['sessions'] += int(use['uses'] > 0)


def path_day(path, roots):
    for root in roots:
        try:
            parts = path.relative_to(root).parts
        except ValueError:
            continue
        if len(parts) >= 4 and all(part.isdigit() for part in parts[:3]):
            return day_of('-'.join(parts[:3]))
    return None


def build_report(args):
    start = time.monotonic()
    extractor = load_extractor()
    catalog = command_catalog()
    host_roots = getattr(args, 'host_roots', None)
    history = ({host: [root / 'projects'] if host == 'claude' else
                [root / 'sessions', root / 'archived_sessions'] for host, root in host_roots.items()}
               if host_roots is not None else extractor.history_roots(args.home))
    modules = json.loads((PRODUCT / 'skills/modules.json').read_text())['modules']
    rules = [rule for rule in json.loads((PRODUCT / 'rules/rules.json').read_text())['rules']
             if rule.get('status') == 'active']
    owned = {module['name'] for module in modules}
    known = set(owned)
    for host in history:
        directory = (host_roots[host] if host_roots is not None else args.home / ('.' + host)) / 'skills'
        if directory.is_dir():
            known.update(path.name for path in directory.iterdir() if path.is_dir())
    hosts = list(HOSTS) if args.host == 'both' else [args.host]
    skills = {name: empty_skill(name, True) for name in sorted(owned)}
    command_counts = {}
    rule_counts = {rule['id']: dict(name=rule['name'], injected_sessions=0, detail_reads=0)
                   for rule in rules}
    extras = dict.fromkeys(('worker_starts', 'delegated_prompts', 'worker_sessions', 'subagent_spawns'), 0)
    tokens = {host: {role: dict(sessions=0, **dict.fromkeys(
        (*CLAUDE_TOKENS, 'total_tokens') if host == 'claude' else CODEX_TOKENS, 0))
        for role in ROLES} for host in hosts}
    context = dict(sessions=0, blocks=0, total_chars=0, mean_chars=0, max_chars=0,
                   approx_tokens=0, mean_approx_tokens=0, max_approx_tokens=0,
                   by_host_role={host: {role: dict(sessions=0, sessions_with_context=0)
                                       for role in ROLES} for host in hosts})
    scanned, sessions, prefiltered, duplicates = 0, 0, 0, 0
    skipped, warnings = Counter(), [0]
    for host, roots in history.items():
        if host not in hosts:
            continue
        paths = []
        for path in extractor.history_paths(roots, host):
            try:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date()
            except OSError:
                warnings[0] += 1
                skipped['unreadable'] += 1
                prefiltered += 1
                continue
            dated = path_day(path, roots) if host == 'codex' else None
            # A recent mtime cannot exclude an older session with an --until bound.
            if mtime < args.since or (dated and not args.since <= dated <= args.until):
                skipped['prefilter'] += 1
                prefiltered += 1
                continue
            paths.append(path)
        scanned += len(paths)
        if host == 'codex':
            candidates = len(paths)
            paths, duplicate_count = codex_session_paths(paths, extractor, warnings)
            duplicates += duplicate_count
            skipped['duplicate_session'] += duplicate_count
            skipped['unreadable'] += candidates - len(paths) - duplicate_count
        for path in paths:
            # Codex parsing warnings were already counted by the shared index.
            info = read_session(path, host, extractor, known, rules,
                                [0] if host == 'codex' else warnings, catalog)
            if info is None:
                skipped['unreadable'] += 1
                if host == 'codex':
                    warnings[0] += 1
                continue
            if info['day'] is None:
                skipped['missing_timestamp'] += 1
                warnings[0] += 1
                continue
            if not args.since <= info['day'] <= args.until:
                skipped['session_date'] += 1
                continue
            if args.project and (not info['project'] or not
                    Path(info['project']).expanduser().resolve().is_relative_to(args.project)):
                skipped['project'] += 1
                continue
            sessions += 1
            role = info['role']
            for command, uses in info['commands'].items():
                counts = command_counts.setdefault(command, dict(uses=0, sessions=0, by_host_role={}))
                counts['uses'] += uses
                counts['sessions'] += 1
                roles = counts['by_host_role'].setdefault(host, {})
                roles[role] = roles.get(role, 0) + uses
            group = tokens[host][role]
            group['sessions'] += 1
            for key, value in info['tokens'].items():
                group[key] += value
            for name, use in info['skills'].items():
                skill = skills.setdefault(name, empty_skill(name, name in owned))
                skill['uses'] += use['uses']
                skill['dev_reads'] += use['dev_reads']
                skill['sessions'] += int(use['uses'] > 0)
                skill['unused'] = skill['uses'] == 0
                add_counts(skill['by_host'], host, use)
                add_counts(skill['by_role'], role, use)
                add_counts(skill['by_host_role'].setdefault(host, {}), role, use)
                last = use['last_used'].isoformat() if use['last_used'] else None
                if last and (skill['last_used'] is None or last > skill['last_used']):
                    skill['last_used'] = last
            for rule_id, counts in rule_counts.items():
                counts['injected_sessions'] += int(rule_id in info['injected'])
                counts['detail_reads'] += info['detail_reads'][rule_id]
            for key in extras:
                extras[key] += info['extras'][key]
            extras['worker_sessions'] += int(role == 'worker')
            reach = context['by_host_role'][host][role]
            reach['sessions'] += 1
            reach['sessions_with_context'] += int(bool(info['blocks']))
            if info['blocks']:
                lengths = info['blocks'].values()
                context['sessions'] += 1
                context['blocks'] += len(info['blocks'])
                context['total_chars'] += sum(lengths)
                context['max_chars'] = max(context['max_chars'], max(lengths))
    if 'delegated-coding' in rule_counts:
        rule_counts['delegated-coding'].update(extras)
    context['mean_chars'] = round(context['total_chars'] / context['blocks'], 2) if context['blocks'] else 0
    context['approx_tokens'] = context['total_chars'] / 4
    context['mean_approx_tokens'] = round(context['mean_chars'] / 4, 2)
    context['max_approx_tokens'] = context['max_chars'] / 4
    context['warnings'] = [
        dict(host=host, role=role, **counts)
        for host, roles in context['by_host_role'].items()
        for role, counts in roles.items()
        if role == 'main' and counts['sessions'] >= 5
        and counts['sessions_with_context'] * 2 < counts['sessions']
    ]
    for roles in tokens.values():
        for counts in roles.values():
            counts['mean_total_tokens'] = round(counts['total_tokens'] / counts['sessions'], 2) if counts['sessions'] else 0
    return dict(window={'since': args.since.isoformat(), 'until': args.until.isoformat()},
                hosts=hosts, files_scanned=scanned, files_skipped=sum(skipped.values()),
                duplicate_sessions_skipped=duplicates,
                files_skipped_before_scan=prefiltered, skipped_by_reason=dict(skipped),
                sessions=sessions, warnings=warnings[0], seconds=round(time.monotonic() - start, 3),
                skills=list(skills.values()), commands=command_counts,
                rules=rule_counts, context=context, tokens=tokens)


def context_warning(warning, *, suggest_doctor=True):
    percent = warning['sessions_with_context'] * 100 / warning['sessions']
    hook_check = 'Codex /hooks trust' if warning['host'] == 'codex' else 'Claude Code /hooks'
    checks = f'./imo global doctor and {hook_check}' if suggest_doctor else hook_check
    return (f"Warning: {warning['host']}/{warning['role']} context reach "
            f"{warning['sessions_with_context']}/{warning['sessions']} ({percent:.0f}%); "
            f"check {checks}.")


def print_report(report):
    window = report['window']
    print(f"IMO usage {window['since']} .. {window['until']} (session start; inclusive)")
    print(f"Hosts: {', '.join(report['hosts'])}; sessions: {report['sessions']}")
    print(f"Files scanned: {report['files_scanned']}; skipped: {report['files_skipped']} "
          f"({report['files_skipped_before_scan']} before scan); "
          f"duplicate sessions skipped: {report['duplicate_sessions_skipped']}; warnings: {report['warnings']}; "
          f"seconds: {report['seconds']:.3f}")
    print('Skills: uses/sessions; dev=source reads; host/role=uses/sessions; last used')
    owned = sorted((s for s in report['skills'] if s['imo_owned']), key=lambda s: s['name'])
    other = sorted((s for s in report['skills'] if not s['imo_owned']),
                   key=lambda s: (-s['sessions'], -s['uses'], s['name']))
    for label, skills in (('IMO', owned), ('Other (top 15)', other[:15])):
        print(label + ':')
        for skill in skills:
            groups = ' '.join(f"{host}/{role}={counts['uses']}/{counts['sessions']}"
                              for host, roles in sorted(skill['by_host_role'].items())
                              for role, counts in sorted(roles.items()) if counts['uses'])
            print(f"  {skill['name']}: {skill['uses']}/{skill['sessions']} "
                  f"dev={skill['dev_reads']} {groups} {skill['last_used'] or 'unused'}")
    if len(other) > 15:
        print(f'  ... {len(other) - 15} more in JSON')
    print('IMO commands: uses/sessions; host/role=uses')
    for command, counts in sorted(report['commands'].items(), key=lambda item: (-item[1]['uses'], item[0])):
        groups = ' '.join(f'{host}/{role}={uses}'
                          for host, roles in sorted(counts['by_host_role'].items())
                          for role, uses in sorted(roles.items()))
        print(f"  {command}: {counts['uses']}/{counts['sessions']} {groups}")
    print('Rules: injected sessions / detail reads')
    for rule in report['rules'].values():
        print(f"  {rule['name']}: {rule['injected_sessions']} / {rule['detail_reads']}")
    delegated = report['rules'].get('delegated-coding')
    if delegated:
        print(f"Delegated Coding: starts={delegated['worker_starts']}; "
              f"prompts={delegated['delegated_prompts']}; workers={delegated['worker_sessions']}; "
              f"subagent spawns={delegated['subagent_spawns']}")
    context = report['context']
    print('Context reach: ' + ' '.join(
        f"{host}/{role} {counts['sessions_with_context']}/{counts['sessions']}"
        for host, roles in context['by_host_role'].items()
        for role, counts in roles.items() if counts['sessions']))
    for warning in context['warnings']:
        print(context_warning(warning))
    print(f"Context: sessions={context['sessions']}; distinct blocks/session total={context['blocks']}")
    print(f"  Chars: mean={context['mean_chars']}; max={context['max_chars']}; total={context['total_chars']}")
    print(f"  Approx tokens (chars/4): mean={context['mean_approx_tokens']}; "
          f"max={context['max_approx_tokens']}; total={context['approx_tokens']}")
    print('Tokens by host/role:')
    for host, roles in report['tokens'].items():
        for role, counts in roles.items():
            if counts['sessions']:
                print(f"  {host}/{role}: " + ' '.join(f'{key}={value}' for key, value in counts.items()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--since', default='30d', help='Lookback in days (30d) or YYYY-MM-DD')
    parser.add_argument('--until', help='Inclusive end date (YYYY-MM-DD); defaults to today')
    parser.add_argument('--host', choices=(*HOSTS, 'both'), default='both')
    parser.add_argument('--project', type=Path, help='Include session working directories under this path')
    parser.add_argument('--home', type=Path, help='History and skill home (for isolated fixtures)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        args.until = date.fromisoformat(args.until) if args.until else date.today()
        if re.fullmatch(r'[1-9][0-9]*d', args.since):
            args.since = date.today() - timedelta(days=int(args.since[:-1]))
        else:
            args.since = date.fromisoformat(args.since)
    except (ValueError, OverflowError):
        parser.error('use positive days (30d) or YYYY-MM-DD for --since and YYYY-MM-DD for --until')
    if args.since > args.until:
        parser.error('--since must not be after --until')
    args.home = (args.home if args.home is not None else Path.home()).expanduser().resolve()
    args.project = args.project.expanduser().resolve() if args.project else None
    try:
        report = build_report(args)
    except (OSError, ValueError):
        print('Usage report failed: cannot read report metadata or history.', file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_report(report)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
