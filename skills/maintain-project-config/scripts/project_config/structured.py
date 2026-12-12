from __future__ import annotations

import datetime as datetime_types
import json
import math
import re
from bisect import bisect_left
from collections.abc import Iterator, Mapping
from pathlib import PurePosixPath

from project_state._vendor.tomli import _parser as toml_parser
from project_state.structured import StructuredConfigError, parse_document


_QUOTE_OR_HASH = re.compile(r"""["'#]""")
_BARE_TOML_KEY = re.compile(r'^[A-Za-z0-9_-]+$')


def format_for_path(path: PurePosixPath) -> str | None:
    if path.suffix == '.toml':
        return 'toml'
    if path.suffix == '.json':
        return 'jsonc' if path.as_posix().endswith('copilot/settings.json') else 'json'
    return None


def field_value(document: Mapping[str, object], key: str) -> tuple[bool, object | None]:
    current: object = document
    for part in key.split('.'):
        if not isinstance(current, Mapping) or part not in current:
            return False, None
        current = current[part]
    return True, current


def canonical_value_bytes(value: object) -> bytes:
    def encode_special(item: object) -> object:
        if isinstance(item, (datetime_types.datetime, datetime_types.date, datetime_types.time)):
            return {
                '$toml_type': type(item).__name__,
                'value': item.isoformat(),
            }
        raise TypeError(f'unsupported canonical value: {type(item).__name__}')

    return json.dumps(
        value,
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
        default=encode_special,
    ).encode()


def _toml_key(value: str) -> str:
    return value if _BARE_TOML_KEY.fullmatch(value) else json.dumps(value)


def _toml_inline_table(value: Mapping[str, object]) -> str:
    return '{ ' + ', '.join(
        f'{_toml_key(str(key))} = {_toml_scalar(item)}'
        for key, item in value.items()
    ) + ' }'


def _toml_scalar(value: object) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return 'nan'
        if math.isinf(value):
            return 'inf' if value > 0 else '-inf'
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (datetime_types.datetime, datetime_types.date, datetime_types.time)):
        return value.isoformat()
    if isinstance(value, list):
        return '[' + ', '.join(_toml_scalar(item) for item in value) + ']'
    if isinstance(value, Mapping):
        return _toml_inline_table(value)
    raise StructuredConfigError(f'unsupported TOML value: {type(value).__name__}')


def dump_toml(document: Mapping[str, object]) -> bytes:
    lines: list[str] = []

    def emit(table: Mapping[str, object], prefix: tuple[str, ...]) -> None:
        scalar_items = [
            (str(key), value) for key, value in table.items() if not isinstance(value, Mapping)
        ]
        table_items = [
            (str(key), value) for key, value in table.items() if isinstance(value, Mapping)
        ]
        if prefix and (scalar_items or not table_items):
            lines.append('[' + '.'.join(_toml_key(part) for part in prefix) + ']')
        for key, value in scalar_items:
            lines.append(f'{_toml_key(key)} = {_toml_scalar(value)}')
        if scalar_items and table_items:
            lines.append('')
        for position, (key, value) in enumerate(table_items):
            emit(value, (*prefix, key))
            if position + 1 != len(table_items):
                lines.append('')

    emit(document, ())
    return ('\n'.join(lines).rstrip() + '\n').encode()


def _toml_statements(text: str) -> Iterator[tuple[tuple[str, ...], int, int | None, int]]:
    """Locate complete statements, including multiline values, with the bundled TOML lexer."""
    section: tuple[str, ...] = ()
    pos = 0
    while (pos := toml_parser.skip_comments_and_array_ws(text, pos)) < len(text):
        if text[pos] == '[':
            width = 2 if text.startswith('[[', pos) else 1
            name = toml_parser.skip_chars(text, pos + width, ' \t')
            end, section = toml_parser.parse_key(text, name)
            yield section, pos, None, end + width
            pos = end + width
        else:
            equals, key = toml_parser.parse_key(text, pos)
            value = toml_parser.skip_chars(text, equals + 1, ' \t')
            end, _ = toml_parser.parse_value(text, value, float, 0)
            yield section + key, pos, value, end
            pos = end


def _has_value_comment(value: str) -> bool:
    # A hash in a quoted string, including a multiline string, belongs to the value.
    pos = 0
    while match := _QUOTE_OR_HASH.search(value, pos):
        if match[0] == '#':
            return True
        pos, _ = toml_parser.parse_value(value, match.start(), float, 0)
    return False


def _same_toml_value(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same_toml_value(item, right[key]) for key, item in left.items())
    if isinstance(left, list):
        return len(left) == len(right) and all(_same_toml_value(a, b) for a, b in zip(left, right))
    if isinstance(left, float):
        return left.hex() == right.hex()
    return left == right


def _toml_field(table: object, path: tuple[str, ...]) -> object:
    for key in path:
        if not isinstance(table, Mapping) or key not in table:
            return None  # TOML has no null literal.
        table = table[key]
    return table


def _missing_toml_fields(
    table: Mapping[str, object], complete: set[tuple[str, ...]], prefix: tuple[str, ...] = (),
) -> Iterator[tuple[tuple[str, ...], object]]:
    for key, item in table.items():
        path = prefix + (key,)
        if path in complete:
            continue
        if isinstance(item, Mapping) and item:
            yield from _missing_toml_fields(item, complete, path)
        else:
            yield path, item


def _replace_toml_value(
    text: str, start: int, end: int, desired: object, path: tuple[str, ...],
    edits: list[tuple[int, int, str]],
) -> None:
    if text[start] == '{' and isinstance(desired, Mapping):
        complete = set()
        commas = []
        last_retained = None
        pos = toml_parser.skip_comments_and_array_ws(text, start + 1)
        while text[pos] != '}':
            equals, key = toml_parser.parse_key(text, pos)
            value = toml_parser.skip_chars(text, equals + 1, ' \t')
            item_end, item = toml_parser.parse_value(text, value, float, 0)
            next_item = _toml_field(desired, key)
            if next_item is None:
                edits.append((pos, value, ''))
            else:
                complete.add(key)
                last_retained = key
            if not _same_toml_value(item, next_item):
                _replace_toml_value(text, value, item_end, next_item, path + key, edits)
            pos = toml_parser.skip_comments_and_array_ws(text, item_end)
            if text[pos] == ',':
                commas.append((key, pos))
                pos = toml_parser.skip_comments_and_array_ws(text, pos + 1)
        # A removed last member can leave its predecessor's separator dangling.
        for key, comma in commas:
            if key not in complete or key == last_retained:
                edits.append((comma, comma + 1, ''))
        additions = [
            '.'.join(_toml_key(part) for part in key) + ' = ' + _toml_scalar(item)
            for key, item in _missing_toml_fields(desired, complete)
        ]
        if additions:
            edits.append((start + 1, start + 1, ', '.join(additions) + (', ' if complete else '')))
        return

    if text[start] == '[' and isinstance(desired, list):
        # Edit the elements in place so inline notes and standalone comments survive.
        index = 0
        pos = toml_parser.skip_comments_and_array_ws(text, start + 1)
        last_end = None
        comma = None
        while text[pos] != ']':
            item_end, item = toml_parser.parse_value(text, pos, float, 0)
            next_item = desired[index] if index < len(desired) else None
            if not _same_toml_value(item, next_item):
                _replace_toml_value(text, pos, item_end, next_item, path, edits)
            last_end = item_end
            pos = toml_parser.skip_comments_and_array_ws(text, item_end)
            comma = text[pos] == ','
            if comma:
                if index >= len(desired):
                    edits.append((pos, pos + 1, ''))
                pos = toml_parser.skip_comments_and_array_ws(text, pos + 1)
            index += 1
        if index < len(desired):
            addition = ', '.join(_toml_scalar(item) for item in desired[index:])
            if last_end == pos and not comma:
                addition = ', ' + addition
            elif last_end is not None and not comma:
                edits.append((last_end, last_end, ','))
            edits.append((pos, pos, addition))
        return

    # Deleting or changing the type of an annotated composite has no remaining
    # element to carry its internal notes. Preserve the original file in that case.
    if _has_value_comment(text[start:end]):
        raise StructuredConfigError(
            f'cannot replace TOML value containing an embedded comment: {".".join(path)}'
        )
    edits.append((start, end, '' if desired is None else _toml_scalar(desired)))


def _edit_toml(previous: bytes, document: Mapping[str, object]) -> bytes:
    original = previous.decode()
    text = original.replace('\r\n', '\n')
    current = parse_document(text, 'toml')
    if _same_toml_value(current, document):
        return previous

    sections: dict[tuple[str, ...], int] = {(): 0}
    complete: set[tuple[str, ...]] = set()
    arrays_of_tables: set[tuple[str, ...]] = set()
    edits: list[tuple[int, int, str]] = []
    for path, start, value, end in _toml_statements(text):
        if text.startswith('[[', start):
            arrays_of_tables.add(path)
        # One array of tables can span several headers, including nested tables.
        array = next((path[:n] for n in range(1, len(path) + 1) if path[:n] in arrays_of_tables), None)
        desired = _toml_field(document, array or path)
        if array:
            if array in complete or _same_toml_value(_toml_field(current, array), desired):
                complete.add(array)
                continue
        elif value is None and isinstance(desired, Mapping):
            newline = text.find('\n', end)
            sections[path] = len(text) if newline < 0 else newline + 1
            continue
        elif value is not None and desired is not None:
            complete.add(path)
            if _same_toml_value(_toml_field(current, path), desired):
                continue
        if not array and value is not None and desired is not None:
            _replace_toml_value(text, value, end, desired, path, edits)
        else:
            if value is not None:
                _replace_toml_value(text, value, end, None, path, edits)
            # Leave surrounding whitespace and any trailing comment in place.
            edits.append((start, value if value is not None else end, ''))

    newline = '\r\n' if '\r\n' in original else '\n'
    insertions: dict[int, list[str]] = {}

    for path, item in _missing_toml_fields(document, complete):
        if path in sections:
            continue
        section = next(path[:i] for i in reversed(range(len(path))) if path[:i] in sections)
        name = '.'.join(_toml_key(part) for part in path[len(section):])
        insertions.setdefault(sections[section], []).append(f'{name} = {_toml_scalar(item)}')
    for pos, lines in insertions.items():
        leading = newline if pos and text[pos - 1] != '\n' else ''
        edits.append((pos, pos, leading + newline.join(lines) + newline))

    # The TOML parser normalizes CRLF. Translate offsets back to preserve original bytes.
    crlf = [match.start() - i for i, match in enumerate(re.finditer('\r\n', original))]
    for start, end, replacement in sorted(edits, reverse=True):
        original = (original[:start + bisect_left(crlf, start)] + replacement
                    + original[end + bisect_left(crlf, end):])
    if not _same_toml_value(parse_document(original, 'toml'), document):
        raise StructuredConfigError('TOML edits did not produce the desired configuration')
    return original.encode()


def dump_document(document: Mapping[str, object], format_name: str, previous: bytes | None = None) -> bytes:
    if format_name == 'toml':
        if previous:
            return _edit_toml(previous, document)
        return dump_toml(document)
    return (json.dumps(document, indent=2, ensure_ascii=False) + '\n').encode()
